from typing import Annotated, Literal
from fastapi import APIRouter, Depends, Header, Query, Request
from sqlalchemy import func
from backend.services.catalog import find_book, list_books, book_response
from backend.schemas.catalog import BookPage, BookResponse, PublicReview, ReviewPage
from backend.services.file_responses import serve_file
from backend.db.models import Book, Review, User
from backend.core.security import Db
from backend.services.storage import get_storage
from backend.services.epub_reader import reader_epub
from fastapi.responses import Response

router = APIRouter(prefix='/books', tags=['Catalogue'])
Storage = Annotated[object, Depends(get_storage)]


@router.get('', response_model=BookPage)
def catalogue(db: Db, page: int = Query(1, ge=1), page_size: int = Query(12, ge=1, le=100),
              q: str = Query('', max_length=200), category: str | None = Query(None, max_length=50),
              sort: Literal['title', 'newest', 'rating', 'year'] = 'title'):
    return list_books(db, page, page_size, q, category, sort)


@router.get('/categories', response_model=list[str])
def categories(db: Db):
    return [row[0] for row in db.query(Book.category).filter(Book.is_public == True,
            Book.category.is_not(None), Book.category != '').distinct().order_by(Book.category).all()]


@router.get('/{book_id}', response_model=BookResponse)
def detail(book_id: int, db: Db):
    return book_response(find_book(db, book_id))


@router.get('/{book_id}/reviews', response_model=ReviewPage)
def book_reviews(book_id: int, db: Db, page: int = Query(1, ge=1), page_size: int = Query(10, ge=1, le=50)):
    find_book(db, book_id)
    query = db.query(Review, User.full_name).outerjoin(User, User.id == Review.user_id).filter(
        Review.book_id == book_id, Review.is_approved == True)
    total = query.count()
    rows = query.order_by(Review.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return ReviewPage(items=[PublicReview(id=r.id, author=name or 'Видалений користувач',
        rating_value=r.rating_value, comment_text=r.comment_text, created_at=r.created_at) for r, name in rows],
        total=total, page=page, page_size=page_size)


@router.api_route('/{book_id}/file', methods=['GET', 'HEAD'])
def book_file(book_id: int, request: Request, db: Db, storage: Storage, range: str | None = Header(None)):
    book = find_book(db, book_id)
    return serve_file(storage, book.file_url, range, request.method == 'HEAD', title=book.title)


@router.api_route('/{book_id}/cover', methods=['GET', 'HEAD'])
def book_cover(book_id: int, request: Request, db: Db, storage: Storage, range: str | None = Header(None)):
    return serve_file(storage, find_book(db, book_id).cover_url, range, request.method == 'HEAD')


@router.get('/{book_id}/reader-file')
def reader_file(book_id: int, db: Db, storage: Storage):
    book = find_book(db, book_id)
    from backend.services.storage import managed_key
    if not managed_key(book.file_url) or not book.file_url.endswith('.epub'):
        from fastapi import HTTPException
        raise HTTPException(404, 'EPUB-файл не знайдено.')
    return Response(reader_epub(storage, book.file_url), media_type='application/epub+zip')
