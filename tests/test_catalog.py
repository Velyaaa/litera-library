from io import BytesIO
from types import SimpleNamespace
import hashlib
import time
import zipfile
import pytest
from PIL import Image
from pypdf import PdfWriter
from backend.db.models import AdminAudit, Book, Favorite, ReadingBookmark, Review, StorageCleanup, User
from backend.core.security import hash_password
from backend.services.storage import get_storage, StorageMissing, StorageUnavailable
from tests.test_auth import login


def pdf_bytes():
    output = BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=300)
    writer.write(output)
    return output.getvalue()


def epub_bytes(extra=None):
    output = BytesIO()
    with zipfile.ZipFile(output, 'w') as archive:
        archive.writestr('mimetype', 'application/epub+zip')
        archive.writestr('META-INF/container.xml', '<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="OPS/book.opf"/></rootfiles></container>')
        archive.writestr('OPS/book.opf', '<package xmlns="http://www.idpf.org/2007/opf"><manifest><item id="chapter" href="chapter.xhtml" media-type="application/xhtml+xml"/></manifest><spine><itemref idref="chapter"/></spine></package>')
        archive.writestr('OPS/chapter.xhtml', '<html xmlns="http://www.w3.org/1999/xhtml"><body><p>Тестова книга</p></body></html>')
        if extra:
            archive.writestr(*extra)
    return output.getvalue()


def cover_bytes():
    output = BytesIO()
    Image.new('RGB', (100, 150), '#335a48').save(output, format='PNG')
    return output.getvalue()


class MemoryStorage:
    def __init__(self):
        self.objects = {}
        self.offline = False
    def check(self):
        if self.offline:
            raise StorageUnavailable()
    def put(self, key, stream, size, media_type):
        self.check()
        self.objects[key] = stream.read(size)
    def stat(self, key):
        self.check()
        if key not in self.objects:
            raise StorageMissing()
        data = self.objects[key]
        return SimpleNamespace(size=len(data), etag=hashlib.md5(data).hexdigest())
    def open(self, key, offset=0, length=0):
        self.stat(key)
        data = self.objects[key][offset:offset+length] if length else self.objects[key][offset:]
        return SimpleNamespace(stream=lambda size: (data[i:i+size] for i in range(0, len(data), size)), close=lambda: None, release_conn=lambda: None)
    def remove(self, key):
        self.check()
        self.objects.pop(key, None)


@pytest.fixture
def catalogue(context):
    client, factory, _ = context
    import backend.main as main
    storage = MemoryStorage()
    main.app.dependency_overrides[get_storage] = lambda: storage
    with factory() as db:
        admin = User(full_name='Адміністратор', email='catalog-admin@example.com',
                     hashed_password=hash_password('AdminPass123'), role='Admin', is_blocked=False)
        db.add(admin)
        db.commit()
    headers = login(client, {'email': 'catalog-admin@example.com', 'password': 'AdminPass123'})
    return client, factory, storage, headers


def create_book(client, headers, **changes):
    response = client.post('/admin/books', headers=headers, json={
        'title': 'Захар Беркут', 'author': 'Іван Франко', 'category': 'Історична проза',
        'description': 'Історична повість', 'publication_year': 1883} | changes)
    assert response.status_code == 201, response.text
    return response.json()


def upload(client, headers, bid, data=None, name='book.pdf'):
    response = client.post(f'/admin/books/{bid}/file', headers=headers,
                           files={'file': (name, pdf_bytes() if data is None else data)})
    return response


def publish(client, headers, bid):
    response = client.patch(f'/admin/books/{bid}', headers=headers, json={'is_public': True})
    assert response.status_code == 200, response.text
    return response.json()


def wait_search(client, query, expected):
    # SQL Server populates its full-text index asynchronously.
    for _ in range(60):
        response = client.get('/books', params={'q': query})
        assert response.status_code == 200, response.text
        if response.json()['total'] == expected:
            return response.json()
        time.sleep(.25)
    assert response.json()['total'] == expected, response.text


