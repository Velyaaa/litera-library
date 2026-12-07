"""Idempotent database creation. Existing tables and data are never dropped."""
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from backend.core.config import database_url
from backend.db.database import Base, engine
import backend.db.models as models
from backend.services.search import initialize_search
from backend.db.reader_schema import initialize_reader_schema
from backend.db.review_schema import initialize_review_schema


def initialize_database():
    url = make_url(database_url())
    if url.get_backend_name() == 'mssql':
        name = url.database
        if not name or len(name) > 128:
            raise ValueError('Invalid DB_NAME')
        admin_engine = create_engine(url.set(database='master'), isolation_level='AUTOCOMMIT')
        try:
            with admin_engine.connect() as connection:
                exists = connection.exec_driver_sql('SELECT DB_ID(?)', (name,)).scalar()
                if exists is None:
                    quoted = name.replace(']', ']]')
                    connection.exec_driver_sql(f'CREATE DATABASE [{quoted}]')
        finally:
            admin_engine.dispose()
    Base.metadata.create_all(bind=engine)
    initialize_reader_schema(engine)
    initialize_review_schema(engine)
    initialize_search(engine)
    print('Database and tables ready. Existing records preserved.')


if __name__ == '__main__':
    initialize_database()
