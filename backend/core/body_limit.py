from fastapi import HTTPException
from fastapi.responses import JSONResponse


class UploadBodyLimit:
    """Bound multipart requests before the framework spools untrusted files to disk."""
    limit = 50 * 1024 * 1024 + 64 * 1024

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http' or scope.get('method') != 'POST' or not scope.get('path', '').startswith('/admin/books/'):
            return await self.app(scope, receive, send)
        headers = dict(scope['headers'])
        try:
            size = int(headers.get(b'content-length', b'0'))
        except ValueError:
            return await JSONResponse({'detail': 'Некоректний розмір запиту.'}, status_code=400)(scope, receive, send)
        if size > self.limit:
            return await JSONResponse({'detail': 'Файл перевищує обмеження 50 МБ.'}, status_code=413)(scope, receive, send)
        consumed = 0

        async def bounded_receive():
            nonlocal consumed
            message = await receive()
            consumed += len(message.get('body', b''))
            if consumed > self.limit:
                raise HTTPException(413, 'Файл перевищує обмеження 50 МБ.')
            return message

        await self.app(scope, bounded_receive, send)
