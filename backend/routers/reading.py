import json
from fastapi import APIRouter, HTTPException, Query
from backend.services.catalog import find_book, file_revision, book_response
from backend.db.models import Book, ReadingBookmark, ReadingProgress
from backend.schemas.reading import BookmarkCreate, BookmarkResponse, ReadingPosition, ReadingState, SavedProgress
from backend.core.security import CurrentUser, Db, now_utc

router = APIRouter(tags=['Reading'])
MAX_BOOKMARKS = 100


def readable_book(db, book_id, lock=False):
    book = find_book(db, book_id, lock=lock)
    if not file_revision(book):
        raise HTTPException(404, 'Електронний файл ще не додано.')
    return book


def validate_revision(book, data):
    if file_revision(book) != data.file_revision:
        raise HTTPException(409, 'Файл книги оновлено. Відкрийте книгу знову перед збереженням позиції.')
    if book.file_url.rsplit('.', 1)[-1].upper() != data.format:
        raise HTTPException(422, 'Формат позиції не відповідає формату книги.')


def bookmark_response(bookmark):
    return BookmarkResponse(id=bookmark.id, label=bookmark.label or 'Закладка', format=bookmark.format,
                            position=json.loads(bookmark.locator_data), created_at=bookmark.created_at)


@router.get('/reading/{book_id}', response_model=ReadingState)
def state(book_id: int, user: CurrentUser, db: Db):
    book = readable_book(db, book_id)
    revision = file_revision(book)
    progress = db.get(ReadingProgress, (user.id, book_id))
    current = progress if progress and progress.file_revision == revision else None
    bookmarks = db.query(ReadingBookmark).filter_by(user_id=user.id, book_id=book_id,
                 file_revision=revision).order_by(ReadingBookmark.id.desc()).limit(MAX_BOOKMARKS).all()
    return ReadingState(file_revision=revision,
        progress=SavedProgress(format=current.format, position=json.loads(current.locator_data),
            percent=current.percent, updated_at=current.updated_at) if current else None,
        bookmarks=[bookmark_response(item) for item in bookmarks],
        stale=bool(progress and not current))


@router.put('/reading/{book_id}/progress', response_model=SavedProgress)
def save_progress(book_id: int, data: ReadingPosition, user: CurrentUser, db: Db):
    # The book lock serializes upserts and keeps file replacement consistent with saved positions.
    book = readable_book(db, book_id, lock=True)
    validate_revision(book, data)
    progress = db.get(ReadingProgress, (user.id, book_id))
    if progress is None:
        progress = ReadingProgress(user_id=user.id, book_id=book_id)
        db.add(progress)
    progress.file_revision = data.file_revision
    progress.format = data.format
    progress.locator_data = json.dumps(data.locator(), ensure_ascii=False, separators=(',', ':'))
    progress.percent = data.percent
    progress.updated_at = now_utc()
    db.commit()
    return SavedProgress(format=progress.format, position=data.locator(), percent=progress.percent,
                         updated_at=progress.updated_at)


@router.post('/reading/{book_id}/bookmarks', response_model=BookmarkResponse, status_code=201)
def add_bookmark(book_id: int, data: BookmarkCreate, user: CurrentUser, db: Db):
    book = readable_book(db, book_id, lock=True)
    validate_revision(book, data)
    query = db.query(ReadingBookmark).filter_by(user_id=user.id, book_id=book_id, file_revision=data.file_revision)
    locator = json.dumps(data.locator(), ensure_ascii=False, separators=(',', ':'))
    # Compare in Python because SQL Server cannot compare nvarchar(max) via a unique index.
    existing = next((item for item in query.all() if item.locator_data == locator), None)
    if existing:
        existing.label = data.label
        db.commit()
        return bookmark_response(existing)
    if query.count() >= MAX_BOOKMARKS:
        raise HTTPException(409, 'Для однієї книги можна зберегти не більше 100 закладок.')
    bookmark = ReadingBookmark(user_id=user.id, book_id=book_id, file_revision=data.file_revision,
        format=data.format, locator_data=locator, label=data.label, created_at=now_utc())
    db.add(bookmark)
    db.commit()
    db.refresh(bookmark)
    return bookmark_response(bookmark)


@router.delete('/reading/{book_id}/bookmarks/{bookmark_id}', status_code=204)
def remove_bookmark(book_id: int, bookmark_id: int, user: CurrentUser, db: Db):
    readable_book(db, book_id)
    bookmark = db.query(ReadingBookmark).filter_by(id=bookmark_id, book_id=book_id, user_id=user.id).first()
    if bookmark is None:
        raise HTTPException(404, 'Закладку не знайдено.')
    db.delete(bookmark)
    db.commit()


@router.get('/users/me/reading')
def history(user: CurrentUser, db: Db, page: int = Query(1, ge=1), page_size: int = Query(12, ge=1, le=50)):
    query = db.query(ReadingProgress, Book).join(Book, Book.id == ReadingProgress.book_id).filter(
        ReadingProgress.user_id == user.id, Book.is_public == True, Book.file_url.is_not(None))
    rows = query.order_by(ReadingProgress.updated_at.desc(), ReadingProgress.book_id).offset(
        (page - 1) * page_size).limit(page_size).all()
    return {'items': [{'book': book_response(book), 'percent': progress.percent if progress.file_revision == file_revision(book) else 0,
        'stale': progress.file_revision != file_revision(book), 'updated_at': progress.updated_at}
        for progress, book in rows], 'total': query.count(), 'page': page, 'page_size': page_size}
