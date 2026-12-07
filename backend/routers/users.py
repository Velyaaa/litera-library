from fastapi import APIRouter, HTTPException, Request
from sqlalchemy.exc import IntegrityError
from backend.db.models import User, PasswordResetToken
from backend.schemas.users import PasswordChange, ProfileUpdate, UserResponse, Message, UserCreate
from backend.core.rate_limit import check_limit
from backend.core.security import CurrentUser, Db, hash_password, revoke_sessions, verify_password

router = APIRouter(prefix='/users', tags=['Users'])


def register_user(db, data, *, commit=True):
    if db.query(User).filter(User.email == data.email).first():
        raise HTTPException(409, 'Користувач з такою поштою вже існує.')
    user = User(full_name=data.full_name, email=data.email,
                hashed_password=hash_password(data.password), role='Reader', is_blocked=False)
    db.add(user)
    try:
        if commit:
            db.commit()
        else:
            db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, 'Користувач з такою поштою вже існує.') from None
    db.refresh(user)
    return user


@router.post('/', response_model=UserResponse, status_code=201, deprecated=True)
def legacy_register(data: UserCreate, request: Request, db: Db):
    """Keep the original registration URL compatible without accepting a role."""
    check_limit(request, 'register', 10)
    return register_user(db, data)


@router.get('/me', response_model=UserResponse)
def me(user: CurrentUser):
    return user


@router.patch('/me', response_model=UserResponse)
def update_profile(data: ProfileUpdate, user: CurrentUser, db: Db):
    user.full_name = data.full_name
    db.commit()
    db.refresh(user)
    return user


@router.post('/me/change-password', response_model=Message)
def change_password(data: PasswordChange, user: CurrentUser, db: Db):
    if not verify_password(data.current_password, user.hashed_password):
        raise HTTPException(400, 'Поточний пароль неправильний.')
    if verify_password(data.password, user.hashed_password):
        raise HTTPException(400, 'Новий пароль має відрізнятися від поточного.')
    user.hashed_password = hash_password(data.password)
    revoke_sessions(db, user.id)
    db.query(PasswordResetToken).filter_by(user_id=user.id).delete()
    db.commit()
    return Message(detail='Пароль змінено. Увійдіть повторно на всіх пристроях.')
