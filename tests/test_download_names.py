from urllib.parse import unquote
import pytest
from backend.services.file_responses import download_filename
from tests.test_catalog import catalogue, create_book, upload, publish, epub_bytes


@pytest.mark.parametrize('title,expected', [
    ('Лісова пісня', 'Лісова пісня.epub'),
    ('Книга: частина / друга?', 'Книга- частина - друга-.epub'),
    ('  .  ', 'book.epub'),
    ('CON', '_CON.epub'),
    ('aux.txt', '_aux.txt.epub'),
    ('Назва\r\nінша', 'Назва--інша.epub'),
])
def test_safe_download_filename(title, expected):
    assert download_filename(title, 'epub') == expected


def test_filename_stays_within_utf8_filename_limits():
    result = download_filename('Я' * 255, 'epub')
    assert len(result.encode('utf-8')) <= 205
    assert result.endswith('.epub')


@pytest.mark.parametrize('format', ['pdf', 'epub'])
def test_book_title_in_public_admin_head_and_range_headers(catalogue, format):
    client, factory, storage, headers = catalogue
    book = create_book(client, headers, title='Гордість і упередження')
    bid = book['id']
    response = upload(client, headers, bid, data=epub_bytes() if format == 'epub' else None, name='source.' + format)
    assert response.status_code == 200
    publish(client, headers, bid)
    for path, authorization in [(f'/books/{bid}/file', {}), (f'/admin/books/{bid}/file', headers)]:
        for method, extra in [('GET', {}), ('HEAD', {}), ('GET', {'Range': 'bytes=0-4'})]:
            response = client.request(method, path, headers={**authorization, **extra})
            assert response.status_code == (206 if extra else 200)
            disposition = response.headers['content-disposition']
            assert unquote(disposition.split("filename*=UTF-8''")[1]) == book['title'] + '.' + format
