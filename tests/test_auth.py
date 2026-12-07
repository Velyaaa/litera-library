import hashlib
import smtplib
from datetime import datetime, timedelta, timezone
import jwt
import pytest
from sqlalchemy.exc import OperationalError
from backend.core.config import settings
from backend.db.models import AuthSession, PasswordResetToken, User
from backend.core.security import hash_password, now_utc, verify_password


def login(client, data):
    response = client.post('/auth/login', json={'email': data['email'], 'password': data['password']})
    assert response.status_code == 200, response.text
    return {'Authorization': 'Bearer ' + response.json()['access_token']}


def test_register_and_hash(registered):
    (client, factory, _), data, uid = registered
    with factory() as db:
        user = db.get(User, uid)
        assert user.role == 'Reader'
        assert user.hashed_password.startswith('$argon2id$')
        assert verify_password(data['password'], user.hashed_password)
    response = client.get('/users/me', headers=login(client, data))
    assert response.status_code == 200
    assert 'hashed_password' not in response.json()
    assert 'password' not in response.json()


@pytest.mark.parametrize('patch', [
    {'role': 'Admin'}, {'is_blocked': False}, {'password': '12345678'},
    {'password': 'abcdefgh'}, {'password': 'Ab1'}, {'password': 'A1' * 65},
    {'email': 'invalid'}, {'full_name': '   '}, {'full_name': 'Ab'},
])
def test_invalid_registration(context, patch):
    client, _, _ = context
    data = {'full_name': 'Читач', 'email': 'reader@example.com', 'password': 'Password123!'}
    assert client.post('/auth/register', json=data | patch).status_code == 422


def test_case_insensitive_duplicate(registered):
    (client, _, _), data, _ = registered
    assert client.post('/auth/register', json=data | {'email': 'READER@EXAMPLE.COM'}).status_code == 409
    assert client.post('/auth/login', json={'email': 'READER@EXAMPLE.COM', 'password': data['password']}).status_code == 200


@pytest.mark.parametrize('credentials', [
    {'email': 'reader@example.com', 'password': 'wrong'},
    {'email': 'missing@example.com', 'password': 'wrong'},
])
def test_wrong_login(registered, credentials):
    (client, _, _), _, _ = registered
    response = client.post('/auth/login', json=credentials)
    assert response.status_code == 401
    assert response.headers['www-authenticate'] == 'Bearer'


@pytest.mark.parametrize('headers', [{}, {'Authorization': 'Bearer garbage'}, {'Authorization': 'Basic abc'}])
def test_unauthenticated(context, headers):
    client, _, _ = context
    assert client.get('/users/me', headers=headers).status_code == 401
    assert client.get('/admin/users', headers=headers).status_code == 401


def test_role_is_checked_in_database(registered):
    (client, factory, _), data, uid = registered
    headers = login(client, data)
    assert client.get('/admin/users', headers=headers).status_code == 403
    with factory() as db:
        db.get(User, uid).role = 'Admin'
        db.commit()
    assert client.get('/admin/users', headers=headers).status_code == 200
    with factory() as db:
        db.get(User, uid).role = 'Reader'
        db.commit()
    assert client.get('/admin/users', headers=headers).status_code == 403


def test_blocked_user_and_existing_session(registered):
    (client, factory, _), data, uid = registered
    headers = login(client, data)
    with factory() as db:
        db.get(User, uid).is_blocked = True
        db.commit()
    assert client.get('/users/me', headers=headers).status_code == 403
    assert client.post('/auth/login', json={'email': data['email'], 'password': data['password']}).status_code == 403


def test_logout_revokes_only_current_session(registered):
    (client, _, _), data, _ = registered
    first, second = login(client, data), login(client, data)
    assert client.post('/auth/logout', headers=first).status_code == 200
    assert client.get('/users/me', headers=first).status_code == 401
    assert client.get('/users/me', headers=second).status_code == 200


def test_change_password_revokes_all_sessions(registered):
    (client, _, _), data, _ = registered
    first, second = login(client, data), login(client, data)
    assert client.post('/users/me/change-password', headers=first, json={
        'current_password': 'wrong', 'password': 'NewPassword123'}).status_code == 400
    assert client.post('/users/me/change-password', headers=first, json={
        'current_password': data['password'], 'password': 'NewPassword123'}).status_code == 200
    for headers in (first, second):
        assert client.get('/users/me', headers=headers).status_code == 401
    assert client.post('/auth/login', json={'email': data['email'], 'password': data['password']}).status_code == 401
    login(client, data | {'password': 'NewPassword123'})


