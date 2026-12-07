from datetime import datetime, timedelta, timezone
from typing import Annotated
from uuid import uuid4
import hashlib
import hmac
import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pwdlib import PasswordHash
from pwdlib.exceptions import UnknownHashError
from sqlalchemy import delete
from sqlalchemy.orm import Session
from backend.core.config import settings
from backend.db.database import get_db
from backend.db.models import AuthSession, BrowserSession, User
from urllib.parse import urlsplit

password_hasher = PasswordHash.recommended()
DUMMY_HASH = password_hasher.hash('dummy-password-never-used-983')
bearer = HTTPBearer(auto_error=False)
Db = Annotated[Session, Depends(get_db)]

def now_utc():
    # SQL Server DATETIME stores UTC without timezone metadata.
    return datetime.now(timezone.utc).replace(tzinfo=None)

def hash_password(password):
    return password_hasher.hash(password)

def verify_password(password, encoded):
    try:
        return password_hasher.verify(password, encoded)
    except (ValueError, UnknownHashError):
        # Reject old tutorial placeholder hashes.
        return False

def create_session(db, user):
    now = datetime.now(timezone.utc)
    expires = now + timedelta(minutes=settings.token_minutes)
    sid = uuid4().hex
    db.execute(delete(AuthSession).where(AuthSession.expires_at <= now_utc()))
    db.add(AuthSession(id=sid, user_id=user.id, expires_at=expires.replace(tzinfo=None)))
    return jwt.encode({'sub': str(user.id), 'sid': sid, 'iat': now, 'exp': expires,
                       'pwd': password_version(user),
                       'iss': 'online-library', 'aud': 'online-library', 'type': 'access'},
                      settings.jwt_secret, algorithm='HS256')

def unauthorized():
    return HTTPException(401, 'Потрібно увійти в систему.', headers={'WWW-Authenticate': 'Bearer'})

def decode_token(token):
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=['HS256'],
                             issuer='online-library', audience='online-library',
                             options={'require': ['sub', 'sid', 'iat', 'exp', 'iss', 'aud', 'type', 'pwd']})
        if payload['type'] != 'access' or not isinstance(payload['sid'], str) or int(payload['sub']) <= 0:
            raise ValueError()
        return payload
    except (jwt.InvalidTokenError, ValueError, TypeError):
        raise unauthorized() from None

SESSION_COOKIE = 'library_session'


def check_browser_request(request):
    # A custom header prevents cross-site HTML forms; Origin also blocks sibling sites.
    if request.headers.get('x-library-client') != 'web':
        raise HTTPException(403, 'Оновіть сторінку та повторіть дію.')
    if request.headers.get('sec-fetch-site') == 'cross-site':
        raise HTTPException(403, 'Запит з іншого сайту заборонено.')
    origin = request.headers.get('origin')
    public = urlsplit(settings.public_url)
    allowed = {f'{public.scheme}://{public.netloc}', str(request.base_url).rstrip('/')}
    if origin and origin not in allowed:
        raise HTTPException(403, 'Запит з іншого сайту заборонено.')


def cookie_digest(request):
    value = request.cookies.get(SESSION_COOKIE, '')
    return hashlib.sha256(value.encode()).hexdigest() if 32 <= len(value) <= 256 else None


def browser_user(db, request):
    digest = cookie_digest(request)
    session = db.get(BrowserSession, digest) if digest else None
    if not session or session.expires_at <= now_utc():
        return None
    user = db.get(User, session.user_id)
    if not user or user.is_blocked or not hmac.compare_digest(session.password_version, password_version(user)):
        return None
    return user


def get_current_user(request: Request, db: Db, credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]):
    if credentials is None:
        if not cookie_digest(request):
            raise unauthorized()
        if request.method not in ('GET', 'HEAD', 'OPTIONS'):
            check_browser_request(request)
        user = browser_user(db, request)
        if user is None:
            raise unauthorized()
        return user
    payload = decode_token(credentials.credentials)
    session = db.get(AuthSession, payload['sid'])
    if not session or session.user_id != int(payload['sub']) or session.expires_at <= now_utc():
        raise unauthorized()
    user = db.get(User, session.user_id)
    if user is None:
        raise unauthorized()
    # Also invalidates a stale login racing with a password reset/change.
    if not isinstance(payload['pwd'], str) or not hmac.compare_digest(payload['pwd'], password_version(user)):
        raise unauthorized()
    if user.is_blocked:
        raise HTTPException(403, 'Обліковий запис заблоковано.')
    return user

CurrentUser = Annotated[User, Depends(get_current_user)]

def password_version(user):
    return hmac.new(settings.jwt_secret.encode(), user.hashed_password.encode(), hashlib.sha256).hexdigest()

def require_admin(user: CurrentUser):
    if user.role != 'Admin':
        raise HTTPException(403, 'Потрібні права адміністратора.')
    return user

AdminUser = Annotated[User, Depends(require_admin)]

def revoke_sessions(db, user_id):
    db.execute(delete(AuthSession).where(AuthSession.user_id == user_id))
    db.execute(delete(BrowserSession).where(BrowserSession.user_id == user_id))
