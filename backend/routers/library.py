from fastapi import APIRouter, Query
from pydantic import Field, field_validator
from backend.services.catalog import book_response, find_book, recompute_rating
from backend.schemas.catalog import BookPage
from backend.db.models import Book, Favorite, Review
from backend.schemas.users import InputModel
from backend.core.security import CurrentUser, Db

router = APIRouter(tags=['Personal library'])


class ReviewInput(InputModel):
    rating_value: float = Field(ge=1, le=5, multiple_of=0.5, allow_inf_nan=False)

    @field_validator('rating_value', mode='before')
    @classmethod
    def numeric_rating(cls, value):
        if type(value) not in (int, float):
            raise ValueError('Оцінка має бути числом від 1 до 5 із кроком 0,5.')
        return value
    comment_text: str = Field(default='', max_length=1000)

    @field_validator('comment_text')
    @classmethod
    def clean_comment(cls, value):
        return value.strip()


def own_review(review):
    return {'id': review.id, 'book_id': review.book_id,
            'rating_value': review.rating_value, 'comment_text': review.comment_text,
            'is_approved': review.is_approved, 'created_at': review.created_at}


@router.get('/users/me/favorites', response_model=BookPage)
def favorites(user: CurrentUser, db: Db, page: int = Query(1, ge=1),
              page_size: int = Query(12, ge=1, le=50)):
    query = db.query(Book).join(Favorite, Favorite.book_id == Book.id).filter(
        Favorite.user_id == user.id, Book.is_public == True)
    total = query.count()
    rows = query.order_by(Book.title, Book.id).offset((page - 1) * page_size).limit(page_size).all()
    return BookPage(items=[book_response(b) for b in rows], total=total, page=page, page_size=page_size)


@router.get('/users/me/favorites/{book_id}')
def favorite_status(book_id: int, user: CurrentUser, db: Db):
    find_book(db, book_id)
    return {'is_favorite': db.get(Favorite, (user.id, book_id)) is not None}


@router.put('/users/me/favorites/{book_id}', status_code=204)
def add_favorite(book_id: int, user: CurrentUser, db: Db):
    # The same book lock serializes repeated requests, including two browser tabs.
    find_book(db, book_id, lock=True)
    if not db.get(Favorite, (user.id, book_id)):
        db.add(Favorite(user_id=user.id, book_id=book_id))
    db.commit()


@router.delete('/users/me/favorites/{book_id}', status_code=204)
def remove_favorite(book_id: int, user: CurrentUser, db: Db):
    db.query(Favorite).filter_by(user_id=user.id, book_id=book_id).delete()
    db.commit()


@router.get('/users/me/reviews')
def my_reviews(user: CurrentUser, db: Db, page: int = Query(1, ge=1),
               page_size: int = Query(10, ge=1, le=50)):
    query = db.query(Review, Book).join(Book, Book.id == Review.book_id).filter(
        Review.user_id == user.id, Book.is_public == True)
    total = query.count()
    rows = query.order_by(Review.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return {'items': [{**own_review(r), 'book': book_response(b)} for r, b in rows],
            'total': total, 'page': page, 'page_size': page_size}


@router.get('/books/{book_id}/my-review')
def get_my_review(book_id: int, user: CurrentUser, db: Db):
    find_book(db, book_id)
    review = db.query(Review).filter_by(book_id=book_id, user_id=user.id).order_by(Review.id.desc()).first()
    return own_review(review) if review else None


@router.put('/books/{book_id}/my-review')
def save_review(book_id: int, data: ReviewInput, user: CurrentUser, db: Db):
    find_book(db, book_id, lock=True)
    reviews = db.query(Review).filter_by(book_id=book_id, user_id=user.id).order_by(Review.id.desc()).all()
    review = reviews[0] if reviews else Review(book_id=book_id, user_id=user.id)
    # Old coursework data may contain duplicates: keep one personal review.
    for duplicate in reviews[1:]:
        db.delete(duplicate)
    review.rating_value = data.rating_value
    review.comment_text = data.comment_text or None
    review.is_approved = False
    db.add(review)
    recompute_rating(db, book_id)
    db.commit()
    db.refresh(review)
    return own_review(review)


@router.delete('/books/{book_id}/my-review', status_code=204)
def remove_review(book_id: int, user: CurrentUser, db: Db):
    find_book(db, book_id, admin=True, lock=True)
    db.query(Review).filter_by(book_id=book_id, user_id=user.id).delete()
    recompute_rating(db, book_id)
    db.commit()
