"""Import public-domain EPUBs and covers; optionally add synthetic coursework reviews."""
import argparse
from datetime import timedelta
import hashlib
import json
from pathlib import Path
import posixpath
import re
import secrets
import sys
import time
from urllib.parse import urljoin, urlsplit
import zipfile

import httpx
from defusedxml import ElementTree as XML

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.services.catalog import recompute_rating
from backend.db.database import SessionLocal
from backend.db.models import Book, Review, User
from backend.core.security import hash_password, now_utc

CACHE = ROOT / 'tmp' / 'catalog-import'
INVENTORY = ROOT / 'tools' / 'public_books.json'
HTML = '{http://www.w3.org/1999/xhtml}'
OPF = '{http://www.idpf.org/2007/opf}'
DC = '{http://purl.org/dc/elements/1.1/}'


def save_report(items):
    CACHE.mkdir(parents=True, exist_ok=True)
    (CACHE / 'import-report.json').write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding='utf-8')


def download(client, url):
    response = client.get(url)
    response.raise_for_status()
    if response.content.startswith(b'PK'):
        return response.content
    # Standard Ebooks uses an ordinary HTML meta-refresh download page.
    root = XML.fromstring(response.content)
    meta = root.find(f'.//{HTML}meta[@http-equiv="refresh"]')
    if meta is None or 'url=' not in meta.get('content', ''):
        raise ValueError('The download page does not contain an EPUB link.')
    target = urljoin(url, meta.get('content').split('url=', 1)[1])
    if urlsplit(target).netloc != 'standardebooks.org':
        raise ValueError('Unexpected download host.')
    response = client.get(target)
    response.raise_for_status()
    if not response.content.startswith(b'PK'):
        raise ValueError('Downloaded file is not an EPUB archive.')
    return response.content


def acquire(client, item):
    folder = CACHE / item['slug'].replace('/', '__')
    folder.mkdir(parents=True, exist_ok=True)
    source = 'https://standardebooks.org/ebooks/' + item['slug']
    epub = folder / 'book.epub'
    download_url = source + '/downloads/' + item['slug'].replace('/', '_') + '.epub'
    if not epub.exists():
        page = client.get(source)
        page.raise_for_status()
        root = XML.fromstring(page.content)
        links = [a.get('href', '') for a in root.findall(f'.//{HTML}a')]
        candidates = [link for link in links if link.endswith('.epub') and '_advanced.' not in link and '.kepub.' not in link]
        if not candidates: raise ValueError('No ordinary EPUB download was found.')
        download_url = urljoin(source, candidates[0])
        content = download(client, download_url)
        temporary = folder / 'book.download'
        temporary.write_bytes(content)
        with zipfile.ZipFile(temporary) as archive:
            if archive.read('mimetype') != b'application/epub+zip':
                raise ValueError('Invalid EPUB mimetype.')
        temporary.replace(epub)
    with zipfile.ZipFile(epub) as archive:
        container = XML.fromstring(archive.read('META-INF/container.xml'))
        package_path = container.find('.//{urn:oasis:names:tc:opendocument:xmlns:container}rootfile').get('full-path')
        package = XML.fromstring(archive.read(package_path))
        metadata = package.find(OPF + 'metadata')
        original_title = metadata.findtext(DC + 'title')
        language = metadata.findtext(DC + 'language')
        if not language.startswith('en'): raise ValueError('Unexpected text language.')
        cover_item = next(i for i in package.findall(f'{OPF}manifest/{OPF}item')
                          if 'cover-image' in i.get('properties', '').split())
        if cover_item.get('media-type') != 'image/jpeg':
            raise ValueError('This edition does not contain a JPEG cover.')
        cover_path = posixpath.normpath(posixpath.join(posixpath.dirname(package_path), cover_item.get('href')))
        cover = folder / 'cover.jpg'
        cover.write_bytes(archive.read(cover_path))
        rights = metadata.findtext(DC + 'rights') or 'Public domain / CC0 — see the unchanged EPUB colophon.'
    return {**item, 'source': source, 'download_url': download_url,
            'original_title': original_title, 'language': language, 'rights': rights,
            'epub_sha256': hashlib.sha256(epub.read_bytes()).hexdigest(),
            'epub_path': str(epub), 'cover_path': str(cover), 'status': 'downloaded'}


def import_book(client, headers, item):
    description = (item['description'] + '\n\nМова тексту: англійська. '
        f'Оригінальна назва: {item["original_title"]}.\n'
        f'Джерело EPUB та обкладинки: Standard Ebooks — {item["source"]}')
    with SessionLocal() as db:
        existing = db.query(Book).filter_by(title=item['title'], author=item['author']).filter(
            Book.description.contains(item['source'], autoescape=True)).first()
        bid = existing.id if existing else None
    if bid is None:
        response = client.post('/admin/books', headers=headers, json={'title': item['title'],
            'author': item['author'], 'category': item['genre'], 'description': description,
            'publication_year': item['year']})
        response.raise_for_status()
        bid = response.json()['id']
    response = client.get(f'/admin/books/{bid}', headers=headers)
    response.raise_for_status()
    current = response.json()
    if not current['file_url']:
        with Path(item['epub_path']).open('rb') as source:
            response = client.post(f'/admin/books/{bid}/file', headers=headers,
                                   files={'file': ('book.epub', source, 'application/epub+zip')})
        response.raise_for_status()
    if not current['cover_url']:
        with Path(item['cover_path']).open('rb') as source:
            response = client.post(f'/admin/books/{bid}/cover', headers=headers,
                                   files={'file': ('cover.jpg', source, 'image/jpeg')})
        response.raise_for_status()
    response = client.patch(f'/admin/books/{bid}', headers=headers, json={'is_public': True})
    response.raise_for_status()
    return bid


