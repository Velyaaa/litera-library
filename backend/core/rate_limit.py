"""Bounded limiter for this single-process deployment; no forwarded-header trust."""
from collections import OrderedDict, deque
from threading import Lock
from time import monotonic
from fastapi import HTTPException, Request
from backend.core.config import settings

_buckets = OrderedDict()
_lock = Lock()

def check_limit(request: Request, action: str, maximum: int, window: int = 900):
    if not settings.rate_limit:
        return
    key = (action, request.client.host if request.client else 'unknown')
    now = monotonic()
    with _lock:
        bucket = _buckets.setdefault(key, deque())
        _buckets.move_to_end(key)
        while bucket and bucket[0] <= now - window:
            bucket.popleft()
        if len(bucket) >= maximum:
            raise HTTPException(429, 'Забагато спроб. Спробуйте пізніше.', headers={'Retry-After': str(window)})
        bucket.append(now)
        while len(_buckets) > 10000:
            _buckets.popitem(last=False)
