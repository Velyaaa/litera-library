"""Real HTTP + SQL full-text + private MinIO lifecycle; disposes only its synthetic book."""
import json
import sys
import time
from pathlib import Path
from uuid import uuid4
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import httpx
from backend.db.database import SessionLocal
from backend.db.models import AdminAudit, Book
from backend.services.storage import get_storage, StorageMissing
from tests.test_catalog import pdf_bytes, epub_bytes, cover_bytes


def main():
    credentials = json.loads(Path('.local-admin.txt').read_text(encoding='utf-8'))
    marker = uuid4().hex
    bid = None
    with httpx.Client(base_url='http://127.0.0.1:8000', trust_env=False, timeout=30) as client:
        response = client.post('/auth/login', json={'email': credentials['email'], 'password': credentials['password']})
        assert response.status_code == 200, response.text
        headers = {'Authorization': 'Bearer ' + response.json()['access_token']}
        try:
            response = client.post('/admin/books', headers=headers, json={
                'title': 'Перевірка ' + marker, 'author': 'Тестовий Автор',
                'category': 'Тестові матеріали', 'description': 'Тимчасовий запис перевірки.'})
            assert response.status_code == 201, response.text
            bid = response.json()['id']
            assert client.get(f'/books/{bid}').status_code == 404
            response = client.post(f'/admin/books/{bid}/file', headers=headers, files={'file': ('test.pdf', pdf_bytes())})
            assert response.status_code == 200, response.text
            response = client.post(f'/admin/books/{bid}/cover', headers=headers, files={'file': ('cover.png', cover_bytes())})
            assert response.status_code == 200, response.text
            assert client.patch(f'/admin/books/{bid}', headers=headers, json={'is_public': True}).status_code == 200
            assert client.get(f'/books/{bid}/file', headers={'Range': 'bytes=0-4'}).content == b'%PDF-'
            assert client.get(f'/books/{bid}/cover').status_code == 200
            with SessionLocal() as db:
                old_key = db.get(Book, bid).file_url
            storage = get_storage()
            assert client.get(f'http://127.0.0.1:9000/{storage.bucket}/{old_key}').status_code == 403
            for _ in range(80):
                result = client.get('/books', params={'q': marker + ' Автор'}).json()
                if result.get('total') == 1:
                    break
                time.sleep(.25)
            assert result['total'] == 1, result
            epub = epub_bytes()
            response = client.post(f'/admin/books/{bid}/file', headers=headers, files={'file': ('test.epub', epub)})
            assert response.status_code == 200, response.text
            try:
                storage.stat(old_key)
            except StorageMissing:
                pass
            else:
                raise AssertionError('Old object was not removed')
            assert client.get(f'/books/{bid}/file').content == epub
            assert client.patch(f'/admin/books/{bid}', headers=headers, json={'is_public': False}).status_code == 200
            assert client.get(f'/books/{bid}/file').status_code == 404
            print('PASS: real MinIO upload/cover/replacement, private bucket, PDF range, cross-column SQL full-text and hidden-book protection.')
        finally:
            if bid is not None:
                response = client.delete(f'/admin/books/{bid}', headers=headers)
                assert response.status_code == 204, response.text
                with SessionLocal() as db:
                    db.query(AdminAudit).filter_by(entity='book', entity_id=bid).delete()
                    db.commit()
            client.post('/auth/logout', headers=headers)


if __name__ == '__main__':
    main()
