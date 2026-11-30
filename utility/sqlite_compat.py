"""SQLite DB-API adapter for the application's existing parameterized SQL.

SQLGlot translates syntax trees, never interpolated parameter values. PostgreSQL
is used only by the explicit one-time migration command, not by this adapter.
"""
from datetime import date, datetime, timezone
from decimal import Decimal
from functools import lru_cache
import fcntl
import json
import math
from pathlib import Path
import re
import sqlite3

import sqlglot
from sqlglot import exp


# Tables stored in the attached personal database, never in snapshots: private ones, and T-Rank, which this Mac
# imports itself (barttorvik.com refuses GitHub's servers; see utility.torvik_sync).
PERSONAL_TABLES = ('watch_lists', 'watch_list_items', 'game_assessment_jobs', 'torvik_ratings', 'torvik_players')


def quote(name):
    return '"' + name.replace('"', '""') + '"'


def value(item):
    if hasattr(item, 'adapted'):  # psycopg2.extras.Json at legacy call sites
        item = item.adapted
    if hasattr(item, 'item'):
        item = item.item()
    if isinstance(item, (dict, list, tuple)):
        return json.dumps(item, default=str, allow_nan=False)
    if isinstance(item, (datetime, date)):
        return item.isoformat()
    if isinstance(item, Decimal):
        item = float(item)
    if isinstance(item, float) and math.isnan(item):
        return "NaN"
    if isinstance(item, memoryview):
        return bytes(item)
    return item


def _timestamp(raw):
    parsed = datetime.fromisoformat(raw.decode().replace('Z', '+00:00'))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


sqlite3.register_converter('DATE', lambda raw: date.fromisoformat(raw.decode()[:10]))
sqlite3.register_converter('TIMESTAMP', _timestamp)
sqlite3.register_converter('TIMESTAMPTZ', _timestamp)
sqlite3.register_converter('BOOLEAN', lambda raw: raw not in (b'0', b'false', b'f'))
sqlite3.register_converter('JSON', lambda raw: json.loads(raw))
sqlite3.register_converter('JSONB', lambda raw: json.loads(raw))


def _transform(node):
    if isinstance(node, exp.Table) and node.db == 'public':
        node.set('db', None)
    if isinstance(node, exp.IndexParameters):
        node.set("using", None)
    if isinstance(node, exp.Cast) and node.to.this in (exp.DataType.Type.JSON, exp.DataType.Type.JSONB, exp.DataType.Type.TIMESTAMP, exp.DataType.Type.TIMESTAMPTZ, exp.DataType.Type.BOOLEAN):
        return node.this
    if isinstance(node, exp.Extract):
        formats = {'MONTH': '%m', 'YEAR': '%Y', 'DAY': '%d', 'EPOCH': '%s'}
        field = str(node.this).upper()
        if field not in formats: raise ValueError('Unsupported date extraction: ' + field)
        return exp.Cast(this=exp.Anonymous(this='strftime', expressions=[exp.Literal.string(formats[field]), node.expression]), to=exp.DataType.build('REAL'))
    if isinstance(node, exp.ArrayAgg):
        return exp.Anonymous(this='json_group_array', expressions=[node.this])
    if isinstance(node, exp.Anonymous):
        names = {'jsonb_agg': 'json_group_array', 'jsonb_build_object': 'json_object',
                 'jsonb_array_length': 'json_array_length', 'jsonb_typeof': 'json_type',
                 'clock_timestamp': 'clock_timestamp'}
        if node.name.lower() in names:
            node.set('this', names[node.name.lower()])
    if isinstance(node, exp.EQ) and isinstance(node.expression, exp.Any):
        argument = node.expression.this
        while isinstance(argument, (exp.Paren, exp.Cast)):
            argument = argument.this
        if isinstance(argument, exp.Array):
            return exp.In(this=node.this, expressions=argument.expressions)
        return exp.In(this=node.this, query=exp.select('value').from_(exp.Anonymous(this='json_each', expressions=[argument])).subquery())
    if isinstance(node, exp.Insert) and isinstance(node.expression, exp.Select) and node.args.get('conflict'):
        if not node.expression.args.get('where'):
            node.expression.set('where', exp.Where(this=exp.true()))
    return node


