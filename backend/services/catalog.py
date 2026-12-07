"""Shared catalogue operations and a durable object cleanup queue."""
from fastapi import HTTPException
from sqlalchemy import Float, cast, func
from backend.db.models import Book, Review, StorageCleanup
from backend.services.storage import managed_key, StorageUnavailable
from backend.schemas.catalog import BookResponse, BookPage
from backend.services.search import apply_search
import hashlib
import json


def book_version(book):
    values = [getattr(book, name) for name in ('id', 'title', 'author', 'category', 'description',
              'publication_year', 'average_rating', 'is_public', 'file_url', 'cover_url')]
    return hashlib.sha256(json.dumps(values, ensure_ascii=False).encode()).hexdigest()


def file_revision(book):
    return hashlib.sha256(book.file_url.encode()).hexdigest() if managed_key(book.file_url) else None


def check_version(book, if_match):
    if if_match is not None and if_match.strip('"') != book_version(book):
        raise HTTPException(409, 'Книгу вже змінив інший адміністратор. Оновіть сторінку перед збереженням.')


def recompute_rating(db, book_id):
    db.flush()
    rating = db.query(func.avg(cast(Review.rating_value, Float))).filter(
        Review.book_id == book_id, Review.is_approved == True).scalar()
    db.get(Book, book_id).average_rating = rating


def book_response(book, admin=False):
    base = '/admin/books' if admin else '/books'
    file_exists = managed_key(book.file_url)
    return BookResponse(
        id=book.id, title=book.title, author=book.author, category=book.category,
        description=book.description, publication_year=book.publication_year,
        average_rating=book.average_rating, is_public=bool(book.is_public),
        cover_url=f'{base}/{book.id}/cover' if managed_key(book.cover_url) else None,
        file_url=f'{base}/{book.id}/file' if file_exists else None,
        file_format=book.file_url.rsplit('.', 1)[-1].upper() if file_exists else None,
        version=book_version(book), file_revision=file_revision(book))


def find_book(db, book_id, admin=False, lock=False):
    query = db.query(Book).filter(Book.id == book_id)
    if not admin:
        query = query.filter(Book.is_public == True)
    if lock:
        query = query.with_hint(Book, 'WITH (UPDLOCK, ROWLOCK)', dialect_name='mssql').populate_existing()
    book = query.first()
    if not book:
        raise HTTPException(404, 'Книгу не знайдено.')
    return book


def list_books(db, page, page_size, q='', category=None, sort='title', visibility='public', admin=False):
    query = db.query(Book)
    if not admin or visibility == 'public':
        query = query.filter(Book.is_public == True)
    elif visibility == 'draft':
        query = query.filter(Book.is_public == False)
    if q.strip():
        query = apply_search(query, db, q.strip())
    if category:
        query = query.filter(Book.category == category)
    total = query.count()
    order = {'title': Book.title.asc(), 'newest': Book.id.desc(),
             'rating': func.coalesce(Book.average_rating, 0).desc(),
             'year': func.coalesce(Book.publication_year, 0).desc()}[sort]
    ordered = query.order_by(order)
    if sort != 'newest':
        ordered = ordered.order_by(Book.id)
    books = ordered.offset((page - 1) * page_size).limit(page_size).all()
    return BookPage(items=[book_response(book, admin) for book in books], total=total, page=page, page_size=page_size)


def queue_cleanup(db, key):
    if managed_key(key) and not db.get(StorageCleanup, key):
        db.add(StorageCleanup(object_key=key))


def cleanup_storage(db, storage, limit=20):
    for task in db.query(StorageCleanup).limit(limit).all():
        try:
            storage.remove(task.object_key)
        except StorageUnavailable:
            break  # Keep tasks for the next request or an explicit retry.
        db.delete(task)
    db.commit()
