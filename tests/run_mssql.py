"""Run the same auth suite against a newly created, uniquely named SQL Server DB."""
import os
from pathlib import Path
import subprocess
import sys
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from backend.core.config import database_url


def main():
    url = make_url(database_url())
    if url.get_backend_name() != 'mssql':
        raise RuntimeError('This runner requires MS SQL Server.')
    name = 'OnlineLibraryTest_' + uuid4().hex
    admin = create_engine(url.set(database='master'), isolation_level='AUTOCOMMIT')
    try:
        with admin.connect() as connection:
            connection.exec_driver_sql(f'CREATE DATABASE [{name}]')
        env = dict(os.environ, TEST_DATABASE_URL=url.set(database=name).render_as_string(hide_password=False))
        result = subprocess.run([sys.executable, '-m', 'pytest', '-q', '-p', 'no:cacheprovider'], env=env,
                                cwd=Path(__file__).resolve().parents[1])
        return result.returncode
    finally:
        # The name is generated here, never supplied by a caller; the real library is untouched.
        with admin.connect() as connection:
            connection.exec_driver_sql(f'ALTER DATABASE [{name}] SET SINGLE_USER WITH ROLLBACK IMMEDIATE')
            connection.exec_driver_sql(f'DROP DATABASE [{name}]')
        admin.dispose()


if __name__ == '__main__':
    raise SystemExit(main())
