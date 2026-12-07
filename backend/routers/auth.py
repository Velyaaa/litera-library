import hashlib
import secrets
import smtplib
from datetime import timedelta
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import delete
from backend.core.config import settings
from backend.services.mailer import send_password_reset
from backend.db.models import AuthSession, PasswordResetToken, User
from backend.core.rate_limit import check_limit
from backend.routers.users import register_user
from backend.routers.browser_auth import logout as browser_logout
from backend.schemas.users import EmailInput, LoginRequest, Message, PasswordReset, TokenResponse, UserCreate, UserResponse
from backend.core.security import (CurrentUser, Db, DUMMY_HASH, bearer, create_session, decode_token,
                      hash_password, now_utc, revoke_sessions, verify_password)

router = APIRouter(prefix='/auth', tags=['Authentication'])
RESET_MESSAGE = 'Якщо обліковий запис доступний, лист для відновлення пароля надіслано.'


@router.post('/register', response_model=UserResponse, status_code=201)
def register(data: UserCreate, request: Request, db: Db):
    check_limit(request, 'register', 10)
    return register_user(db, data)


@router.post('/login', response_model=TokenResponse)
def login(data: LoginRequest, request: Request, db: Db):
    check_limit(request, 'login', 20)
    user = db.query(User).filter(User.email == data.email).first()
    valid = verify_password(data.password, user.hashed_password if user else DUMMY_HASH)
    if not user or not valid:
        raise HTTPException(401, 'Неправильна пошта або пароль.', headers={'WWW-Authenticate': 'Bearer'})
    if user.is_blocked:
        raise HTTPException(403, 'Обліковий запис заблоковано.')
    token = create_session(db, user)
    db.commit()
    return TokenResponse(access_token=token, expires_in=settings.token_minutes * 60)


@router.post('/logout', response_model=Message)
def logout(request: Request, response: Response, user: CurrentUser, db: Db,
           credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
    if credentials is None:
        browser_logout(request, response, db)
    else:
        db.execute(delete(AuthSession).where(AuthSession.id == decode_token(credentials.credentials)['sid']))
        db.commit()
    return Message(detail='Ви вийшли із системи.')


@router.post('/forgot-password', response_model=Message, status_code=202)
def forgot_password(data: EmailInput, request: Request, db: Db):
    check_limit(request, 'forgot-password', 5)
    user = db.query(User).filter(User.email == data.email).first()
    if user and not user.is_blocked:
        token = secrets.token_urlsafe(32)
        digest = hashlib.sha256(token.encode()).hexdigest()
        db.query(PasswordResetToken).filter_by(user_id=user.id).delete()
        db.add(PasswordResetToken(token=digest, user_id=user.id,
                                 expires_at=now_utc() + timedelta(minutes=settings.reset_minutes)))
        db.flush()
        try:
            send_password_reset(user.email, token)
        except (OSError, smtplib.SMTPException):
            db.rollback()
            raise HTTPException(503, 'Сервіс пошти тимчасово недоступний. Спробуйте пізніше.') from None
        db.commit()
    return Message(detail=RESET_MESSAGE)


@router.post('/reset-password', response_model=Message)
def reset_password(data: PasswordReset, request: Request, db: Db):
    check_limit(request, 'reset-password', 10)
    digest = hashlib.sha256(data.token.encode()).hexdigest()
    reset = db.get(PasswordResetToken, digest)
    if not reset or reset.expires_at is None or reset.expires_at <= now_utc():
        raise HTTPException(400, 'Посилання недійсне або термін його дії минув.')
    user = db.get(User, reset.user_id)
    if not user or user.is_blocked:
        raise HTTPException(400, 'Посилання недійсне або термін його дії минув.')
    encoded = hash_password(data.password)
    # Conditional deletion prevents reuse, including simultaneous requests.
    consumed = db.execute(delete(PasswordResetToken).where(
        PasswordResetToken.token == digest, PasswordResetToken.expires_at > now_utc()
    ).execution_options(synchronize_session=False))
    if consumed.rowcount != 1:
        db.rollback()
        raise HTTPException(400, 'Посилання вже використане або недійсне.')
    user.hashed_password = encoded
    revoke_sessions(db, user.id)
    db.query(PasswordResetToken).filter_by(user_id=user.id).delete(synchronize_session=False)
    db.commit()
    return Message(detail='Пароль відновлено. Увійдіть із новим паролем.')
