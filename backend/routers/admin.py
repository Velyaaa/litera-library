from fastapi import APIRouter, Query
from backend.db.models import User
from backend.schemas.users import UserResponse
from backend.core.security import AdminUser, Db

router = APIRouter(prefix='/admin', tags=['Administration'])


@router.get('/users', response_model=list[UserResponse])
def list_users(admin: AdminUser, db: Db, offset: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=100)):
    return db.query(User).order_by(User.id).offset(offset).limit(limit).all()
