"""End-to-end HTTP + SQL Server + real SMTP/Mailpit verification on localhost."""
import re
import secrets
import sys
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import httpx
from backend.db.database import SessionLocal
from backend.db.models import AuthSession, PasswordResetToken, User


def main():
    email = f'smoke-{uuid4().hex}@example.com'
    password = 'Smoke1!' + secrets.token_urlsafe(20)
    with httpx.Client(base_url='http://127.0.0.1:8000', trust_env=False, timeout=20) as client:
        try:
            assert client.get('/health').status_code == 200
            assert client.post('/auth/register', json={
                'email': email, 'full_name': 'Перевірка SMTP', 'password': password}).status_code == 201
            response = client.post('/auth/login', json={'email': email, 'password': password})
            assert response.status_code == 200
            headers = {'Authorization': 'Bearer ' + response.json()['access_token']}
            assert client.get('/users/me', headers=headers).status_code == 200
            assert client.get('/admin/users', headers=headers).status_code == 403
            assert client.post('/auth/forgot-password', json={'email': email}).status_code == 202
            messages = client.get('http://127.0.0.1:8025/api/v1/messages').json()['messages']
            message = next(m for m in messages if any(to['Address'] == email for to in m['To']))
            detail = client.get(f'http://127.0.0.1:8025/api/v1/message/{message["ID"]}').json()
            token = re.search(r'#reset=([A-Za-z0-9_-]+)', detail['Text']).group(1)
            new_password = 'Reset2!' + secrets.token_urlsafe(20)
            reset = {'token': token, 'password': new_password}
            assert client.post('/auth/reset-password', json=reset).status_code == 200
            assert client.post('/auth/reset-password', json=reset).status_code == 400
            assert client.get('/users/me', headers=headers).status_code == 401
            assert client.post('/auth/login', json={'email': email, 'password': password}).status_code == 401
            response = client.post('/auth/login', json={'email': email, 'password': new_password})
            assert response.status_code == 200
            headers = {'Authorization': 'Bearer ' + response.json()['access_token']}
            assert client.post('/auth/logout', headers=headers).status_code == 200
            assert client.get('/users/me', headers=headers).status_code == 401
            print('PASS: HTTP registration/login/roles, SMTP email, one-use reset, session revocation and logout.')
        finally:
            # Remove only the uniquely named synthetic user created by this run.
            with SessionLocal() as db:
                user = db.query(User).filter(User.email == email).first()
                if user:
                    db.query(AuthSession).filter_by(user_id=user.id).delete()
                    db.query(PasswordResetToken).filter_by(user_id=user.id).delete()
                    db.delete(user)
                    db.commit()


if __name__ == '__main__':
    main()
