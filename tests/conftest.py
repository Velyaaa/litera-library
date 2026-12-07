import os
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from backend.db.database import Base, get_db
import backend.main as main
import backend.routers.auth as auth
import backend.core.rate_limit as rate_limit
from backend.db.models import User
from backend.core.security import hash_password


@pytest.fixture
def context(monkeypatch):
    url = os.getenv('TEST_DATABASE_URL')
    if url:
        # Never allow this fixture to clear the real library.
        if not (make_url(url).database or '').startswith('OnlineLibraryTest_'):
            raise RuntimeError('TEST_DATABASE_URL must use an isolated OnlineLibraryTest_ database')
        engine = create_engine(url, pool_pre_ping=True)
    else:
        engine = create_engine('sqlite://', connect_args={'check_same_thread': False}, poolclass=StaticPool)
        @event.listens_for(engine, 'connect')
        def sqlite_foreign_keys(connection, _):
            connection.execute('PRAGMA foreign_keys=ON')
            connection.create_function('lower', 1, lambda value: value.casefold() if isinstance(value, str) else value)
    Base.metadata.create_all(engine)
    with engine.begin() as connection:
        for table in reversed(Base.metadata.sorted_tables):
            connection.execute(table.delete())
    factory = sessionmaker(bind=engine)
    def override_db():
        with factory() as db:
            try:
                yield db
            except Exception:
                db.rollback()
                raise
    monkeypatch.setattr(main, 'engine', engine)
    monkeypatch.setattr(rate_limit, 'settings', type('Settings', (), {'rate_limit': False})())
    mail = []
    monkeypatch.setattr(auth, 'send_password_reset', lambda email, token: mail.append((email, token)))
    main.app.dependency_overrides[get_db] = override_db
    with TestClient(main.app) as client:
        yield client, factory, mail
    main.app.dependency_overrides.clear()
    engine.dispose()


@pytest.fixture
def registered(context):
    client, factory, mail = context
    data = {'full_name': 'Тестовий Читач', 'email': 'reader@example.com', 'password': 'ReaderPass123!'}
    response = client.post('/auth/register', json=data)
    assert response.status_code == 201, response.text
    return context, data, response.json()['id']
