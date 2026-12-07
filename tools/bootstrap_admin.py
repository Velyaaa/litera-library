"""Provision the first local administrator only; never overwrite an existing account."""
import json
from pathlib import Path
import secrets
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.core.paths import PROJECT_ROOT
from backend.db.database import SessionLocal
from backend.db.models import User
from backend.core.security import hash_password


def bootstrap():
    with SessionLocal() as db:
        if db.query(User).filter_by(role='Admin').first():
            print('An administrator already exists; no accounts or passwords changed.')
            return
        email = 'admin@example.com'
        if db.query(User).filter_by(email=email).first():
            raise RuntimeError('The bootstrap email is occupied. Use manage.py create-admin with another email.')
        password = 'Library9!' + secrets.token_urlsafe(24)
        destination = PROJECT_ROOT / '.local-admin.txt'
        # Exclusive creation prevents replacing credentials saved by a previous run.
        with destination.open('x', encoding='utf-8') as output:
            json.dump({'url': 'http://127.0.0.1:8000/admin', 'email': email, 'password': password},
                      output, ensure_ascii=False, indent=2)
        try:
            db.add(User(full_name='Адміністратор бібліотеки', email=email, role='Admin',
                        hashed_password=hash_password(password), is_blocked=False))
            db.commit()
        except Exception:
            destination.unlink(missing_ok=True)
            raise
    print('First administrator created. Credentials saved in .local-admin.txt (excluded from Git).')


if __name__ == '__main__':
    bootstrap()
