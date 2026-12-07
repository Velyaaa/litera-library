"""Explicit local administrator provisioning, never exposed as a public API."""
import argparse
from getpass import getpass
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.db.database import SessionLocal
from backend.db.models import User
from backend.schemas.users import UserCreate
from backend.core.security import hash_password


def main():
    parser = argparse.ArgumentParser(description='Create the first library administrator')
    parser.add_argument('command', choices=['create-admin', 'cleanup-storage'])
    parser.add_argument('--email')
    parser.add_argument('--name')
    args = parser.parse_args()
    if args.command == 'cleanup-storage':
        from backend.services.catalog import cleanup_storage
        from backend.services.storage import get_storage
        from backend.db.models import StorageCleanup
        with SessionLocal() as db:
            cleanup_storage(db, get_storage(), limit=1000)
            remaining = db.query(StorageCleanup).count()
        print(f'Cleanup finished. Remaining objects: {remaining}')
        return
    if not args.email or not args.name:
        parser.error('create-admin requires --email and --name.')
    password = getpass('Password (at least 8 characters, letters and digits): ')
    if password != getpass('Repeat password: '):
        parser.error('Passwords do not match.')
    data = UserCreate(email=args.email, full_name=args.name, password=password)
    with SessionLocal() as db:
        if db.query(User).filter(User.email == data.email).first():
            parser.error('Email already exists. Existing users are never silently promoted.')
        db.add(User(email=data.email, full_name=data.full_name,
                    hashed_password=hash_password(data.password), role='Admin', is_blocked=False))
        db.commit()
    print('Administrator created.')


if __name__ == '__main__':
    main()
