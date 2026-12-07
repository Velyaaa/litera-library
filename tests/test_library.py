import pytest
from backend.db.models import User
from tests.test_auth import login
from tests.test_catalog import catalogue, create_book, publish, upload


@pytest.fixture
def library(catalogue):
    client, factory, storage, admin = catalogue
    book = create_book(client, admin)
    upload(client, admin, book['id'])
    publish(client, admin, book['id'])
    readers = []
    for email in ['first@example.com', 'second@example.com']:
        data = {'full_name': 'Читач бібліотеки', 'email': email, 'password': 'ReaderPass123'}
        assert client.post('/auth/register', json=data).status_code == 201
        readers.append(login(client, data))
    return client, factory, admin, readers, book['id']


def test_favorites_are_personal_and_idempotent(library):
    client, factory, admin, (first, second), bid = library
    path = f'/users/me/favorites/{bid}'
    assert client.put(path).status_code == 401
    for _ in range(2):
        assert client.put(path, headers=first).status_code == 204
    assert client.get(path, headers=first).json() == {'is_favorite': True}
    assert client.get(path, headers=second).json() == {'is_favorite': False}
    assert client.get('/users/me/favorites', headers=first).json()['total'] == 1
    assert client.get('/users/me/favorites', headers=second).json()['total'] == 0
    assert client.delete(path, headers=second).status_code == 204
    assert client.get(path, headers=first).json()['is_favorite']
    for _ in range(2):
        assert client.delete(path, headers=first).status_code == 204
    assert client.get('/users/me/favorites', headers=first).json()['total'] == 0


def test_review_moderation_edit_delete_rating(library):
    client, factory, admin, (first, second), bid = library
    path = f'/books/{bid}/my-review'
    assert client.put(path, json={'rating_value': 5}).status_code == 401
    response = client.put(path, headers=first, json={'rating_value': 5, 'comment_text': '  Чудова книга!  '})
    assert response.status_code == 200, response.text
    rid = response.json()['id']
    assert response.json()['comment_text'] == 'Чудова книга!'
    assert not response.json()['is_approved']
    assert client.get(path, headers=second).json() is None
    assert client.get(f'/books/{bid}/reviews').json()['total'] == 0
    assert client.get(f'/books/{bid}').json()['average_rating'] is None
    assert client.patch(f'/admin/reviews/{rid}', headers=admin, json={'is_approved': True}).status_code == 200
    assert client.get(f'/books/{bid}').json()['average_rating'] == 5
    # Another reader cannot remove the first reader's review.
    assert client.delete(path, headers=second).status_code == 204
    assert client.get(f'/books/{bid}/reviews').json()['total'] == 1
    response = client.put(path, headers=first, json={'rating_value': 2, 'comment_text': '<script>alert(1)</script>'})
    assert response.json()['id'] == rid
    assert not response.json()['is_approved']
    assert client.get(f'/books/{bid}/reviews').json()['total'] == 0
    assert client.get(f'/books/{bid}').json()['average_rating'] is None
    own = client.get('/users/me/reviews', headers=first).json()
    assert own['total'] == 1 and own['items'][0]['book']['id'] == bid
    assert client.patch(f'/admin/reviews/{rid}', headers=admin, json={'is_approved': True}).status_code == 200
    assert client.get(f'/books/{bid}').json()['average_rating'] == 2
    assert client.delete(path, headers=first).status_code == 204
    assert client.get('/users/me/reviews', headers=first).json()['total'] == 0
    assert client.get(f'/books/{bid}').json()['average_rating'] is None


def test_multiple_ratings_use_only_approved_reviews(library):
    client, factory, admin, readers, bid = library
    path = f'/books/{bid}/my-review'
    for reader, rating in zip(readers, [5, 2]):
        rid = client.put(path, headers=reader, json={'rating_value': rating}).json()['id']
        client.patch(f'/admin/reviews/{rid}', headers=admin, json={'is_approved': True})
    assert client.get(f'/books/{bid}').json()['average_rating'] == 3.5
    client.delete(path, headers=readers[0])
    assert client.get(f'/books/{bid}').json()['average_rating'] == 2


