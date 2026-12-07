import hashlib
import secrets
from datetime import timedelta
from fastapi import APIRouter, Request, Response, HTTPException
from sqlalchemy import delete
from backend.core.config import settings
from backend.db.models import BrowserSession, User
from backend.core.rate_limit import check_limit
from backend.schemas.users import BrowserLoginRequest, UserCreate, UserResponse
from backend.routers.users import register_user
from backend.core.security import (CurrentUser, Db, DUMMY_HASH, SESSION_COOKIE, browser_user, check_browser_request,
                      cookie_digest, now_utc, password_version, revoke_sessions, verify_password)

router = APIRouter(prefix='/auth', tags=['Browser sessions'])


def secure_cookie(request):
    return request.url.scheme == 'https' or settings.public_url.startswith('https://')


def clear_cookie(response, request):
    response.delete_cookie(SESSION_COOKIE, path='/', httponly=True,
                           secure=secure_cookie(request), samesite='lax')


def start_browser_session(user, request, response, db, remember=False):
    previous = cookie_digest(request)
    if previous:
        db.execute(delete(BrowserSession).where(BrowserSession.token_hash == previous))
    db.execute(delete(BrowserSession).where(BrowserSession.expires_at <= now_utc()))
    lifetime = timedelta(days=14) if remember else timedelta(hours=12)
    token = secrets.token_urlsafe(32)
    db.add(BrowserSession(token_hash=hashlib.sha256(token.encode()).hexdigest(), user_id=user.id,
                          password_version=password_version(user), expires_at=now_utc() + lifetime))
    db.commit()
    response.set_cookie(SESSION_COOKIE, token, path='/', httponly=True, samesite='lax',
                        secure=secure_cookie(request), max_age=int(lifetime.total_seconds()) if remember else None)


@router.post('/browser-login', response_model=UserResponse)
def login(data: BrowserLoginRequest, request: Request, response: Response, db: Db):
    check_browser_request(request)
    check_limit(request, 'login', 20)
    user = db.query(User).filter(User.email == data.email).first()
    valid = verify_password(data.password, user.hashed_password if user else DUMMY_HASH)
    if not user or not valid:
        raise HTTPException(401, 'Неправильна пошта або пароль.')
    if user.is_blocked:
        raise HTTPException(403, 'Обліковий запис заблоковано.')
    start_browser_session(user, request, response, db, data.remember)
    return user


@router.post('/browser-register', response_model=UserResponse, status_code=201)
def register(data: UserCreate, request: Request, response: Response, db: Db):
    check_browser_request(request)
    check_limit(request, 'register', 10)
    # Save the account and its first session together in one transaction.
    user = register_user(db, data, commit=False)
    start_browser_session(user, request, response, db)
    return user


@router.get('/session')
def session(request: Request, response: Response, db: Db):
    user = browser_user(db, request)
    return {'user': UserResponse.model_validate(user) if user else None}


@router.post('/browser-logout', status_code=204)
def logout(request: Request, response: Response, db: Db):
    check_browser_request(request)
    digest = cookie_digest(request)
    if digest:
        db.execute(delete(BrowserSession).where(BrowserSession.token_hash == digest))
        db.commit()
    clear_cookie(response, request)


@router.post('/logout-all', status_code=204)
def logout_all(user: CurrentUser, request: Request, response: Response, db: Db):
    check_browser_request(request)
    revoke_sessions(db, user.id)
    db.commit()
    clear_cookie(response, request)