def reader_index(book_index, offset, comment, used):
    # Keep first-person wording consistent with the fictional profile's name.
    if re.search(r'\b(губилася|читала|очікувала|зрозуміла|дочитала|пам’ятала)\b', comment, re.I):
        candidates = list(range(0, 24, 2))
    elif re.search(r'\b(читав|перечитав|очікував|пам’ятав|знав|отримав|прийняв)\b', comment, re.I):
        candidates = list(range(1, 24, 2))
    else:
        candidates = list(range(24))
    start = (book_index * 5 + offset * 7) % len(candidates)
    chosen = next(candidates[(start + n) % len(candidates)] for n in range(len(candidates))
                  if candidates[(start + n) % len(candidates)] not in used)
    used.add(chosen)
    return chosen


def seed_reviews(items):
    names = ['Олена Коваль', 'Андрій Бондар', 'Марія Ткаченко', 'Назар Шевчук',
        'Софія Мельник', 'Дмитро Савчук', 'Ірина Левченко', 'Максим Романюк',
        'Катерина Кравчук', 'Олексій Гончар', 'Юлія Мороз', 'Богдан Литвин',
        'Анастасія Поліщук', 'Тарас Ковальчук', 'Вікторія Шевченко', 'Роман Олійник',
        'Дарина Петренко', 'Михайло Сидоренко', 'Христина Павлюк', 'Олег Дорошенко',
        'Вероніка Бойко', 'Денис Черненко', 'Соломія Іванюк', 'Владислав Климчук']
    generic = [
        'Читав невеликими частинами. До деяких епізодів хочеться повернутися вже після фіналу.',
        'Добра нагода спробувати класику англійською. Часом зверталася до словника, але поступово звикла до стилю.',
        'Не все однаково захопило, та після завершення залишилося чимало думок. Мені подобаються такі книги.',
        'Початок дався повільно, зате далі читання пішло легше. Раджу дати історії трохи часу.',
        'Знав сюжет із переказів, але повний текст дав зовсім інше враження. Варто читати самостійно.',
        'Цікаве читання, хоча стиль минулого століття вимагає уваги. Не книга для поспіху.'
    ]
    added = 0
    with SessionLocal() as db:
        users = []
        for index, name in enumerate(names):
            email = f'coursework.reader{index + 1:02}@demo.example.com'
            user = db.query(User).filter_by(email=email).first()
            if user is None:
                user = User(full_name=name, email=email, role='Reader', is_blocked=False,
                            hashed_password=hash_password('Demo9!' + secrets.token_urlsafe(32)))
                db.add(user); db.flush()
            users.append(user)
        for index, item in enumerate(items):
            if item.get('book_id') is None: continue
            comments = item['reviews'] + [generic[index % len(generic)]]
            if index % 3 == 0: comments.append(generic[(index + 3) % len(generic)])
            used = set()
            for offset, comment in enumerate(comments):
                user = users[reader_index(index, offset, comment, used)]
                if db.query(Review).filter_by(book_id=item['book_id'], user_id=user.id).first(): continue
                rating = ([5, 4, 5, 4][index % 4] if offset == 0 else
                          [3, 4, 4, 5, 3, 4][(index + offset) % 6])
                if item['slug'] == 'herman-melville/moby-dick' and offset == 1: rating = 2
                db.add(Review(book_id=item['book_id'], user_id=user.id, rating_value=rating,
                    comment_text=comment, is_approved=True,
                    created_at=now_utc() - timedelta(days=5 + (index * 11 + offset * 19) % 180,
                                                   hours=(index + offset) % 24)))
                added += 1
            recompute_rating(db, item['book_id'])
        db.commit()
    return added


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--download-only', action='store_true')
    parser.add_argument('--with-demo-reviews', action='store_true')
    args = parser.parse_args()
    inventory = json.loads(INVENTORY.read_text(encoding='utf-8'))
    results = []
    with httpx.Client(follow_redirects=True, timeout=90, headers={'User-Agent': 'CourseworkLibrary/1.0 (local educational catalogue)'}) as source:
        for item in inventory:
            try:
                result = acquire(source, item)
                results.append(result)
                print('Downloaded:', item['title'], flush=True)
            except (httpx.HTTPError, ValueError, zipfile.BadZipFile, StopIteration) as error:
                results.append({**item, 'status': 'failed', 'error': str(error)})
                print('Unavailable:', item['title'], type(error).__name__, flush=True)
            save_report(results)
            time.sleep(0.2)
    successful = [item for item in results if item['status'] == 'downloaded']
    if args.download_only:
        print(f'Ready: {len(successful)} / {len(inventory)} complete EPUBs and covers.')
        return
    credentials = json.loads((ROOT / '.local-admin.txt').read_text(encoding='utf-8'))
    with httpx.Client(base_url='http://127.0.0.1:8000', trust_env=False, timeout=90) as client:
        response = client.post('/auth/login', json={'email': credentials['email'], 'password': credentials['password']})
        response.raise_for_status()
        headers = {'Authorization': 'Bearer ' + response.json()['access_token']}
        try:
            for item in successful:
                item['book_id'] = import_book(client, headers, item)
                item['status'] = 'published'
                save_report(results)
                print('Published:', item['title'], item['book_id'], flush=True)
        finally:
            client.post('/auth/logout', headers=headers)
    if args.with_demo_reviews:
        print('Synthetic reviews added:', seed_reviews(successful))
    print('Published books:', len(successful))


if __name__ == '__main__':
    main()
