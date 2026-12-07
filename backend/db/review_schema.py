"""Allow half-star ratings while preserving existing reviews."""
from sqlalchemy import text


def initialize_review_schema(engine):
    if engine.dialect.name != 'mssql':
        return
    with engine.begin() as connection:
        connection.execute(text("""
            IF EXISTS (SELECT 1 FROM sys.columns
                       WHERE object_id = OBJECT_ID('dbo.reviews')
                       AND name = 'rating_value' AND system_type_id = 56)
            ALTER TABLE dbo.reviews ALTER COLUMN rating_value float NOT NULL
        """))
