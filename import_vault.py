"""One-time copy of the selected manuscripts and lore. Never writes to the vault."""
import argparse, hashlib, json
from pathlib import Path
from app import db, DATA, CATEGORIES
parser=argparse.ArgumentParser();parser.add_argument('vault',type=Path);args=parser.parse_args()
r=args.vault
with db() as con:
    if con.execute('SELECT COUNT(*) FROM entries').fetchone()[0]: raise SystemExit('Content already exists. Import stopped to preserve your edits.')
    manifest=[]
    def add(path,kind,title,category='',published=0,position=0):
        body=path.read_text()
        con.execute('INSERT INTO entries(kind,title,category,body,published,position) VALUES (?,?,?,?,?,?)',(kind,title,category,body,published,position))
        manifest.append({'source':str(path),'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'kind':kind,'published':bool(published)})
    add(r/'Book 1'/'!Prologue.md','chapter','Prologue',published=1,position=0)
    add(r/'Book 1'/'Chapter 1.md','chapter','Chapter One · A City of Chains',published=1,position=1)
    for cat in CATEGORIES:
        for path in sorted((r/cat).glob('*.md')): add(path,'lore',path.stem,cat)
    overview='''Magic was once a gift meant to heal, create, and guide. Centuries after the Shattered Wars, Myrath still lives with the consequences of turning that gift into a weapon. The Crown demands control. The Sovereign Flame argues for understanding. Beyond their disputes, corruption continues to spread.

Kaela Thorne arrives in Eldoria carrying Stormcaller and a purpose she has no intention of abandoning: to rid herself of magic forever. A mercenary raised among the Frostfang Company, she trusts the strength of her sword far more than the power within her.

Liora Serathis wants something very different. Curious and determined, the young noble seeks to understand her unusual magic—and prove that it can help rather than harm. Where Kaela sees something to escape, Liora sees something worth understanding.

Between them lies a world of old wounds, conflicting loyalties, and truths neither can face alone. Trust will not come easily. What grows from it may prove harder still to name.'''
    con.execute('INSERT INTO settings(key,value) VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',('overview',overview))
(DATA/'import-manifest.json').write_text(json.dumps(manifest,indent=2))
print(f'Imported 2 chapters and {len(manifest)-2} private lore drafts. Source files were not changed.')
