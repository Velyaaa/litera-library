"""Private object storage. Raw object keys never become client-controlled URLs."""
import re
from functools import lru_cache
from minio import Minio
from minio.error import S3Error
from urllib3 import PoolManager, Timeout
from urllib3.exceptions import HTTPError
from backend.core.config import settings

MANAGED_KEY = re.compile(r'^(books|covers)/[a-f0-9]{32}\.(pdf|epub|png|jpg)$')


def managed_key(key):
    return bool(key and MANAGED_KEY.fullmatch(key))


class StorageUnavailable(Exception):
    pass


class StorageMissing(Exception):
    pass


class MinioStorage:
    def __init__(self):
        self.client = Minio(settings.minio_endpoint, access_key=settings.minio_access_key,
                            secret_key=settings.minio_secret_key, secure=settings.minio_secure,
                            http_client=PoolManager(timeout=Timeout(connect=3, read=15), retries=False))
        self.bucket = settings.minio_bucket

    def ensure_bucket(self):
        try:
            if not self.client.bucket_exists(self.bucket):
                try:
                    self.client.make_bucket(self.bucket)
                except S3Error as exc:
                    if exc.code not in ('BucketAlreadyOwnedByYou', 'BucketAlreadyExists'):
                        raise
            # Fail rather than use a bucket with public access granted outside the application.
            try:
                policy = self.client.get_bucket_policy(self.bucket)
            except S3Error as exc:
                if exc.code != 'NoSuchBucketPolicy':
                    raise
            else:
                if policy:
                    raise StorageUnavailable('The library bucket must have no public policy.')
        except (S3Error, HTTPError, OSError) as exc:
            raise StorageUnavailable() from exc

    def put(self, key, stream, size, media_type):
        try:
            self.ensure_bucket()
            self.client.put_object(self.bucket, key, stream, size, content_type=media_type)
        except (S3Error, HTTPError, OSError) as exc:
            raise StorageUnavailable() from exc

    def stat(self, key):
        try:
            return self.client.stat_object(self.bucket, key)
        except S3Error as exc:
            if exc.code in ('NoSuchKey', 'NoSuchObject', 'NoSuchBucket'):
                raise StorageMissing() from exc
            raise StorageUnavailable() from exc
        except (HTTPError, OSError) as exc:
            raise StorageUnavailable() from exc

    def open(self, key, offset=0, length=0):
        try:
            return self.client.get_object(self.bucket, key, offset=offset, length=length)
        except S3Error as exc:
            if exc.code in ('NoSuchKey', 'NoSuchObject', 'NoSuchBucket'):
                raise StorageMissing() from exc
            raise StorageUnavailable() from exc
        except (HTTPError, OSError) as exc:
            raise StorageUnavailable() from exc

    def remove(self, key):
        try:
            self.client.remove_object(self.bucket, key)
        except (S3Error, HTTPError, OSError) as exc:
            raise StorageUnavailable() from exc


@lru_cache
def get_storage():
    return MinioStorage()
