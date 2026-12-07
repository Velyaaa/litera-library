"""Add reader fields without dropping or rewriting existing bookmarks."""
from sqlalchemy import text


def initialize_reader_schema(engine):
    if engine.dialect.name != 'mssql':
        return
    additions = {'label': 'nvarchar(100)', 'file_revision': 'varchar(64)',
                 'format': 'varchar(4)', 'created_at': 'datetime'}
    with engine.begin() as connection:
        for name, sql_type in additions.items():
            connection.execute(text(f"IF COL_LENGTH('dbo.reading_bookmarks', '{name}') IS NULL "
                                    f'ALTER TABLE dbo.reading_bookmarks ADD [{name}] {sql_type} NULL'))
        # nvarchar(max) retains existing locator strings and accommodates complete EPUB CFI values.
        connection.execute(text("""
            IF EXISTS (SELECT 1 FROM sys.columns WHERE object_id = OBJECT_ID('dbo.reading_bookmarks')
                       AND name = 'locator_data' AND (max_length <> -1 OR system_type_id <> 231))
            ALTER TABLE dbo.reading_bookmarks ALTER COLUMN locator_data nvarchar(max) NULL
        """))
