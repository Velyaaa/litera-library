import hashlib
from datetime import timedelta
import pytest
from backend.db.models import BrowserSession, User
from backend.core.security import SESSION_COOKIE, now_utc
from tests.test_auth import login

WEB = {'X-Library-Client': 'web', 'Origin': 'http://testserver'}


def test_registration_signs_in_and_restores_session(context):
    client, factory, _ = context
    data = {'full_name': 'Новий читач', 'email': 'new@example.com', 'password': 'ReaderPass123!'}
    response = client.post('/auth/browser-register', headers=WEB, json=data)
    assert response.status_code == 201, response.text
    uid = response.json()['id']
    assert response.json()['role'] == 'Reader'
    assert 'hashed_password' not in response.text
    assert 'HttpOnly' in response.headers['set-cookie']
    assert 'SameSite=lax' in response.headers['set-cookie']
    assert client.get('/auth/session').json()['user']['id'] == uid
    assert client.get('/users/me').json()['id'] == uid
    with factory() as db:
        session = db.query(BrowserSession).one()
        assert session.user_id == uid
        assert session.token_hash == hashlib.sha256(client.cookies.get(SESSION_COOKIE).encode()).hexdigest()
    assert client.post('/auth/browser-logout', headers=WEB).status_code == 204
    assert client.get('/auth/session').json()['user'] is None
    browser_login(client, data)
    assert client.get('/users/me').json()['id'] == uid


def test_duplicate_registration_keeps_current_session(registered):
    (client, factory, _), data, uid = registered
    browser_login(client, data)
    token = client.cookies.get(SESSION_COOKIE)
    assert client.post('/auth/browser-register', headers=WEB, json=data).status_code == 409
    assert client.cookies.get(SESSION_COOKIE) == token
    assert client.get('/auth/session').json()['user']['id'] == uid
    with factory() as db:
        assert db.query(User).count() == 1
        assert db.query(BrowserSession).count() == 1


def test_registration_rolls_back_account_when_session_cannot_be_saved(context):
    from sqlalchemy import event
    from sqlalchemy.exc import OperationalError
    client, factory, _ = context

    def fail_session_save(db, *_):
        if any(isinstance(row, BrowserSession) for row in db.new):
            raise OperationalError('session insert', {}, Exception('unavailable'))

    event.listen(factory, 'before_flush', fail_session_save)
    try:
        response = client.post('/auth/browser-register', headers=WEB, json={
            'full_name': 'Новий читач', 'email': 'new@example.com', 'password': 'ReaderPass123!'})
    finally:
        event.remove(factory, 'before_flush', fail_session_save)
    assert response.status_code == 503
    assert 'set-cookie' not in response.headers
    with factory() as db:
        assert db.query(User).count() == 0
        assert db.query(BrowserSession).count() == 0


@pytest.mark.parametrize('headers', [{}, {'X-Library-Client': 'web', 'Origin': 'https://evil.example'}])
def test_registration_rejects_cross_site_requests(context, headers):
    client, factory, _ = context
    response = client.post('/auth/browser-register', headers=headers, json={
        'full_name': 'Новий читач', 'email': 'new@example.com', 'password': 'ReaderPass123!'})
    assert response.status_code == 403
    with factory() as db:
        assert db.query(User).count() == 0
        assert db.query(BrowserSession).count() == 0


def browser_login(client, data, remember=False):
    response = client.post('/auth/browser-login', headers=WEB, json={
        'email': data['email'], 'password': data['password'], 'remember': remember})
    assert response.status_code == 200, response.text
    return response


def test_cookie_login_restore_and_hash(registered):
    (client, factory, _), data, uid = registered
    assert client.get('/auth/session').json() == {'user': None}
    response = browser_login(client, data)
    assert response.json()['id'] == uid
    assert 'password' not in response.text and 'access_token' not in response.text
    cookie = response.headers['set-cookie'].lower()
    assert 'httponly' in cookie and 'samesite=lax' in cookie and 'path=/' in cookie
    assert 'max-age=' not in cookie
    token = client.cookies.get(SESSION_COOKIE)
    with factory() as db:
        session = db.query(BrowserSession).one()
        assert session.token_hash == hashlib.sha256(token.encode()).hexdigest()
        assert session.token_hash != token and session.user_id == uid
        assert now_utc() + timedelta(hours=11) < session.expires_at < now_utc() + timedelta(hours=13)
    assert client.get('/auth/session').json()['user']['id'] == uid
    assert client.get('/users/me').json()['id'] == uid
    assert client.patch('/users/me', headers=WEB, json={'full_name': 'Оновлений читач'}).status_code == 200
    assert client.get('/auth/session').json()['user']['full_name'] == 'Оновлений читач'