def test_update_profile_cannot_change_role(registered):
    (client, _, _), data, _ = registered
    headers = login(client, data)
    assert client.patch('/users/me', headers=headers, json={'full_name': 'Новий Читач'}).status_code == 200
    assert client.get('/users/me', headers=headers).json()['full_name'] == 'Новий Читач'
    assert client.patch('/users/me', headers=headers, json={'role': 'Admin', 'full_name': 'Новий Читач'}).status_code == 422


def test_reset_is_hashed_single_use_and_revokes_sessions(registered):
    (client, factory, mail), data, uid = registered
    headers = login(client, data)
    response = client.post('/auth/forgot-password', json={'email': data['email']})
    assert response.status_code == 202 and 'token' not in response.json()
    token = mail[-1][1]
    with factory() as db:
        reset = db.query(PasswordResetToken).filter_by(user_id=uid).one()
        assert reset.token == hashlib.sha256(token.encode()).hexdigest()
    payload = {'token': token, 'password': 'ResetPassword123!'}
    assert client.post('/auth/reset-password', json=payload).status_code == 200
    assert client.post('/auth/reset-password', json=payload).status_code == 400
    assert client.get('/users/me', headers=headers).status_code == 401
    login(client, data | {'password': payload['password']})


def test_unknown_and_blocked_reset_do_not_disclose_account(registered):
    (client, factory, mail), data, uid = registered
    unknown = client.post('/auth/forgot-password', json={'email': 'unknown@example.com'})
    known = client.post('/auth/forgot-password', json={'email': data['email']})
    with factory() as db:
        db.get(User, uid).is_blocked = True
        db.commit()
    blocked = client.post('/auth/forgot-password', json={'email': data['email']})
    assert unknown.json() == known.json() == blocked.json()
    assert len(mail) == 1
    assert client.post('/auth/reset-password', json={'token': mail[0][1], 'password': 'PasswordNew123'}).status_code == 400


def test_new_reset_invalidates_previous_link(registered):
    (client, _, mail), data, _ = registered
    for _ in range(2):
        assert client.post('/auth/forgot-password', json={'email': data['email']}).status_code == 202
    assert client.post('/auth/reset-password', json={'token': mail[0][1], 'password': 'NewPass123'}).status_code == 400
    assert client.post('/auth/reset-password', json={'token': mail[1][1], 'password': 'NewPass123'}).status_code == 200


def test_expired_reset(registered):
    (client, factory, mail), data, uid = registered
    client.post('/auth/forgot-password', json={'email': data['email']})
    with factory() as db:
        db.query(PasswordResetToken).filter_by(user_id=uid).one().expires_at = now_utc() - timedelta(minutes=1)
        db.commit()
    assert client.post('/auth/reset-password', json={'token': mail[0][1], 'password': 'NewPass123'}).status_code == 400


def test_mail_failure_rolls_back_reset(registered, monkeypatch):
    (client, factory, mail), data, uid = registered
    import backend.routers.auth as auth
    def unavailable(*args):
        raise smtplib.SMTPException('offline')
    monkeypatch.setattr(auth, 'send_password_reset', unavailable)
    assert client.post('/auth/forgot-password', json={'email': data['email']}).status_code == 503
    with factory() as db:
        assert db.query(PasswordResetToken).filter_by(user_id=uid).count() == 0


@pytest.mark.parametrize('kind', ['expired', 'wrong-key', 'wrong-audience', 'missing-sid', 'wrong-type'])
def test_invalid_jwt_claims(registered, kind):
    (client, _, _), data, _ = registered
    headers = login(client, data)
    payload = jwt.decode(headers['Authorization'][7:], settings.jwt_secret, algorithms=['HS256'], audience='online-library')
    key = settings.jwt_secret
    if kind == 'expired':
        payload['exp'] = datetime.now(timezone.utc) - timedelta(minutes=1)
    elif kind == 'wrong-key':
        key = 'different-secret-key-with-at-least-32-bytes'
    elif kind == 'wrong-audience':
        payload['aud'] = 'another-app'
    elif kind == 'missing-sid':
        del payload['sid']
    else:
        payload['type'] = 'reset'
    forged = jwt.encode(payload, key, algorithm='HS256')
    assert client.get('/users/me', headers={'Authorization': 'Bearer ' + forged}).status_code == 401


