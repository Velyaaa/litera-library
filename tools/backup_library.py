"""Backup the library and verify a restore in a separate database and bucket."""
import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
import re
import sys
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from backend.core.config import database_url
from backend.db.database import Base, engine
import backend.db.models as models
from backend.services.storage import get_storage, managed_key


def digest(path):
    with path.open('rb') as source:
        return hashlib.file_digest(source, 'sha256').hexdigest()


def identifier(value):
    return '[' + value.replace(']', ']]') + ']'


def literal(value):
    return "N'" + value.replace("'", "''") + "'"


def sql_file(value):
    if not re.fullmatch(r'/var/opt/mssql/data/library_(backup|restore)_[a-f0-9]{32}\.bak', value):
        raise ValueError('Invalid temporary SQL backup path.')
    return value


def row_counts(connection):
    return {table.name: connection.exec_driver_sql(
        f'SELECT COUNT_BIG(*) FROM {identifier(table.name)}').scalar_one()
        for table in Base.metadata.sorted_tables}


def run_sql_operation(connection, command):
    # SQL Server backup/restore emits several completion messages. Drain them all
    # before closing the cursor, otherwise pyodbc may cancel the operation early.
    cursor = connection.connection.driver_connection.cursor()
    try:
        cursor.execute(command)
        while cursor.nextset():
            pass
    finally:
        cursor.close()


def write_manifest(folder, manifest):
    (folder / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')


def create_backup(folder, server_file):
    if (folder / 'manifest.json').exists():
        raise ValueError('Choose a new empty backup folder.')
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'objects').mkdir(exist_ok=True)
    url = make_url(database_url())
    if url.get_backend_name() != 'mssql':
        raise ValueError('SQL Server is required.')
    storage = get_storage()
    storage.ensure_bucket()
    with engine.connect().execution_options(isolation_level='AUTOCOMMIT') as connection:
        run_sql_operation(connection, f'BACKUP DATABASE {identifier(url.database)} TO DISK = '
                          f'{literal(server_file)} WITH COPY_ONLY, CHECKSUM, INIT')
        counts = row_counts(connection)
        references = connection.exec_driver_sql('SELECT file_url, cover_url FROM books').all()
    items = []
    keys = set()
    for obj in storage.client.list_objects(storage.bucket, recursive=True):
        key = obj.object_name
        filename = hashlib.sha256(key.encode()).hexdigest()
        destination = folder / 'objects' / filename
        storage.client.fget_object(storage.bucket, key, str(destination))
        info = storage.client.stat_object(storage.bucket, key)
        if destination.stat().st_size != info.size:
            raise ValueError('Object changed during backup. Keep the application stopped.')
        items.append({'key': key, 'file': filename, 'size': info.size,
                      'sha256': digest(destination), 'content_type': info.content_type})
        keys.add(key)
    for row in references:
        for key in row:
            if managed_key(key) and key not in keys:
                raise ValueError('A book refers to a missing storage object. Backup is incomplete.')
    write_manifest(folder, {'version': 1, 'complete': False,
        'created_at': datetime.now(timezone.utc).isoformat(), 'database': url.database,
        'rows': counts, 'objects': items})
    print(f'SQL snapshot ready; {len(items)} storage objects copied.')


def read_backup(folder, complete=True):
    manifest = json.loads((folder / 'manifest.json').read_text(encoding='utf-8'))
    if manifest.get('version') != 1 or (complete and manifest.get('complete') is not True):
        raise ValueError('Incomplete or unsupported backup.')
    if complete and digest(folder / 'database.bak') != manifest.get('database_sha256'):
        raise ValueError('Database backup checksum does not match.')
    seen = set()
    for item in manifest['objects']:
        expected = hashlib.sha256(item['key'].encode()).hexdigest()
        if item['file'] != expected or item['key'] in seen:
            raise ValueError('Invalid or duplicate object in manifest.')
        seen.add(item['key'])
        path = folder / 'objects' / expected
        if path.stat().st_size != item['size'] or digest(path) != item['sha256']:
            raise ValueError('Storage object checksum does not match.')
    return manifest