def test_remembered_cookie_and_logout(registered):
    (client, factory, _), data, uid = registered
    response = browser_login(client, data, remember=True)
    assert 'Max-Age=1209600' in response.headers['set-cookie']
    token = client.cookies.get(SESSION_COOKIE)
    assert client.post('/auth/browser-logout', headers=WEB).status_code == 204
    assert client.get('/auth/session').json()['user'] is None
    assert client.get('/users/me', headers={'Cookie': f'{SESSION_COOKIE}={token}'}).status_code == 401
    assert client.post('/auth/browser-logout', headers=WEB).status_code == 204
    with factory() as db:
        assert db.query(BrowserSession).count() == 0


def test_new_login_replaces_only_this_browser_session(registered):
    (client, factory, _), data, uid = registered
    browser_login(client, data)
    first = client.cookies.get(SESSION_COOKIE)
    # Simulate a second browser without the first browser's cookie.
    client.cookies.clear()
    browser_login(client, data)
    second = client.cookies.get(SESSION_COOKIE)
    browser_login(client, data)
    third = client.cookies.get(SESSION_COOKIE)
    assert first != second != third
    assert client.get('/users/me', headers={'Cookie': f'{SESSION_COOKIE}={first}'}).status_code == 200
    assert client.get('/users/me', headers={'Cookie': f'{SESSION_COOKIE}={second}'}).status_code == 401
    assert client.post('/auth/browser-logout', headers=WEB).status_code == 204
    assert client.get('/users/me', headers={'Cookie': f'{SESSION_COOKIE}={first}'}).status_code == 200


@pytest.mark.parametrize('headers', [
    {}, {'Origin': 'http://testserver'},
    {'X-Library-Client': 'web', 'Origin': 'https://evil.example'},
    {'X-Library-Client': 'web', 'Origin': 'null'},
    {'X-Library-Client': 'web', 'Sec-Fetch-Site': 'cross-site'},
])
def test_csrf_protection(registered, headers):
    (client, factory, _), data, uid = registered
    assert client.post('/auth/browser-login', headers=headers, json={
        'email': data['email'], 'password': data['password']}).status_code == 403
    browser_login(client, data)
    assert client.patch('/users/me', headers=headers, json={'full_name': 'Чужа зміна'}).status_code == 403
    assert client.post('/auth/browser-logout', headers=headers).status_code == 403
    assert client.get('/users/me').json()['full_name'] == data['full_name']
    assert client.get('/auth/session').json()['user']['id'] == uid


def test_bad_login_does_not_destroy_active_session(registered):
    (client, factory, _), data, uid = registered
    browser_login(client, data)
    assert client.post('/auth/browser-login', headers=WEB, json={
        'email': data['email'], 'password': 'wrong'}).status_code == 401
    assert client.get('/auth/session').json()['user']['id'] == uid


@pytest.mark.parametrize('reason', ['expired', 'blocked', 'password-changed', 'deleted'])
def test_invalid_browser_session_cannot_be_restored(registered, reason):
    (client, factory, _), data, uid = registered
    browser_login(client, data)
    with factory() as db:
        if reason == 'expired':
            db.query(BrowserSession).one().expires_at = now_utc() - timedelta(seconds=1)
        elif reason == 'blocked': db.get(User, uid).is_blocked = True
        elif reason == 'password-changed': db.get(User, uid).hashed_password = 'replacement-hash'
        else: db.delete(db.get(User, uid))
        db.commit()
    assert client.get('/auth/session').json()['user'] is None
    assert client.get('/users/me').status_code == 401


def test_password_change_revokes_cookie_and_jwt_sessions(registered):
    (client, factory, _), data, uid = registered
    jwt = login(client, data)
    browser_login(client, data)
    assert client.post('/users/me/change-password', headers=WEB, json={
        'current_password': data['password'], 'password': 'ReplacementPass123'}).status_code == 200
    assert client.get('/auth/session').json()['user'] is None
    assert client.get('/users/me', headers=jwt).status_code == 401


def test_original_logout_url_supports_cookie_session(registered):
    (client, _, _), data, _ = registered
    browser_login(client, data)
    assert client.post('/auth/logout', headers=WEB).status_code == 200
    assert client.get('/auth/session').json()['user'] is None


def test_logout_all_revokes_all_kinds_of_sessions(registered):
    (client, factory, _), data, uid = registered
    jwt = login(client, data)
    browser_login(client, data)
    assert client.post('/auth/logout-all', headers=WEB).status_code == 204
    assert client.get('/auth/session').json()['user'] is None
    assert client.get('/users/me', headers=jwt).status_code == 401


def test_https_cookie_is_secure(registered, monkeypatch):
    (client, factory, _), data, uid = registered
    import backend.routers.browser_auth as browser_auth
    from types import SimpleNamespace
    monkeypatch.setattr(browser_auth, 'settings', SimpleNamespace(public_url='https://library.example'))
    response = browser_login(client, data)
    assert 'Secure' in response.headers['set-cookie']


def test_html_not_found_and_api_not_found(context):
    client, _, _ = context
    response = client.get('/unknown-page', headers={'Accept': 'text/html'})
    assert response.status_code == 404 and '<div id="root"></div>' in response.text
    response = client.get('/unknown-api')
    assert response.status_code == 404 and response.json()['detail'] == 'Сторінку не знайдено.'
