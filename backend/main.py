from contextlib import asynccontextmanager
import logging
import mimetypes
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from backend.core.config import settings
from backend.core.paths import PROJECT_ROOT
from backend.db.database import engine, Base
import backend.db.models as models
from backend.routers import auth, users, admin, books, reviews, catalog_admin, admin_workspace, reading, library, browser_auth
from backend.services.search import initialize_search
from backend.services.storage import StorageUnavailable
from fastapi.staticfiles import StaticFiles
from backend.core.body_limit import UploadBodyLimit
from backend.db.reader_schema import initialize_reader_schema


@asynccontextmanager
async def lifespan(app):
    settings.validate()
    Base.metadata.create_all(bind=engine)
    initialize_reader_schema(engine)
    initialize_search(engine)
    yield


app = FastAPI(title='Онлайн-бібліотека', version='0.6.0', lifespan=lifespan)
app.add_middleware(UploadBodyLimit)
for router in (auth.router, users.router, admin.router, books.router, reviews.router, catalog_admin.router, admin_workspace.router, reading.router, library.router, browser_auth.router):
    app.include_router(router)


@app.exception_handler(StorageUnavailable)
async def storage_error(request, exc):
    return JSONResponse(status_code=503, content={'detail': 'Файлове сховище тимчасово недоступне. Спробуйте ще раз.'})


@app.exception_handler(SQLAlchemyError)
async def database_error(request, exc):
    logging.getLogger(__name__).error('Database operation failed (%s)', type(exc).__name__)
    return JSONResponse(status_code=503, content={'detail': 'База даних тимчасово недоступна.'})


@app.middleware('http')
async def security_headers(request, call_next):
    response = await call_next(request)
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['Referrer-Policy'] = 'no-referrer'
    response.headers['X-Frame-Options'] = 'DENY'
    response.headers['Cache-Control'] = 'no-store'
    return response


@app.get('/health', tags=['System'])
def health():
    with engine.connect() as connection:
        connection.execute(text('SELECT 1'))
    return {'status': 'ok'}


FRONTEND = PROJECT_ROOT / 'frontend' / 'dist'
# Windows may register .mjs as text/plain; module workers require JavaScript MIME.
mimetypes.add_type('text/javascript', '.mjs')
app.mount('/assets', StaticFiles(directory=FRONTEND / 'assets', check_dir=False), name='frontend-assets')
app.mount('/pdfjs', StaticFiles(directory=FRONTEND / 'pdfjs', check_dir=False), name='pdfjs-resources')


@app.get('/', include_in_schema=False)
@app.get('/book/{book_id}', include_in_schema=False)
@app.get('/read/{book_id}', include_in_schema=False)
@app.get('/my-reading', include_in_schema=False)
@app.get('/account', include_in_schema=False)
@app.get('/favorites', include_in_schema=False)
@app.get('/my-reviews', include_in_schema=False)
@app.get('/admin', include_in_schema=False)
@app.get('/admin/catalog', include_in_schema=False)
@app.get('/admin/catalog/{book_id}', include_in_schema=False)
@app.get('/admin/readers', include_in_schema=False)
@app.get('/admin/moderation', include_in_schema=False)
@app.get('/admin/log', include_in_schema=False)
@app.get('/admin/logout', include_in_schema=False)
def web_app():
    return FileResponse(FRONTEND / 'index.html')


@app.get('/{path:path}', include_in_schema=False)
def missing_page(path: str, request: Request):
    if 'text/html' in request.headers.get('accept', ''):
        return FileResponse(FRONTEND / 'index.html', status_code=404)
    return JSONResponse({'detail': 'Сторінку не знайдено.'}, status_code=404)
