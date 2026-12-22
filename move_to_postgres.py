"""Copy the writing from data/site.db into an EMPTY Postgres database. The SQLite file is only read.

Set FR_DB_HOST, FR_DB_NAME, FR_DB_USER and FR_DB_PASSWORD_FILE first, then run:
  .venv/bin/python move_to_postgres.py /path/to/data
Pictures and game files are not in the database: copy the uploads folder separately.
"""
import sqlite3, sys
from pathlib import Path
import database

if not database.POSTGRES: raise SystemExit('Set FR_DB_HOST first, so the script knows where Postgres is.')
source = Path(sys.argv[1] if len(sys.argv) > 1 else 'data')/'site.db'
if not source.exists(): raise SystemExit(f'No website database at {source}.')
old = sqlite3.connect(f'file:{source}?mode=ro', uri=True); old.row_factory = sqlite3.Row
database.prepare(None)
with database.connect(None) as new:
    if new.execute('SELECT COUNT(*) FROM entries').fetchone()[0]: raise SystemExit('Postgres already has entries. Nothing was changed.')
    new.execute('DELETE FROM settings')
    for table in ['entries', 'revisions', 'settings']:
        rows = [dict(r) for r in old.execute(f'SELECT * FROM {table}')]
        for row in rows:
            new.execute(f"INSERT INTO {table}({','.join(row)}) VALUES ({','.join('?'*len(row))})", tuple(row.values()))
        key = 'key' if table == 'settings' else 'id'
        copied = [dict(r) for r in new.execute(f'SELECT * FROM {table}')]
        names = list(rows[0]) if rows else []
        same = sorted(([r[n] for n in names] for r in copied), key=str) == sorted(([r[n] for n in names] for r in rows), key=str)
        if not same: raise SystemExit(f'{table} did not copy exactly. Nothing was saved.')
        if key == 'id': new.execute(f"SELECT setval(pg_get_serial_sequence('{table}','id'), COALESCE((SELECT MAX(id) FROM {table}),1), (SELECT COUNT(*)>0 FROM {table}))")
        print(f'{table}: {len(rows)} copied and checked')
print('Done. The SQLite file was not changed.')
