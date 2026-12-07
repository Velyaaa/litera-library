from typing import Literal
from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import or_
from backend.services.audit import record_change
from backend.schemas.catalog import BlockRequest, ModerateRequest
from backend.db.models import AdminAudit, Book, PasswordResetToken, Review, StorageCleanup, User
from backend.schemas.users import UserResponse
from backend.core.security import AdminUser, Db, revoke_sessions
from backend.services.catalog import cleanup_storage, find_book, recompute_rating
from backend.services.storage import get_storage
from fastapi import Depends

router = APIRouter(prefix='/admin', tags=['Administration workspace'])


@router.get('/overview')
def overview(admin: AdminUser, db: Db):
    return {'books': db.query(Book).count(),
            'public': db.query(Book).filter(Book.is_public == True).count(),
            'drafts': db.query(Book).filter(Book.is_public == False).count(),
            'users': db.query(User).count(),
            'pending_reviews': db.query(Review).filter(Review.is_approved == False).count()}


@router.get('/accounts')
def accounts(admin: AdminUser, db: Db, q: str = Query('', max_length=100),
             status: Literal['all', 'active', 'blocked'] = 'all',
             page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100)):
    query = db.query(User)
    if q.strip():
        query = query.filter(or_(User.email.contains(q.strip(), autoescape=True),
                                 User.full_name.contains(q.strip(), autoescape=True)))
    if status != 'all':
        query = query.filter(User.is_blocked == (status == 'blocked'))
    return {'items': [UserResponse.model_validate(u) for u in query.order_by(User.id.desc()).offset(
        (page - 1) * page_size).limit(page_size).all()], 'total': query.count(), 'page': page, 'page_size': page_size}


@router.patch('/users/{user_id}/block', response_model=UserResponse)
def block_user(user_id: int, data: BlockRequest, admin: AdminUser, db: Db):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(404, 'Користувача не знайдено.')
    if user.role == 'Admin':
        raise HTTPException(409, 'Адміністративні облікові записи не можна блокувати через цю панель.')
    user.is_blocked = data.is_blocked
    if data.is_blocked:
        revoke_sessions(db, user.id)
        db.query(PasswordResetToken).filter_by(user_id=user.id).delete()
    record_change(db, admin, 'block' if data.is_blocked else 'unblock', 'user', user.id, user.email)
    db.commit()
    db.refresh(user)
    return user


@router.get('/reviews')
def moderation(admin: AdminUser, db: Db, status: Literal['all', 'pending', 'approved'] = 'pending',
               page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100)):
    query = db.query(Review, Book.title, User.full_name).join(Book, Book.id == Review.book_id).outerjoin(User, User.id == Review.user_id)
    if status != 'all':
        query = query.filter(Review.is_approved == (status == 'approved'))
    total = query.count()
    rows = query.order_by(Review.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return {'items': [{'id': r.id, 'book_id': r.book_id, 'book_title': title,
        'author': name or 'Видалений користувач', 'rating_value': r.rating_value, 'comment_text': r.comment_text,
        'created_at': r.created_at, 'is_approved': r.is_approved} for r, title, name in rows],
        'total': total, 'page': page, 'page_size': page_size}


@router.patch('/reviews/{review_id}')
def moderate(review_id: int, data: ModerateRequest, admin: AdminUser, db: Db):
    review = db.get(Review, review_id)
    if not review:
        raise HTTPException(404, 'Відгук не знайдено.')
    find_book(db, review.book_id, admin=True, lock=True)
    review.is_approved = data.is_approved
    recompute_rating(db, review.book_id)
    record_change(db, admin, 'approve' if data.is_approved else 'unapprove', 'review', review.id, f'Книга #{review.book_id}')
    db.commit()
    return {'detail': 'Статус відгуку оновлено.'}


@router.delete('/reviews/{review_id}', status_code=204)
def delete_review(review_id: int, admin: AdminUser, db: Db):
    review = db.get(Review, review_id)
    if not review:
        raise HTTPException(404, 'Відгук не знайдено.')
    book_id = review.book_id
    find_book(db, book_id, admin=True, lock=True)
    db.delete(review)
    recompute_rating(db, book_id)
    record_change(db, admin, 'delete', 'review', review_id, f'Книга #{book_id}')
    db.commit()


@router.get('/activity')
def activity(admin: AdminUser, db: Db, page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100)):
    query = db.query(AdminAudit)
    rows = query.order_by(AdminAudit.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return {'items': [{'id': r.id, 'actor': r.actor, 'action': r.action, 'entity': r.entity,
        'entity_id': r.entity_id, 'summary': r.summary, 'created_at': r.created_at} for r in rows],
        'total': query.count(), 'page': page, 'page_size': page_size}


@router.post('/storage-cleanup')
def retry_cleanup(admin: AdminUser, db: Db, storage=Depends(get_storage)):
    cleanup_storage(db, storage, limit=100)
    return {'remaining': db.query(StorageCleanup).count()}
