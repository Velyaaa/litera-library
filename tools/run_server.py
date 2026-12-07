"""Local IDE entry point. Docker remains available separately on port 8000."""
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main():
    # Set this before importing application settings so reset links use this server.
    os.environ.setdefault('PUBLIC_URL', 'http://127.0.0.1:8001')
    import uvicorn
    from backend.db.init_db import initialize_database

    initialize_database()
    uvicorn.run('backend.main:app', host='127.0.0.1', port=8001)


if __name__ == '__main__':
    main()
