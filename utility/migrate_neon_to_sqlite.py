"""Copy Neon once, read-only and transaction-consistently, into a verified SQLite file."""
import argparse
from collections import defaultdict
from datetime import datetime, timezone
import json
from pathlib import Path
import os
import sqlite3

from dotenv import load_dotenv
import psycopg2
from psycopg2.extras import RealDictCursor

from utility.sqlite_compat import Connection, quote, translate, value


def schema(source):
    with source.cursor(cursor_factory=RealDictCursor) as cursor:
        cursor.execute("SELECT table_name,column_name,data_type,udt_name,is_nullable,column_default,ordinal_position FROM information_schema.columns WHERE table_schema='public' ORDER BY table_name,ordinal_position")
        columns = cursor.fetchall()
        cursor.execute("SELECT c.relname AS table_name,con.contype AS kind,pg_get_constraintdef(con.oid) AS definition FROM pg_constraint con JOIN pg_class c ON c.oid=con.conrelid JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public'")
        constraints = cursor.fetchall()
        cursor.execute("SELECT tablename,indexname,indexdef FROM pg_indexes WHERE schemaname='public'")
        indexes = cursor.fetchall()
        cursor.execute("SELECT viewname,definition FROM pg_views WHERE schemaname='public'")
        views = cursor.fetchall()
        cursor.execute("SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY tablename")
        tables = [row['tablename'] for row in cursor.fetchall()]
    return dict(columns=columns, constraints=constraints, indexes=indexes, views=views, tables=tables)


def column_type(column):
    kind = column['udt_name']
    if kind in ('int2', 'int4', 'int8'): return 'INTEGER'
    if kind in ('float4', 'float8', 'numeric', 'money'): return 'REAL'
    if kind == 'bool': return 'BOOLEAN'
    if kind == 'date': return 'DATE'
    if kind in ('timestamp', 'timestamptz'): return 'TIMESTAMPTZ'
    if kind in ('json', 'jsonb') or column['data_type'] == 'ARRAY': return 'JSON'
    if kind == 'bytea': return 'BLOB'
    return 'TEXT'


def create_schema(target, metadata):
    columns, constraints = defaultdict(list), defaultdict(list)
    for column in metadata['columns']: columns[column['table_name']].append(column)
    for constraint in metadata['constraints']: constraints[constraint['table_name']].append(constraint)
    with target.cursor() as cursor:
        for table in metadata['tables']:
            definitions = []
            for column in columns[table]:
                definition = quote(column['column_name']) + ' ' + column_type(column)
                if column['is_nullable'] == 'NO': definition += ' NOT NULL'
                default = column['column_default']
                if default and 'nextval(' not in default:
                    # A SELECT expression is safely translated independently of DDL.
                    expression = translate('SELECT ' + default)[0][7:]
                    definition += ' DEFAULT (' + expression + ')'
                definitions.append(definition)
            definitions.extend(c['definition'] for c in constraints[table] if c['kind'] in ('p', 'u', 'f', 'c'))
            cursor.execute('CREATE TABLE ' + quote(table) + ' (' + ','.join(definitions) + ')')
    target.commit()
    return columns


def migrate(source_url, destination):
    destination = Path(destination).resolve()
    if destination.exists(): raise FileExistsError(f'Refusing to overwrite {destination}')
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix('.partial.sqlite')
    if temporary.exists(): raise FileExistsError(f'Remove or inspect unfinished export: {temporary}')
    with psycopg2.connect(source_url, connect_timeout=15) as source:
        source.set_session(isolation_level='REPEATABLE READ', readonly=True)
        metadata = schema(source)
        target = Connection(temporary)
        counts = {}
        try:
            columns = create_schema(target, metadata)
            target.raw.execute('PRAGMA foreign_keys=OFF')
            for table in metadata['tables']:
                names = [column['column_name'] for column in columns[table]]
                query = 'SELECT ' + ','.join(quote(name) for name in names) + ' FROM public.' + quote(table)
                with source.cursor(name='sqlite_export') as cursor:
                    cursor.itersize = 2000
                    cursor.execute(query)
                    count = 0
                    while rows := cursor.fetchmany(2000):
                        target.raw.executemany('INSERT INTO ' + quote(table) + ' VALUES (' + ','.join('?' for _ in names) + ')',
                                               [tuple(value(item) for item in row) for row in rows])
                        count += len(rows)
                target.commit()
                with source.cursor() as check:
                    check.execute('SELECT COUNT(*) FROM public.' + quote(table))
                    expected = check.fetchone()[0]
                actual = target.raw.execute('SELECT COUNT(*) FROM ' + quote(table)).fetchone()[0]
                if expected != actual or count != expected:
                    raise RuntimeError(f'Row count mismatch for {table}: source={expected}, copied={actual}')
                counts[table] = count
                print(f'{table}: {count:,} rows verified', flush=True)
            with target.cursor() as cursor:
                for index in metadata['indexes']:
                    cursor.execute(index['indexdef'])
                for view in metadata['views']:
                    cursor.execute('CREATE VIEW ' + quote(view['viewname']) + ' AS ' + view['definition'])
            target.commit()
            failures = target.raw.execute('PRAGMA foreign_key_check').fetchall()
            if failures: raise RuntimeError(f'Foreign-key verification failed: {failures[:5]}')
            result = target.raw.execute('PRAGMA integrity_check').fetchone()[0]
            if result != 'ok': raise RuntimeError('SQLite integrity check: ' + result)
        finally:
            target.close()
    temporary.replace(destination)
    report = dict(exported_at=datetime.now(timezone.utc).isoformat(), tables=counts,
                  total_rows=sum(counts.values()), integrity_check='ok', bytes=destination.stat().st_size)
    destination.with_suffix('.manifest.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', default='.local/neon-full.sqlite')
    args = parser.parse_args()
    load_dotenv()
    source = os.getenv('NEON_DATABASE_URL') or os.getenv('DATABASE_URL')
    if not source or not source.startswith(('postgres://', 'postgresql://')):
        raise SystemExit('Set NEON_DATABASE_URL to the migration source (never needed at runtime).')
    migrate(source, args.output)


if __name__ == '__main__': main()