@lru_cache(maxsize=2048)
def translate(sql, personal=False):
    # Row-to-JSON was used to tolerate additive PostgreSQL migrations. All
    # snapshot columns exist locally, so direct columns retain native types.
    sql = re.sub(r"to_jsonb\((\w+)\)\s*->>\s*'([\w]+)'", r'\1.\2', sql, flags=re.I)
    counter = iter(range(sql.count('%s')))
    sql = re.sub(r'%s', lambda _: f':p{next(counter)}', sql)
    sql = sql.replace('%%', '%')
    result = []
    for tree in sqlglot.parse(sql, read='postgres'):
        if tree is None:
            continue
        tree = tree.transform(_transform)
        if personal:
            for table in tree.find_all(exp.Table):
                if table.name in PERSONAL_TABLES:
                    table.set('db', exp.to_identifier('personal'))
        if isinstance(tree, exp.Create) and str(tree.args.get('kind')).upper() == 'TABLE':
            for column in tree.find_all(exp.ColumnDef):
                datatype = column.args.get('kind')
                if datatype and datatype.this in (exp.DataType.Type.SERIAL, exp.DataType.Type.BIGSERIAL):
                    column.set('kind', exp.DataType.build('INTEGER'))
        generated = tree.sql(dialect='sqlite')
        if isinstance(tree, exp.Create) and tree.args.get('kind') == 'TABLE':
            for column in tree.find_all(exp.ColumnDef):
                if column.args.get('kind') and column.args['kind'].this == exp.DataType.Type.BOOLEAN:
                    name = re.escape(column.this.sql(dialect='sqlite'))
                    generated = re.sub(r'(' + name + r') INTEGER\b', r'\1 BOOLEAN', generated)
        generated = generated.replace("DEFAULT CLOCK_TIMESTAMP()", "DEFAULT (CLOCK_TIMESTAMP())")
        # SQLGlot models conflict columns as ordered expressions; SQLite's
        # conflict target cannot contain its emitted NULLS modifiers.
        generated = re.sub(r'ON CONFLICT\((.*?)\)', lambda m: 'ON CONFLICT(' + re.sub(r' NULLS (FIRST|LAST)', '', m[1]) + ')', generated)
        if isinstance(tree, exp.Create) and tree.args.get("kind") == "INDEX":
            generated = re.sub(r" NULLS (FIRST|LAST)", "", generated)
            # SQLite names an attached schema on the index, not on its table.
            generated = re.sub(r'\bINDEX (IF NOT EXISTS )?(\S+) ON personal\.', r'INDEX \1personal.\2 ON ', generated)
        generated = re.sub(r'\bTIMESTAMPTZ\b', 'TIMESTAMPTZ', generated)
        result.append(generated)
    return tuple(result)


