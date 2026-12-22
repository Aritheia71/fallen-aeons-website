"""Create a consistent, private backup of content, revisions, images, and secrets."""
import argparse, os, shutil, sqlite3
from datetime import datetime, timezone
from pathlib import Path
parser=argparse.ArgumentParser();parser.add_argument('destination',type=Path);args=parser.parse_args()
if os.environ.get('FR_DB_HOST'):raise SystemExit('The writing is in Postgres, so this script would miss it. Use pg_dump, and copy the data and game folders.')
source=Path(os.environ.get('FR_DATA',Path(__file__).resolve().parent/'data'))
if not (source/'site.db').exists():raise SystemExit('No website database found.')
if args.destination.resolve().is_relative_to(source.resolve()):
 raise SystemExit('Choose a backup destination outside the live data directory.')
dest=args.destination / datetime.now(timezone.utc).strftime('forsaken-realms-%Y%m%d-%H%M%S')
dest.mkdir(parents=True,mode=0o700,exist_ok=False)
a=sqlite3.connect(source/'site.db');b=sqlite3.connect(dest/'site.db')
try:a.backup(b)
finally:a.close();b.close()
for path in source.iterdir():
 if path.name=='site.db' or path.name.startswith('site.db-'):continue
 if path.is_dir():shutil.copytree(path,dest/path.name)
 else:shutil.copy2(path,dest/path.name)
print('Backup saved:',dest)