def test_rate_limit(context, monkeypatch):
    client, _, _ = context
    import backend.core.rate_limit as rate_limit
    rate_limit._buckets.clear()
    monkeypatch.setattr(rate_limit, 'settings', type('Settings', (), {'rate_limit': True})())
    for _ in range(5):
        assert client.post('/auth/forgot-password', json={'email': 'unknown@example.com'}).status_code == 202
    response = client.post('/auth/forgot-password', json={'email': 'unknown@example.com'})
    assert response.status_code == 429 and 'retry-after' in response.headers


def test_health_and_account(context):
    client, _, _ = context
    assert client.get('/health').json() == {'status': 'ok'}
    response = client.get('/account')
    assert response.status_code == 200 and 'text/html' in response.headers['content-type']
    assert response.headers['cache-control'] == 'no-store'


def test_database_failure_is_sanitized(context, monkeypatch):
    client, _, _ = context
    import backend.main as main
    def fail():
        raise OperationalError('secret-database-url', {}, Exception('credentials'))
    monkeypatch.setattr(main.engine, 'connect', fail)
    response = client.get('/health')
    assert response.status_code == 503
    assert 'credentials' not in response.text and 'secret-database-url' not in response.text


def test_stale_login_racing_with_password_change_is_invalid(registered):
    (client, factory, _), data, uid = registered
    from backend.core.security import create_session
    with factory() as stale_db:
        stale_user = stale_db.get(User, uid)
        with factory() as new_db:
            new_db.get(User, uid).hashed_password = hash_password('ReplacementPass123')
            new_db.commit()
        token = create_session(stale_db, stale_user)
        stale_db.commit()
    assert client.get('/users/me', headers={'Authorization': 'Bearer ' + token}).status_code == 401


def test_legacy_placeholder_password_requires_reset(registered):
    (client, factory, mail), data, uid = registered
    with factory() as db:
        db.get(User, uid).hashed_password = 'fake_hashed_password_123'
        db.commit()
    assert client.post('/auth/login', json={'email': data['email'], 'password': 'fake_hashed_password_123'}).status_code == 401
    client.post('/auth/forgot-password', json={'email': data['email']})
    assert client.post('/auth/reset-password', json={'token': mail[-1][1], 'password': 'WorkingPassword123'}).status_code == 200
    login(client, data | {'password': 'WorkingPassword123'})


def test_original_registration_url_still_works(context):
    client, _, _ = context
    response = client.post('/users/', json={
        'full_name': 'Сумісний Читач', 'email': 'legacy@example.com', 'password': 'Password123'})
    assert response.status_code == 201
    assert response.json()['role'] == 'Reader'


def test_create_admin_command(context, monkeypatch):
    client, factory, _ = context
    import tools.manage as manage
    monkeypatch.setattr(manage, 'SessionLocal', factory)
    monkeypatch.setattr('sys.argv', ['manage.py', 'create-admin', '--email', 'admin@example.com', '--name', 'Адміністратор'])
    monkeypatch.setattr(manage, 'getpass', lambda _: 'AdminPassword123!')
    manage.main()
    headers = login(client, {'email': 'admin@example.com', 'password': 'AdminPassword123!'})
    assert client.get('/admin/users', headers=headers).status_code == 200


def test_create_admin_does_not_promote_existing_user(registered, monkeypatch):
    (client, factory, _), data, uid = registered
    import tools.manage as manage
    monkeypatch.setattr(manage, 'SessionLocal', factory)
    monkeypatch.setattr('sys.argv', ['manage.py', 'create-admin', '--email', data['email'], '--name', 'Адміністратор'])
    monkeypatch.setattr(manage, 'getpass', lambda _: 'AdminPassword123!')
    with pytest.raises(SystemExit):
        manage.main()
    with factory() as db:
        assert db.get(User, uid).role == 'Reader'
        assert verify_password(data['password'], db.get(User, uid).hashed_password)
