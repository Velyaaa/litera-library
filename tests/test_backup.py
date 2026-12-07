import hashlib
import json
import pytest
from tools.backup_library import read_backup, sql_file


def backup_files(folder):
    (folder / 'objects').mkdir()
    key = 'books/example.pdf'
    name = hashlib.sha256(key.encode()).hexdigest()
    (folder / 'objects' / name).write_bytes(b'book content')
    (folder / 'database.bak').write_bytes(b'database content')
    manifest = {'version': 1, 'complete': True,
        'database_sha256': hashlib.sha256(b'database content').hexdigest(),
        'objects': [{'key': key, 'file': name, 'size': 12,
                     'sha256': hashlib.sha256(b'book content').hexdigest()}]}
    (folder / 'manifest.json').write_text(json.dumps(manifest))
    return manifest


def test_backup_detects_database_corruption(tmp_path):
    backup_files(tmp_path)
    assert read_backup(tmp_path)['complete']
    (tmp_path / 'database.bak').write_bytes(b'changed')
    with pytest.raises(ValueError, match='Database backup checksum'):
        read_backup(tmp_path)


def test_backup_detects_object_corruption(tmp_path):
    manifest = backup_files(tmp_path)
    (tmp_path / 'objects' / manifest['objects'][0]['file']).write_bytes(b'changed file')
    with pytest.raises(ValueError, match='Storage object checksum'):
        read_backup(tmp_path)


def test_backup_rejects_path_traversal(tmp_path):
    manifest = backup_files(tmp_path)
    manifest['objects'][0]['file'] = '../../outside'
    (tmp_path / 'manifest.json').write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match='Invalid or duplicate'):
        read_backup(tmp_path)


def test_only_generated_sql_temporary_paths_are_allowed():
    assert sql_file('/var/opt/mssql/data/library_restore_' + 'a'*32 + '.bak')
    for path in ['/var/opt/mssql/data/OnlineLibrary.mdf', '/tmp/file.bak', '/var/opt/mssql/data/library_backup_../file.bak']:
        with pytest.raises(ValueError): sql_file(path)