class Cursor:
    def __init__(self, connection, dictionaries=False):
        self.connection = connection
        self.raw = connection.raw.cursor()
        self.dictionaries = dictionaries

    def __enter__(self): return self
    def __exit__(self, *args): self.close()
    def close(self): self.raw.close()
    @property
    def description(self): return self.raw.description
    @property
    def rowcount(self): return self.raw.rowcount
    @property
    def lastrowid(self): return self.raw.lastrowid

    def execute(self, sql, params=()):
        if not isinstance(sql, str):
            sql = sql.as_string(None)
        if re.match(r'^\s*(SELECT|WITH)\b', sql, re.I) and self.connection.raw.execute("SELECT 1 FROM sqlite_temp_master WHERE name='normalized_player_boxes'").fetchone():
            sql = re.sub(r'\b(FROM|JOIN)\s+players_box\b', r'\1 normalized_player_boxes', sql, flags=re.I)
        params = {f'p{i}': value(item) for i, item in enumerate(params or ())} if not isinstance(params, dict) else {k: value(v) for k, v in params.items()}
        # One registered deterministic function replaces the SQL-language PG
        # function. Unknown function definitions fail rather than disappear.
        sql = re.sub(r'CREATE OR REPLACE FUNCTION schedule_pair_key\b.*?\$\$.*?\$\$\s*;', '', sql, flags=re.I | re.S)
        if re.match(r'^\s*SET\s+(statement_timeout|lock_timeout)\b', sql, re.I):
            return self
        truncate = re.fullmatch(r'\s*TRUNCATE(?: TABLE)?\s+([\w, ]+)\s*;?\s*', sql, re.I)
        if truncate:
            for table in truncate[1].split(','):
                self.raw.execute('DELETE FROM ' + quote(table.strip()))
            return self
        sql = re.sub(r'TRUNCATE(?: TABLE)?\s+([\w, ]+);', lambda m: ';'.join('DELETE FROM ' + quote(t.strip()) for t in m[1].split(',')) + ';', sql, flags=re.I)
        # SQLite's additive migrations need an existence check before ALTER.
        for statement in translate(sql, personal=self.connection.personal):
            alter = re.match(r'ALTER TABLE (\S+) ADD COLUMN IF NOT EXISTS (\S+)', statement, re.I)
            if alter:
                columns = {row[1] for row in self.connection.raw.execute('PRAGMA table_info(' + alter[1] + ')')}
                if alter[2].strip('"') in columns:
                    continue
                statement = statement.replace('ADD COLUMN IF NOT EXISTS', 'ADD COLUMN', 1)
            view = re.match(r'CREATE OR REPLACE VIEW (\S+)', statement, re.I)
            if view:
                self.raw.execute('DROP VIEW IF EXISTS ' + view[1])
                statement = statement.replace('CREATE OR REPLACE VIEW', 'CREATE VIEW', 1)
            try:
                self.raw.execute(statement, params)
            except sqlite3.Error as error:
                raise type(error)(f'{error}\nSQLite statement: {statement[:1000]}') from error
        return self

    def executemany(self, sql, rows):
        statements = translate(sql, personal=self.connection.personal)
        if len(statements) != 1:
            raise ValueError('executemany requires one SQL statement')
        self.raw.executemany(statements[0], ({f'p{i}': value(v) for i, v in enumerate(row)} for row in rows))
        return self

    def _row(self, row):
        if row is None: return None
        converted = []
        for item in row:
            if item == "NaN": item = float("nan")
            if isinstance(item, str) and item[:1] in ('{', '['):
                try: item = json.loads(item)
                except ValueError: pass
            converted.append(item)
        return dict(zip((column[0] for column in self.description), converted)) if self.dictionaries else tuple(converted)
    def fetchone(self): return self._row(self.raw.fetchone())
    def fetchmany(self, size=1): return [self._row(row) for row in self.raw.fetchmany(size)]
    def fetchall(self): return [self._row(row) for row in self.raw.fetchall()]
    def __iter__(self):
        while (row := self.fetchone()) is not None:
            yield row


