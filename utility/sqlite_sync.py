"""Publish and restore checksummed SQLite snapshots without tracking live DB files."""
import argparse
from contextlib import closing, contextmanager
from datetime import datetime, timezone
import fcntl
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import tempfile
import threading

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOTS = ROOT / 'data/sqlite'
RUNTIME = ROOT / '.local/ncaa.sqlite'
PERSONAL = ROOT / '.local/personal.sqlite'
PRIVATE_TABLES = ('watch_lists', 'watch_list_items')
_mutex = threading.Lock()
_last_manifest = None


def digest(path):
    result = hashlib.sha256()
    with open(path, 'rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''): result.update(block)
    return result.hexdigest()


@contextmanager
def file_lock(path):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, 'a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def copy_database(source, destination):
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(f'file:{Path(source).resolve()}?mode=ro', uri=True)) as original, closing(sqlite3.connect(destination, timeout=30)) as target:
        original.backup(target)


def extract_personal(source, destination):
    destination = Path(destination)
    if destination.exists(): return
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix('.partial.sqlite')
    with closing(sqlite3.connect(source)) as original, closing(sqlite3.connect(temporary)) as target:
        for table in PRIVATE_TABLES:
            ddl = original.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone()
            if not ddl: raise RuntimeError('Snapshot missing personal schema: ' + table)
            target.execute(ddl[0])
            rows = original.execute('SELECT * FROM ' + table)
            names = [column[0] for column in rows.description]
            target.executemany('INSERT INTO ' + table + ' VALUES (' + ','.join('?' for _ in names) + ')', rows)
        for (ddl,) in original.execute("SELECT sql FROM sqlite_master WHERE type='index' AND tbl_name IN ('watch_lists','watch_list_items') AND sql IS NOT NULL"):
            target.execute(ddl)
        target.commit()
    temporary.replace(destination)
    os.chmod(destination, 0o600)