def test_draft_workflow_and_public_access(catalogue):
    client, factory, storage, headers = catalogue
    book = create_book(client, headers)
    bid = book['id']
    assert not book['is_public'] and len(book['version']) == 64
    for path in (f'/books/{bid}', f'/books/{bid}/file', f'/books/{bid}/cover'):
        assert client.get(path).status_code == 404
    assert client.get('/books').json()['total'] == 0
    assert client.patch(f'/admin/books/{bid}', headers=headers, json={'is_public': True}).status_code == 409
    response = upload(client, headers, bid)
    assert response.status_code == 200, response.text
    assert response.json()['file_format'] == 'PDF'
    assert 'books/' not in response.json()['file_url'].removeprefix('/admin/books/')
    response = client.post(f'/admin/books/{bid}/cover', headers=headers, files={'file': ('cover.png', cover_bytes())})
    assert response.status_code == 200, response.text
    publish(client, headers, bid)
    assert client.get(f'/books/{bid}').status_code == 200
    assert client.get(f'/books/{bid}/file').content == pdf_bytes()
    assert client.get(f'/books/{bid}/cover').headers['content-type'] == 'image/jpeg'
    assert client.get('/books/categories').json() == ['Історична проза']
    assert client.patch(f'/admin/books/{bid}', headers=headers, json={'is_public': False}).status_code == 200
    assert client.get(f'/books/{bid}/file').status_code == 404
    with factory() as db:
        assert db.query(AdminAudit).count() == 5


@pytest.mark.parametrize('patch', [{'title': ''}, {'title': '   '}, {'publication_year': 0}, {'publication_year': 2101}, {'author': None}, {'file_url': 'https://evil.invalid'}])
def test_invalid_book_metadata(catalogue, patch):
    client, _, _, headers = catalogue
    data = {'title': 'Книга', 'author': 'Автор', 'category': 'Проза'}
    assert client.post('/admin/books', headers=headers, json=data | patch).status_code == 422


@pytest.mark.parametrize('patch', [{'title': None}, {'author': None}, {'category': None}, {'description': None}, {'is_public': None}, {'cover_url': 'x'}])
def test_invalid_patch(catalogue, patch):
    client, _, _, headers = catalogue
    book = create_book(client, headers)
    assert client.patch('/admin/books/'+str(book['id']), headers=headers, json=patch).status_code == 422


@pytest.mark.parametrize('name,body,status', [('book.pdf', b'not a pdf',400),('book.exe',b'MZ',415),('book.epub',b'not a zip',400),('empty.pdf',b'',400),('traversal.epub',epub_bytes(('../escape.txt','bad')),400)])
def test_reject_invalid_uploads(catalogue, name, body, status):
    client, factory, storage, headers = catalogue
    book = create_book(client, headers)
    assert upload(client, headers, book['id'], body, name).status_code == status
    assert not storage.objects
    with factory() as db:
        assert db.get(Book, book['id']).file_url is None


def test_epub_upload(catalogue):
    client, _, _, headers = catalogue
    book = create_book(client, headers)
    response = upload(client, headers, book['id'], epub_bytes(), 'book.epub')
    assert response.status_code == 200, response.text
    assert response.json()['file_format'] == 'EPUB'


def test_cover_rejects_disguised_svg(catalogue):
    client, _, storage, headers = catalogue
    book = create_book(client, headers)
    response = client.post(f'/admin/books/{book["id"]}/cover', headers=headers,
                           files={'file': ('cover.png', b'<svg><script>alert(1)</script></svg>')})
    assert response.status_code == 400 and not storage.objects


def test_replacing_assets_cleans_old_objects(catalogue):
    client, factory, storage, headers = catalogue
    book = create_book(client, headers)
    assert upload(client, headers, book['id']).status_code == 200
    old = set(storage.objects)
    assert upload(client, headers, book['id'], epub_bytes(), 'book.epub').status_code == 200
    assert len(storage.objects) == 1 and not old.intersection(storage.objects)
    with factory() as db:
        assert db.query(StorageCleanup).count() == 0