class Connection:
    def __init__(self, path, personal_path=None):
        self.personal = personal_path is not None
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.raw = sqlite3.connect(self.path, timeout=30, detect_types=sqlite3.PARSE_DECLTYPES)
        if personal_path is not None:
            self.raw.execute('ATTACH DATABASE ? AS personal', (str(personal_path),))
        # The API serves reads while background importers write live scores and
        # refresh idempotent views. WAL lets those readers continue without
        # holding a lock that blocks the importer.
        self.raw.execute('PRAGMA journal_mode=WAL')
        self.raw.execute('PRAGMA foreign_keys=ON')
        self.raw.execute('PRAGMA busy_timeout=30000')
        # Read through a temporary view so every stats consumer groups nickname
        # variants consistently, while preserving the imported source rows.
        from utility.player_identity import roster_resolver
        has_roster = self.raw.execute("SELECT 1 FROM sqlite_master WHERE name='team_season_roster'").fetchone()
        has_boxes = self.raw.execute("SELECT 1 FROM sqlite_master WHERE name='players_box'").fetchone()
        if has_roster and has_boxes:
            roster = self.raw.execute('SELECT season,team,player FROM team_season_roster').fetchall()
            self.raw.create_function('canonical_player', 3, roster_resolver(roster))
            columns = [row[1] for row in self.raw.execute('PRAGMA main.table_info(players_box)')]
            seasons = dict(self.raw.execute('SELECT gameid,season FROM main.games'))
            self.raw.create_function('player_game_season', 1, seasons.get, deterministic=True)
            season_sql = 'season' if 'season' in columns else 'player_game_season(gameid)'
            projection = ','.join(f'canonical_player(player,team,{season_sql}) AS player' if name == 'player' else quote(name) for name in columns)
            self.raw.execute('CREATE TEMP VIEW normalized_player_boxes AS SELECT ' + projection + ' FROM main.players_box')
        self.locks = []
        self.closed = False
        self.raw.create_function('regexp_replace', -1, lambda text, pattern, replacement, *flags: re.sub(pattern.replace("[^[:alnum:]]", "[^A-Za-z0-9]").replace("[[:alnum:]]", "[A-Za-z0-9]"), replacement, text) if text is not None else None, deterministic=True)
        self.raw.create_function('btrim', 1, lambda text: text.strip() if text is not None else None, deterministic=True)
        self.raw.create_function('to_regclass', 1, self._table)
        self.raw.create_function('clock_timestamp', 0, lambda: datetime.now(timezone.utc).isoformat())
        self.raw.create_function('pg_try_advisory_xact_lock', 1, self._lock)
        self.raw.create_function('schedule_pair_key', 2, lambda a, b: '|'.join(sorted(re.sub('[^a-z0-9]', '', n.lower()) for n in (a, b))) if a and b else None, deterministic=True)
        self.raw.create_function('jsonb_path_exists', 2, self._json_path)

    def _table(self, name):
        if self.personal and name in PERSONAL_TABLES:
            return name if self.raw.execute('SELECT 1 FROM personal.sqlite_master WHERE name=?', (name,)).fetchone() else None
        return name if self.raw.execute("SELECT 1 FROM sqlite_master WHERE name=? UNION SELECT 1 FROM sqlite_temp_master WHERE name=?", (name, name)).fetchone() else None
    @staticmethod
    def _json_path(document, path):
        if path != '$.games[*] ? (@.gameid == null)':
            raise ValueError('Unsupported JSON path: ' + path)
        return any(game.get('gameid') is None for game in json.loads(document).get('games', []))
    def _lock(self, key):
        lockdir = self.path.parent / 'locks'
        lockdir.mkdir(exist_ok=True)
        handle = open(lockdir / f'{key}.lock', 'a')
        try: fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            handle.close()
            return False
        self.locks.append(handle)
        return True
    def _unlock(self):
        for handle in self.locks: handle.close()
        self.locks.clear()
    def cursor(self, cursor_factory=None): return Cursor(self, dictionaries=cursor_factory is not None)
    def commit(self):
        self.raw.commit()
        self._unlock()
    def rollback(self):
        self.raw.rollback()
        self._unlock()
    def close(self):
        self.raw.close()
        self._unlock()
        self.closed = True
    def __enter__(self): return self
    def __exit__(self, kind, *args):
        if kind: self.rollback()
        else: self.commit()


def execute_values(cursor, sql, rows, template=None, page_size=100, fetch=False):
    rows = list(rows)
    if not rows: return [] if fetch else None
    if not isinstance(cursor, Cursor):
        from psycopg2.extras import execute_values as postgres_values
        return postgres_values(cursor, sql, rows, template=template, page_size=page_size, fetch=fetch)
    template = template or '(' + ','.join(['%s'] * len(rows[0])) + ')'
    statement = sql.replace('%s', template, 1)
    results = []
    for row in rows:
        cursor.execute(statement, row)
        if fetch: results.extend(cursor.fetchall())
    return results if fetch else None
