"""SQL Server full-text index for title, author and category (neutral word breaker)."""
import re
from sqlalchemy import text, or_


def initialize_search(engine):
    if engine.dialect.name != 'mssql':
        return
    with engine.connect().execution_options(isolation_level='AUTOCOMMIT') as connection:
        if connection.execute(text("SELECT FULLTEXTSERVICEPROPERTY('IsFullTextInstalled')")).scalar() != 1:
            raise RuntimeError('SQL Full-Text Search is missing. Run docker compose up -d --build --wait.')
        connection.execute(text("""
            IF NOT EXISTS (SELECT 1 FROM sys.fulltext_catalogs WHERE name = 'library_catalog')
            CREATE FULLTEXT CATALOG library_catalog WITH ACCENT_SENSITIVITY = OFF
        """))
        connection.execute(text("""
            IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE object_id = OBJECT_ID('dbo.books') AND name = 'ux_books_fts_id')
            CREATE UNIQUE INDEX ux_books_fts_id ON dbo.books(id)
        """))
        connection.execute(text("""
            IF NOT EXISTS (SELECT 1 FROM sys.fulltext_indexes WHERE object_id = OBJECT_ID('dbo.books'))
            CREATE FULLTEXT INDEX ON dbo.books(title LANGUAGE 0, author LANGUAGE 0, category LANGUAGE 0)
            KEY INDEX ux_books_fts_id ON library_catalog WITH CHANGE_TRACKING AUTO, STOPLIST = OFF
        """))


def search_terms(value):
    return re.findall(r"[^\W_]+(?:['’][^\W_]+)*", value.casefold(), re.UNICODE)[:12]


def apply_search(query, db, value):
    from backend.db.models import Book
    terms = search_terms(value)
    if not terms:
        return query.filter(False)
    if db.bind.dialect.name == 'mssql':
        # Only quoted prefix words generated here enter the FTS grammar. No raw search operators.
        # Intersect result sets per word so "title author" can span different columns.
        # A single CONTAINS(..., 'word1 AND word2') requires both in the same column.
        for index, term in enumerate(terms):
            parameter = f'fts_{index}'
            query = query.filter(text('books.id IN (SELECT [KEY] FROM CONTAINSTABLE(dbo.books, '
                                      f'(title, author, category), :{parameter}))')).params(
                **{parameter: '"' + term[:80] + '*"'})
        return query
    # Deterministic fallback for isolated SQLite tests only; production uses the full-text index.
    for term in terms:
        query = query.filter(or_(Book.title.ilike('%' + term + '%'), Book.author.ilike('%' + term + '%'),
                                 Book.category.ilike('%' + term + '%')))
    return query
