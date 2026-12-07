"""Settings and secrets loaded from environment, never from source code."""
import os
from dataclasses import dataclass
from dotenv import load_dotenv
from sqlalchemy.engine import URL
from backend.core.paths import PROJECT_ROOT

load_dotenv(PROJECT_ROOT / '.env')

@dataclass(frozen=True)
class Settings:
    jwt_secret: str = os.getenv('JWT_SECRET', '')
    token_minutes: int = int(os.getenv('TOKEN_MINUTES', '30'))
    reset_minutes: int = int(os.getenv('RESET_MINUTES', '30'))
    public_url: str = os.getenv('PUBLIC_URL', 'http://127.0.0.1:8000')
    smtp_host: str = os.getenv('SMTP_HOST', '127.0.0.1')
    smtp_port: int = int(os.getenv('SMTP_PORT', '1025'))
    smtp_user: str = os.getenv('SMTP_USER', '')
    smtp_password: str = os.getenv('SMTP_PASSWORD', '')
    smtp_starttls: bool = os.getenv('SMTP_STARTTLS', 'false').lower() == 'true'
    smtp_from: str = os.getenv('SMTP_FROM', 'library@example.com')
    rate_limit: bool = os.getenv('RATE_LIMIT_ENABLED', 'true').lower() == 'true'
    minio_endpoint: str = os.getenv('MINIO_ENDPOINT', '127.0.0.1:9000')
    minio_access_key: str = os.getenv('MINIO_ROOT_USER', '')
    minio_secret_key: str = os.getenv('MINIO_ROOT_PASSWORD', '')
    minio_secure: bool = os.getenv('MINIO_SECURE', 'false').lower() == 'true'
    minio_bucket: str = os.getenv('MINIO_BUCKET', 'library')

    def validate(self):
        if len(self.jwt_secret.encode()) < 32:
            raise RuntimeError('JWT_SECRET must contain at least 32 bytes; run setup.ps1.')
        if self.token_minutes <= 0 or self.reset_minutes <= 0:
            raise RuntimeError('Token lifetimes must be positive.')

settings = Settings()

def database_url():
    return os.getenv('DATABASE_URL') or URL.create(
        'mssql+pyodbc', username=os.getenv('DB_USER', 'sa'),
        password=os.getenv('DB_PASSWORD', ''), host=os.getenv('DB_HOST', '127.0.0.1'),
        port=int(os.getenv('DB_PORT', '1433')), database=os.getenv('DB_NAME', 'OnlineLibrary'),
        query={'driver': os.getenv('DB_DRIVER', 'ODBC Driver 17 for SQL Server'),
               'TrustServerCertificate': 'yes'})
