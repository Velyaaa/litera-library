import re
import unicodedata
from urllib.parse import quote
from fastapi import HTTPException
from fastapi.responses import StreamingResponse
from backend.services.storage import StorageMissing, managed_key


def download_filename(title, extension):
    name = unicodedata.normalize('NFC', title or 'book')
    name = re.sub(r'[\x00-\x1f\x7f<>:"/\\|?*]', '-', name).strip(' .') or 'book'
    name = name.encode('utf-8')[:200].decode('utf-8', errors='ignore').rstrip(' .')
    if re.fullmatch(r'CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9]', name.split('.')[0], flags=re.I):
        name = '_' + name
    return name + '.' + extension


def serve_file(storage, key, range_header=None, head=False, title=None):
    if not managed_key(key):
        raise HTTPException(404, 'Файл ще не додано.')
    try:
        info = storage.stat(key)
        size = info.size
        start, end, status = 0, size - 1, 200
        if range_header:
            if len(range_header) > 100:
                raise HTTPException(416, 'Діапазон недоступний.', headers={'Content-Range': f'bytes */{size}'})
            match = re.fullmatch(r'bytes=(\d*)-(\d*)', range_header.strip())
            if not match or not any(match.groups()):
                raise HTTPException(416, 'Діапазон недоступний.', headers={'Content-Range': f'bytes */{size}'})
            left, right = match.groups()
            if left:
                start = int(left)
                end = min(int(right), size - 1) if right else size - 1
            else:
                start = max(0, size - int(right))
            if start > end or start >= size:
                raise HTTPException(416, 'Діапазон недоступний.', headers={'Content-Range': f'bytes */{size}'})
            status = 206
        extension = key.rsplit('.', 1)[-1]
        media_type = {'pdf': 'application/pdf', 'epub': 'application/epub+zip',
                      'png': 'image/png', 'jpg': 'image/jpeg'}[extension]
        headers = {'Accept-Ranges': 'bytes', 'Content-Length': str(end - start + 1),
                   'ETag': '"' + info.etag + '"', 'Content-Security-Policy': 'sandbox'}
        if extension in ('pdf', 'epub'):
            filename = download_filename(title, extension)
            headers['Content-Disposition'] = f'attachment; filename="book.{extension}"; filename*=UTF-8\'\'{quote(filename, safe="")}'
        if status == 206:
            headers['Content-Range'] = f'bytes {start}-{end}/{size}'
        if head:
            from fastapi.responses import Response
            return Response(status_code=status, media_type=media_type, headers=headers)
        response = storage.open(key, start, end - start + 1)
    except StorageMissing:
        raise HTTPException(404, 'Файл не знайдено у сховищі.') from None

    def chunks():
        try:
            yield from response.stream(64 * 1024)
        finally:
            response.close()
            response.release_conn()
    return StreamingResponse(chunks(), status_code=status, media_type=media_type, headers=headers)