@pytest.mark.parametrize('range_header,expected,status', [('bytes=0-4',b'%PDF-',206),('bytes=-5',None,206),('bytes=5-',None,206),('bytes=999999-',None,416),('bytes=0-2,4-5',None,416),('bytes=-0',None,416)])
def test_range_and_head(catalogue, range_header, expected, status):
    client, _, _, headers = catalogue
    book = create_book(client, headers)
    upload(client, headers, book['id'])
    publish(client, headers, book['id'])
    response = client.get(f'/books/{book["id"]}/file', headers={'Range': range_header})
    assert response.status_code == status, response.text
    if expected:
        assert response.content == expected
    if status == 206:
        assert len(response.content) == int(response.headers['content-length'])
        assert response.headers['accept-ranges'] == 'bytes'
    head = client.head(f'/books/{book["id"]}/file')
    assert head.status_code == 200 and not head.content
    assert int(head.headers['content-length']) == len(pdf_bytes())


def test_fulltext_search_filters_sorting_pagination(catalogue):
    client, _, _, headers = catalogue
    for i, data in enumerate([{}, {'title':'Кобзар','author':'Тарас Шевченко','category':'Поезія','publication_year':1840}, {'title':'Прихована книга','author':'Іван Франко'}]):
        book = create_book(client, headers, **data)
        upload(client, headers, book['id'])
        if i < 2:
            publish(client, headers, book['id'])
    assert wait_search(client, 'Франко', 1)['items'][0]['title'] == 'Захар Беркут'
    assert wait_search(client, 'Захар Франко', 1)['items'][0]['author'] == 'Іван Франко'
    assert client.get('/books',params={'category':'Поезія'}).json()['total'] == 1
    page = client.get('/books',params={'page_size':1,'page':2,'sort':'year'}).json()
    assert page['total'] == 2 and page['items'][0]['title'] == 'Кобзар'
    assert client.get('/books',params={'q':'" OR 1=1 --'}).status_code == 200
    assert client.get('/books',params={'q':'%_'}).json()['total'] == 0


def test_delete_removes_dependents_and_files(catalogue):
    client, factory, storage, headers = catalogue
    book = create_book(client, headers)
    upload(client, headers, book['id'])
    with factory() as db:
        user = db.query(User).first()
        db.add_all([Review(book_id=book['id'],user_id=user.id,rating_value=5),
                    Favorite(book_id=book['id'],user_id=user.id),
                    ReadingBookmark(book_id=book['id'],user_id=user.id,locator_data='1')])
        db.commit()
    assert client.delete('/admin/books/'+str(book['id']),headers=headers).status_code == 204
    assert not storage.objects
    with factory() as db:
        for model in (Book,Review,Favorite,ReadingBookmark):
            assert db.query(model).count() == 0
        assert db.query(AdminAudit).filter_by(action='delete').count() == 1


def test_storage_outage_and_deferred_cleanup(catalogue):
    client, factory, storage, headers = catalogue
    book = create_book(client, headers)
    storage.offline = True
    assert upload(client,headers,book['id']).status_code == 503
    storage.offline = False
    upload(client,headers,book['id'])
    storage.offline = True
    assert client.delete('/admin/books/'+str(book['id']),headers=headers).status_code == 204
    with factory() as db:
        assert db.query(StorageCleanup).count() == 1
    storage.offline = False
    assert client.post('/admin/storage-cleanup',headers=headers).json()['remaining'] == 0
    assert not storage.objects


def test_stale_editor_is_rejected(catalogue):
    client, _, _, headers = catalogue
    book = create_book(client, headers)
    stale = headers | {'If-Match': book['version']}
    path = '/admin/books/'+str(book['id'])
    assert client.patch(path,headers=stale,json={'title':'Нова назва'}).status_code == 200
    assert client.patch(path,headers=stale,json={'title':'Втрачена зміна'}).status_code == 409
    assert client.delete(path,headers=stale).status_code == 409
    assert client.get(path,headers=headers).json()['title'] == 'Нова назва'


def test_review_moderation_and_rating(catalogue):
    client, factory, _, headers = catalogue
    book = create_book(client, headers)
    upload(client,headers,book['id'])
    publish(client,headers,book['id'])
    with factory() as db:
        review = Review(book_id=book['id'],user_id=db.query(User).first().id,rating_value=4,comment_text='Хороша книга')
        db.add(review)
        db.commit()
        rid = review.id
    assert client.get(f'/books/{book["id"]}/reviews').json()['total'] == 0
    assert client.patch('/admin/reviews/'+str(rid),headers=headers,json={'is_approved':True}).status_code == 200
    assert client.get(f'/books/{book["id"]}/reviews').json()['total'] == 1
    assert client.get(f'/books/{book["id"]}').json()['average_rating'] == 4
    assert client.delete('/admin/reviews/'+str(rid),headers=headers).status_code == 204
    assert client.get(f'/books/{book["id"]}').json()['average_rating'] is None


