from typing import Annotated, Literal
from uuid import uuid4
from fastapi import APIRouter, Depends, File, Header, HTTPException, Query, Request, UploadFile
from sqlalchemy import delete
from backend.services.catalog import book_response, cleanup_storage, find_book, list_books, queue_cleanup, check_version
from backend.schemas.catalog import BookCreate, BookPage, BookResponse, BookUpdate
from backend.services.file_responses import serve_file
from backend.db.models import Book, Favorite, ReadingBookmark, ReadingProgress, Review
from backend.core.security import AdminUser, Db
from backend.services.storage import get_storage, managed_key
from backend.services.uploads import validate_book, validate_cover
from backend.services.audit import record_change

router = APIRouter(prefix='/admin/books', tags=['Catalogue administration'])
Storage = Annotated[object, Depends(get_storage)]


@router.get('', response_model=BookPage)
def catalogue(admin: AdminUser, db: Db, page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
              q: str = Query('', max_length=200), category: str | None = Query(None, max_length=50),
              sort: Literal['title', 'newest', 'rating', 'year'] = 'newest',
              visibility: Literal['all', 'public', 'draft'] = 'all'):
    return list_books(db, page, page_size, q, category, sort, visibility, admin=True)


@router.post('', response_model=BookResponse, status_code=201)
def create_book(data: BookCreate, admin: AdminUser, db: Db):
    book = Book(**data.model_dump(), is_public=False)
    db.add(book)
    db.flush()
    record_change(db, admin, 'create', 'book', book.id, book.title)
    db.commit()
    db.refresh(book)
    return book_response(book, admin=True)


@router.get('/{book_id}', response_model=BookResponse)
def detail(book_id: int, admin: AdminUser, db: Db):
    return book_response(find_book(db, book_id, admin=True), admin=True)


@router.patch('/{book_id}', response_model=BookResponse)
def edit_book(book_id: int, data: BookUpdate, admin: AdminUser, db: Db, if_match: str | None = Header(None)):
    book = find_book(db, book_id, admin=True, lock=True)
    check_version(book, if_match)
    if data.is_public and not managed_key(book.file_url):
        raise HTTPException(409, 'Перед публікацією завантажте файл книги.')
    for name, value in data.model_dump(exclude_unset=True).items():
        setattr(book, name, value)
    names = {'title': 'назва', 'author': 'автор', 'category': 'жанр', 'description': 'анотація',
             'publication_year': 'рік видання', 'is_public': 'видимість'}
    record_change(db, admin, 'update', 'book', book.id, book.title + ': ' + ', '.join(names[n] for n in sorted(data.model_fields_set)))
    db.commit()
    db.refresh(book)
    return book_response(book, admin=True)


@router.delete('/{book_id}', status_code=204)
def delete_book(book_id: int, admin: AdminUser, db: Db, storage: Storage, if_match: str | None = Header(None)):
    book = find_book(db, book_id, admin=True, lock=True)
    check_version(book, if_match)
    queue_cleanup(db, book.file_url)
    queue_cleanup(db, book.cover_url)
    for model in (Favorite, ReadingBookmark, ReadingProgress, Review):
        db.execute(delete(model).where(model.book_id == book_id))
    record_change(db, admin, 'delete', 'book', book.id, book.title)
    db.execute(delete(Book).where(Book.id == book_id))
    db.commit()
    cleanup_storage(db, storage)


def replace_asset(book_id, upload, db, storage, admin, cover=False, if_match=None):
    stream, size, extension, media_type = validate_cover(upload) if cover else validate_book(upload)
    book = find_book(db, book_id, admin=True, lock=True)
    check_version(book, if_match)
    attribute = 'cover_url' if cover else 'file_url'
    key = ('covers/' if cover else 'books/') + uuid4().hex + extension
    old = getattr(book, attribute)
    storage.put(key, stream, size, media_type)
    try:
        setattr(book, attribute, key)
        queue_cleanup(db, old)
        record_change(db, admin, 'upload-cover' if cover else 'upload-file', 'book', book.id, book.title)
        db.commit()
    except Exception:
        db.rollback()
        # A failed SQL transaction cannot leave the new upload visible to readers.
        try:
            storage.remove(key)
        except Exception:
            queue_cleanup(db, key)
            db.commit()
        raise
    db.refresh(book)
    result = book_response(book, admin=True)
    cleanup_storage(db, storage)
    return result


@router.post('/{book_id}/file', response_model=BookResponse)
def upload_file(book_id: int, admin: AdminUser, db: Db, storage: Storage, file: UploadFile = File(), if_match: str | None = Header(None)):
    return replace_asset(book_id, file, db, storage, admin, if_match=if_match)


@router.post('/{book_id}/cover', response_model=BookResponse)
def upload_cover(book_id: int, admin: AdminUser, db: Db, storage: Storage, file: UploadFile = File(), if_match: str | None = Header(None)):
    return replace_asset(book_id, file, db, storage, admin, cover=True, if_match=if_match)


@router.delete('/{book_id}/cover', response_model=BookResponse)
def remove_cover(book_id: int, admin: AdminUser, db: Db, storage: Storage, if_match: str | None = Header(None)):
    book = find_book(db, book_id, admin=True, lock=True)
    check_version(book, if_match)
    queue_cleanup(db, book.cover_url)
    book.cover_url = None
    record_change(db, admin, 'remove-cover', 'book', book.id, book.title)
    db.commit()
    result = book_response(book, admin=True)
    cleanup_storage(db, storage)
    return result


@router.delete('/{book_id}/file', response_model=BookResponse)
def remove_file(book_id: int, admin: AdminUser, db: Db, storage: Storage, if_match: str | None = Header(None)):
    book = find_book(db, book_id, admin=True, lock=True)
    check_version(book, if_match)
    queue_cleanup(db, book.file_url)
    book.file_url = None
    book.is_public = False
    record_change(db, admin, 'remove-file', 'book', book.id, book.title)
    db.commit()
    result = book_response(book, admin=True)
    cleanup_storage(db, storage)
    return result


@router.api_route('/{book_id}/file', methods=['GET', 'HEAD'])
def preview_file(book_id: int, request: Request, admin: AdminUser, db: Db, storage: Storage,
                 range: str | None = Header(None)):
    book = find_book(db, book_id, admin=True)
    return serve_file(storage, book.file_url, range, request.method == 'HEAD', title=book.title)


@router.api_route('/{book_id}/cover', methods=['GET', 'HEAD'])
def preview_cover(book_id: int, request: Request, admin: AdminUser, db: Db, storage: Storage,
                  range: str | None = Header(None)):
    return serve_file(storage, find_book(db, book_id, admin=True).cover_url, range, request.method == 'HEAD')