def publish(source, directory=SNAPSHOTS, seed_personal=True):
    source, directory = Path(source).resolve(), Path(directory)
    if not source.exists(): raise FileNotFoundError(source)
    if seed_personal: extract_personal(source, PERSONAL)
    directory.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=source.parent) as folder:
        clean = Path(folder) / 'database.sqlite'
        copy_database(source, clean)
        with closing(sqlite3.connect(clean)) as connection:
            connection.execute('PRAGMA foreign_keys=ON')
            connection.execute('DELETE FROM watch_list_items')
            connection.execute('DELETE FROM watch_lists')
            connection.commit()
            # VACUUM rewrites the whole file, which changes every 4 MiB part and makes every reader download the
            # whole snapshot again. Without it new rows land in reused or appended pages, so only the parts that
            # really changed differ. Compact only once free pages pass a quarter of the file.
            pages = connection.execute('PRAGMA page_count').fetchone()[0]
            free = connection.execute('PRAGMA freelist_count').fetchone()[0]
            if pages and free / pages > 0.25:
                connection.execute('VACUUM')
            integrity = connection.execute('PRAGMA integrity_check').fetchone()[0]
            if integrity != 'ok': raise RuntimeError(integrity)
            if connection.execute('PRAGMA foreign_key_check').fetchone(): raise RuntimeError('Foreign-key verification failed')
            counts = {name: connection.execute('SELECT COUNT(*) FROM "' + name.replace('"','""') + '"').fetchone()[0]
                      for (name,) in connection.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")}
        # Independently compressed 4 MiB page ranges keep unchanged regions
        # byte-identical between snapshots, so readers fetch only changed parts.
        chunks = []
        with open(clean, 'rb') as stream:
            number = 0
            while block := stream.read(4 * 1024 * 1024):
                name = f'database.part{number:03}.gz'
                packed = bytearray(gzip.compress(block, compresslevel=6, mtime=0))
                # Python 3.12's mtime=0 fast path includes the platform OS byte;
                # normalize it so Linux Actions and local macOS produce identical files.
                packed[9] = 255
                packed = bytes(packed)
                path = directory / name
                checksum = hashlib.sha256(packed).hexdigest()
                if not path.exists() or digest(path) != checksum:
                    temporary = directory / (name + '.tmp')
                    temporary.write_bytes(packed)
                    temporary.replace(path)
                chunks.append(dict(name=name, sha256=checksum, bytes=len(packed)))
                number += 1
        manifest = dict(format=1, database_sha256=digest(clean), database_bytes=clean.stat().st_size,
                        tables=counts, parts=chunks)
        temporary = directory / 'manifest.json.tmp'
        temporary.write_text(json.dumps(manifest, indent=2) + '\n')
        temporary.replace(directory / 'manifest.json')
        for old in directory.glob('database.part*.gz'):
            if old.name not in {part['name'] for part in chunks}: old.unlink()
    return manifest


def restore(destination=RUNTIME, directory=SNAPSHOTS, force=False):
    global _last_manifest
    destination, directory = Path(destination).resolve(), Path(directory)
    manifest_path = directory / 'manifest.json'
    if not manifest_path.exists():
        if destination.exists(): return destination
        raise FileNotFoundError('No SQLite snapshot. Run the one-time migration and publish, or pull the repository data.')
    signature = (str(manifest_path.resolve()), manifest_path.stat().st_mtime_ns, str(destination))
    if not force and _last_manifest == signature and destination.exists(): return destination
    manifest = json.loads(manifest_path.read_text())
    if manifest.get('format') != 1: raise ValueError('Unsupported SQLite snapshot format')
    marker = destination.with_suffix('.snapshot-sha')
    with _mutex, file_lock(destination.with_suffix('.sync.lock')):
        if not force and destination.exists() and marker.exists() and marker.read_text().strip() == manifest['database_sha256']:
            _last_manifest = signature
            return destination
        destination.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=destination.parent) as folder:
            packed = Path(folder) / 'snapshot.gz'
            with open(packed, 'wb') as output:
                for part in manifest['parts']:
                    if Path(part['name']).name != part['name']: raise ValueError('Invalid snapshot part name')
                    path = directory / part['name']
                    if digest(path) != part['sha256']: raise ValueError('Snapshot checksum failed: ' + part['name'])
                    with open(path, 'rb') as source: shutil.copyfileobj(source, output)
            clean = Path(folder) / 'database.sqlite'
            with gzip.open(packed, 'rb') as source, open(clean, 'wb') as output: shutil.copyfileobj(source, output)
            if digest(clean) != manifest['database_sha256']: raise ValueError('Database checksum failed')
            if destination.exists():
                backups = destination.parent / 'backups'
                backups.mkdir(exist_ok=True)
                stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%f')
                copy_database(destination, backups / f'before-pull-{stamp}.sqlite')
            copy_database(clean, destination)
        marker.write_text(manifest['database_sha256'] + '\n')
        backups = destination.parent / 'backups'
        if backups.exists():
            for old in sorted(backups.glob('before-pull-*.sqlite'))[:-5]: old.unlink()
        os.chmod(destination, 0o600)
        _last_manifest = signature
    return destination


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    publish_parser = sub.add_parser('publish')
    publish_parser.add_argument('--source', default=str(RUNTIME))
    publish_parser.add_argument('--no-personal-seed', action='store_true')
    restore_parser = sub.add_parser('restore')
    restore_parser.add_argument('--destination', default=str(RUNTIME))
    restore_parser.add_argument('--force', action='store_true')
    args = parser.parse_args()
    if args.command == 'publish':
        manifest = publish(args.source, seed_personal=not args.no_personal_seed)
        print(json.dumps(dict(tables=len(manifest['tables']), rows=sum(manifest['tables'].values()),
                             database_bytes=manifest['database_bytes'], packed_bytes=sum(part['bytes'] for part in manifest['parts'])), indent=2))
    else: print(restore(args.destination, force=args.force))


if __name__ == '__main__': main()