def test_hidden_books_and_blocked_reader(library):
    client, factory, admin, (first, second), bid = library
    favorite = f'/users/me/favorites/{bid}'
    review = f'/books/{bid}/my-review'
    client.put(favorite, headers=first)
    client.put(review, headers=first, json={'rating_value': 4})
    client.patch(f'/admin/books/{bid}', headers=admin, json={'is_public': False})
    for path in [favorite, review]:
        assert client.get(path, headers=first).status_code == 404
        assert client.put(path, headers=first, json={'rating_value': 3} if path == review else None).status_code == 404
    for path in ['/users/me/reviews', '/users/me/favorites']:
        assert client.get(path, headers=first).json()['total'] == 0
    # Own records can still be removed while the book is hidden.
    assert client.delete(favorite, headers=first).status_code == 204
    assert client.delete(review, headers=first).status_code == 204
    with factory() as db:
        uid = db.query(User).filter_by(email='first@example.com').one().id
    client.patch(f'/admin/users/{uid}/block', headers=admin, json={'is_blocked': True})
    assert client.get('/users/me/favorites', headers=first).status_code == 401


@pytest.mark.parametrize('data', [
    {'rating_value': 0}, {'rating_value': 6}, {'rating_value': True},
    {'rating_value': '5'}, {'rating_value': 3.2}, {'rating_value': 0.5},
    {'rating_value': 5, 'comment_text': 'a' * 1001},
    {'rating_value': 5, 'user_id': 999}, {'rating_value': 5, 'is_approved': True},
])
def test_review_validation(library, data):
    client, factory, admin, readers, bid = library
    assert client.put(f'/books/{bid}/my-review', headers=readers[0], json=data).status_code == 422
    assert client.get('/users/me/reviews', headers=readers[0]).json()['total'] == 0


def test_favorites_pagination_and_book_deletion(library):
    client, factory, admin, readers, bid = library
    first = readers[0]
    client.put(f'/users/me/favorites/{bid}', headers=first)
    assert client.get('/users/me/favorites?page=0', headers=first).status_code == 422
    assert client.get('/users/me/favorites?page_size=51', headers=first).status_code == 422
    assert client.get('/users/me/favorites?page=2&page_size=1', headers=first).json()['items'] == []
    client.put(f'/books/{bid}/my-review', headers=first, json={'rating_value': 3})
    assert client.delete(f'/admin/books/{bid}', headers=admin).status_code == 204
    assert client.get('/users/me/favorites', headers=first).json()['total'] == 0
    assert client.get('/users/me/reviews', headers=first).json()['total'] == 0


def test_account_and_personal_routes_serve_react(context):
    client, _, _ = context
    for path in ['/account', '/favorites', '/my-reviews']:
        response = client.get(path)
        assert response.status_code == 200
        assert '<div id="root"></div>' in response.text


def test_half_star_rating_survives_moderation_and_edit(library):
    client, factory, admin, (first, second), bid = library
    path = f'/books/{bid}/my-review'
    result = client.put(path, headers=first, json={'rating_value': 3.5})
    assert result.status_code == 200
    assert result.json()['rating_value'] == 3.5
    rid = result.json()['id']
    assert client.get(path, headers=first).json()['rating_value'] == 3.5
    assert client.patch(f'/admin/reviews/{rid}', headers=admin, json={'is_approved': True}).status_code == 200
    assert client.get(f'/books/{bid}/reviews').json()['items'][0]['rating_value'] == 3.5
    assert client.get(f'/books/{bid}').json()['average_rating'] == 3.5
    assert client.put(path, headers=first, json={'rating_value': 4.5}).json()['rating_value'] == 4.5
    assert client.get(f'/books/{bid}').json()['average_rating'] is None


def test_existing_integer_ratings_upgrade_without_data_loss(library):
    from sqlalchemy import text
    from backend.db.review_schema import initialize_review_schema
    client, factory, admin, (first, second), bid = library
    engine = factory.kw['bind']
    if engine.dialect.name != 'mssql':
        pytest.skip('SQL Server column migration')
    path = f'/books/{bid}/my-review'
    result = client.put(path, headers=first, json={'rating_value': 4})
    assert result.status_code == 200
    with engine.begin() as connection:
        connection.execute(text('ALTER TABLE dbo.reviews ALTER COLUMN rating_value int NOT NULL'))
    initialize_review_schema(engine)
    initialize_review_schema(engine)
    assert client.get(path, headers=first).json()['rating_value'] == 4
    assert client.put(path, headers=first, json={'rating_value': 3.5}).json()['rating_value'] == 3.5