def test_block_user_revokes_sessions_and_protects_admin(catalogue):
    client, factory, _, headers = catalogue
    data={'email':'reader@example.com','full_name':'Тестовий Читач','password':'Password123'}
    uid=client.post('/auth/register',json=data).json()['id']
    reader=login(client,data)
    assert client.patch(f'/admin/users/{uid}/block',headers=headers,json={'is_blocked':True}).status_code == 200
    assert client.get('/users/me',headers=reader).status_code == 401
    assert client.patch(f'/admin/users/{uid}/block',headers=headers,json={'is_blocked':False}).status_code == 200
    assert client.get('/users/me',headers=reader).status_code == 401
    with factory() as db:
        aid=db.query(User).filter_by(role='Admin').one().id
    assert client.patch(f'/admin/users/{aid}/block',headers=headers,json={'is_blocked':True}).status_code == 409
    assert client.get('/admin/accounts?status=active',headers=headers).json()['total'] == 2


@pytest.mark.parametrize('path', ['/admin/books','/admin/overview','/admin/accounts','/admin/reviews','/admin/activity'])
def test_admin_endpoints_forbidden_for_readers(registered,path):
    (client,_,_),data,_=registered
    assert client.get(path).status_code == 401
    assert client.get(path,headers=login(client,data)).status_code == 403


def test_removing_file_unpublishes_book(catalogue):
    client, factory, storage, headers = catalogue
    book = create_book(client, headers)
    upload(client, headers, book['id'])
    publish(client, headers, book['id'])
    response = client.delete(f'/admin/books/{book["id"]}/file', headers=headers)
    assert response.status_code == 200
    assert not response.json()['is_public'] and response.json()['file_url'] is None
    assert client.get(f'/books/{book["id"]}').status_code == 404
    assert not storage.objects


def test_upload_body_is_bounded(catalogue, monkeypatch):
    from backend.core.body_limit import UploadBodyLimit
    client, _, _, headers = catalogue
    book = create_book(client, headers)
    monkeypatch.setattr(UploadBodyLimit, 'limit', 100)
    response = upload(client, headers, book['id'])
    assert response.status_code == 413


def test_reject_oversized_upload_before_storage(catalogue, monkeypatch):
    import backend.services.uploads as uploads
    client, _, storage, headers = catalogue
    book = create_book(client, headers)
    monkeypatch.setattr(uploads, 'BOOK_LIMIT', 20)
    assert upload(client, headers, book['id']).status_code == 413
    assert not storage.objects


def test_missing_storage_object_returns_404(catalogue):
    client, _, storage, headers = catalogue
    book = create_book(client, headers)
    upload(client, headers, book['id'])
    publish(client, headers, book['id'])
    storage.objects.clear()
    assert client.get(f'/books/{book["id"]}/file').status_code == 404


def test_reader_cannot_mutate_catalogue(catalogue):
    client, _, storage, admin_headers = catalogue
    book = create_book(client, admin_headers)
    data={'email':'unauthorized-reader@example.com','full_name':'Звичайний Читач','password':'Password123'}
    client.post('/auth/register',json=data)
    headers=login(client,data)
    path='/admin/books/'+str(book['id'])
    assert client.post('/admin/books',headers=headers,json={'title':'Книга','author':'Автор','category':'Жанр'}).status_code == 403
    assert client.patch(path,headers=headers,json={'title':'Зміна'}).status_code == 403
    assert client.delete(path,headers=headers).status_code == 403
    assert upload(client,headers,book['id']).status_code == 403
    assert not storage.objects


def test_admin_catalogue_default_sort(catalogue):
    client, _, _, headers = catalogue
    first=create_book(client,headers,title='Перша книга')
    second=create_book(client,headers,title='Друга книга')
    response=client.get('/admin/books',headers=headers)
    assert response.status_code == 200, response.text
    assert [b['id'] for b in response.json()['items']] == [second['id'],first['id']]