def finalize(folder):
    manifest = read_backup(folder, complete=False)
    manifest['database_sha256'] = digest(folder / 'database.bak')
    manifest['complete'] = True
    write_manifest(folder, manifest)
    print('Backup complete. Database and object SHA-256 checksums recorded.')


def verify_restore(folder, server_file):
    manifest = read_backup(folder)
    name = 'OnlineLibraryRestore_' + uuid4().hex
    bucket = 'library-restore-' + uuid4().hex
    url = make_url(database_url())
    master = create_engine(url.set(database='master'), isolation_level='AUTOCOMMIT')
    storage = get_storage()
    client = storage.client
    created_bucket = False
    probe = None
    try:
        with master.connect() as connection:
            run_sql_operation(connection, f'RESTORE VERIFYONLY FROM DISK = {literal(server_file)} WITH CHECKSUM')
            files = connection.exec_driver_sql(f'RESTORE FILELISTONLY FROM DISK = {literal(server_file)}').mappings().all()
            moves = []
            for index, file in enumerate(files):
                if file['Type'] not in ('D', 'L'):
                    raise ValueError('Unsupported SQL backup file type.')
                extension = 'ldf' if file['Type'] == 'L' else 'mdf'
                destination = f'/var/opt/mssql/data/{name}_{index}.{extension}'
                moves.append(f'MOVE {literal(file["LogicalName"])} TO {literal(destination)}')
            run_sql_operation(connection, f'RESTORE DATABASE {identifier(name)} FROM DISK = {literal(server_file)} '
                              f'WITH CHECKSUM, RECOVERY, ' + ', '.join(moves))
        probe = create_engine(url.set(database=name))
        with probe.connect() as connection:
            if row_counts(connection) != manifest['rows']:
                raise ValueError('Restored SQL table counts do not match.')
        if client.bucket_exists(bucket):
            raise ValueError('Restore verification bucket already exists.')
        client.make_bucket(bucket)
        created_bucket = True
        for item in manifest['objects']:
            client.fput_object(bucket, item['key'], str(folder / 'objects' / item['file']),
                               content_type=item['content_type'] or 'application/octet-stream')
            response = client.get_object(bucket, item['key'])
            try:
                checksum = hashlib.sha256()
                for chunk in response.stream(1024 * 1024): checksum.update(chunk)
                if checksum.hexdigest() != item['sha256']:
                    raise ValueError('Restored storage object does not match.')
            finally:
                response.close()
                response.release_conn()
        report = {'verified_at': datetime.now(timezone.utc).isoformat(),
                  'tables': len(manifest['rows']), 'objects': len(manifest['objects']),
                  'original_database_unchanged': True}
    finally:
        if probe is not None: probe.dispose()
        # These names are generated above; the existing library is never a restore target.
        with master.connect() as connection:
            if connection.exec_driver_sql('SELECT DB_ID(?)', (name,)).scalar() is not None:
                connection.exec_driver_sql(f'ALTER DATABASE {identifier(name)} SET SINGLE_USER WITH ROLLBACK IMMEDIATE')
                connection.exec_driver_sql(f'DROP DATABASE {identifier(name)}')
        master.dispose()
        if created_bucket:
            for obj in client.list_objects(bucket, recursive=True):
                client.remove_object(bucket, obj.object_name)
            client.remove_bucket(bucket)
    (folder / 'restore-check.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(f'Restore verified: {report["tables"]} SQL tables, {report["objects"]} storage objects. Temporary copies removed.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['create', 'finalize', 'check', 'verify'])
    parser.add_argument('folder', type=Path)
    parser.add_argument('--sql-file', type=sql_file)
    args = parser.parse_args()
    if args.command in ('create', 'verify') and not args.sql_file:
        parser.error('--sql-file is required')
    if args.command == 'create': create_backup(args.folder, args.sql_file)
    elif args.command == 'finalize': finalize(args.folder)
    elif args.command == 'check': read_backup(args.folder); print('Backup checksums valid.')
    else: verify_restore(args.folder, args.sql_file)


if __name__ == '__main__':
    main()
