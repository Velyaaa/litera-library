"""Check the deployed local service; optionally run a small read-only load test."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
from pathlib import Path
import statistics
from time import perf_counter
import httpx


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base-url', default='http://127.0.0.1:8000')
    parser.add_argument('--load', action='store_true')
    args = parser.parse_args()
    credentials = json.loads(Path('.local-admin.txt').read_text(encoding='utf-8'))
    headers = {'X-Library-Client': 'web', 'Origin': args.base_url.rstrip('/')}
    report = {'checked_at': datetime.now(timezone.utc).isoformat()}
    with httpx.Client(base_url=args.base_url, timeout=30, trust_env=False) as client:
        assert client.get('/health').json()['status'] == 'ok'
        for path in ['/', '/account', '/favorites', '/my-reading', '/my-reviews', '/admin']:
            response = client.get(path)
            assert response.status_code == 200 and '<div id="root"></div>' in response.text, path
        books = client.get('/books').json()
        report['public_books'] = books['total']
        for book in books['items']:
            if book['file_format'] == 'PDF':
                response = client.get(book['file_url'], headers={'Range': 'bytes=0-4'})
                assert response.status_code == 206 and response.content == b'%PDF-'
            elif book['file_format'] == 'EPUB':
                response = client.get(f'/books/{book["id"]}/reader-file')
                assert response.status_code == 200 and response.content.startswith(b'PK')
        response = client.post('/auth/browser-login', headers=headers, json={
            'email': credentials['email'], 'password': credentials['password']})
        assert response.status_code == 200, response.status_code
        try:
            uid = response.json()['id']
            with httpx.Client(base_url=args.base_url, cookies=client.cookies, trust_env=False) as reloaded:
                assert reloaded.get('/auth/session').json()['user']['id'] == uid
            for path in ['/users/me', '/users/me/favorites', '/users/me/reviews',
                         '/users/me/reading', '/admin/overview', '/admin/accounts', '/admin/activity']:
                assert client.get(path).status_code == 200, path
            if args.load:
                paths = ['/books', '/books/categories', '/books?sort=rating', '/health']
                def read(index):
                    start = perf_counter()
                    result = client.get(paths[index % len(paths)])
                    assert result.status_code == 200, result.status_code
                    return (perf_counter() - start) * 1000
                with ThreadPoolExecutor(max_workers=6) as pool:
                    times = sorted(pool.map(read, range(120)))
                report['load'] = {'requests': 120, 'concurrent_clients': 6,
                    'errors': 0, 'median_ms': round(statistics.median(times), 1),
                    'p95_ms': round(times[113], 1), 'max_ms': round(max(times), 1)}
        finally:
            assert client.post('/auth/browser-logout', headers=headers).status_code == 204
        assert client.get('/auth/session').json()['user'] is None
    destination = Path('tmp/service-check.json')
    destination.parent.mkdir(exist_ok=True)
    destination.write_text(json.dumps(report, indent=2), encoding='utf-8')
    print('PASS: deployed catalogue, pages, PDF/EPUB, browser login/restore/logout and private workspace.')
    if 'load' in report: print(json.dumps(report['load']))


if __name__ == '__main__':
    main()
