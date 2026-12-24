import functools, hashlib, hmac, io, ipaddress, json, os, re, secrets, time, unicodedata
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import quote
import bleach
import markdown
from flask import Flask, abort, flash, redirect, render_template, request, send_file, send_from_directory, session, url_for
from markupsafe import Markup
from PIL import Image, UnidentifiedImageError
import database, signin
from werkzeug.security import check_password_hash, generate_password_hash

ROOT = Path(__file__).resolve().parent
DATA = Path(os.environ.get('FR_DATA', ROOT / 'data'))
DATA.mkdir(parents=True, exist_ok=True)
os.chmod(DATA, 0o700)
(DATA / 'uploads').mkdir(exist_ok=True)
# Sounds, videos and models for the game page can live in their own folder on the server.
GAME_FILES = Path(os.environ.get('FR_GAME_FILES', DATA / 'uploads'))

def private_write(path, value):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w') as f: f.write(value)

if not (DATA / 'secret').exists(): private_write(DATA / 'secret', secrets.token_hex(32))
app = Flask(__name__)
app.config.update(SECRET_KEY=(DATA / 'secret').read_text(), MAX_CONTENT_LENGTH=15*1024*1024,
    SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax',
    SESSION_COOKIE_SECURE=os.environ.get('FR_HTTPS') == '1', PERMANENT_SESSION_LIFETIME=timedelta(hours=2))
GAME_CATEGORIES = ['Devlog', 'Screenshots', 'Art', '3D models & assets', 'Animations', 'Music & sound']
AUDIO_TYPES = {'mp3':'audio/mpeg', 'ogg':'audio/ogg', 'wav':'audio/wav', 'flac':'audio/flac', 'm4a':'audio/mp4'}
VIDEO_TYPES = {'mp4':'video/mp4', 'webm':'video/webm'}
FILE_TYPES = {'zip', 'glb', 'blend', 'fbx', 'obj', 'png', 'kra'}
GAME_FILE_LIMIT = 100*1024*1024
GAME_INTRO = '''*The Fallen Aeons: Myrath* is also a game: a stylized 3D open-world action RPG. It follows the same story as the book, only this time you play it, and it can show you more of the world along the way.

I'm building it in C++ with raylib and making my own assets for it: characters, creatures, places, animations and sound. Chapter One is in as a base, and the world grows from there.'''
# Reader comments: where they can be left, and how much one visitor can send.
COMMENT_KINDS = {'chapter':'chapters'}
COMMENT_MODES = {'open':'Show new comments straight away', 'approve':'Hold every new comment until I approve it', 'closed':'Closed: no new comments (the ones already there stay)'}
COMMENTS_PER_15_MINUTES, COMMENTS_PER_DAY = 5, 30
# More than this from everyone together in one hour looks like an attack, so the rest wait for approval.
COMMENTS_PER_HOUR_FROM_EVERYONE = 60
AUTHOR_NAME = 'Ariella Laurent'
RESERVED_NAMES = {'ariellalaurent', 'aritheia', 'author', 'theauthor', 'admin', 'administrator'}
LINK = re.compile(r'://|www\.|\[url|<a\s|\b[\w-]+\.(?:com|net|org|info|biz|io|co|ru|cn|xyz|top|shop|site|online|club|link|live|store|app|dev|me|gg|ly)\b', re.I)
CATEGORIES = ['Characters', 'Species', 'Factions', 'Locations', 'Magic', 'Items', 'Creatures', 'Events', 'History', 'Timeline']

def db(): return database.connect(DATA)

database.prepare(DATA)
signin.setup(app)
with db() as con:
    if not con.execute("SELECT 1 FROM settings WHERE key='password'").fetchone():
        password = secrets.token_urlsafe(20)
        con.execute('INSERT INTO settings(key,value) VALUES (?,?)', ('password', generate_password_hash(password)))
        private_write(DATA / 'initial-password.txt', password+'\n')

def setting(key, fallback=''):
    with db() as con:
        row=con.execute('SELECT value FROM settings WHERE key=?',(key,)).fetchone()
    return row['value'] if row else fallback

def entries(kind, public=True):
    with db() as con:
        return con.execute('SELECT * FROM entries WHERE kind=? AND removed=0'+(' AND published=1' if public else '')+' ORDER BY position, title', (kind,)).fetchall()

LIST_ITEM = re.compile(r' {0,3}(?:[-*+]|\d{1,2}\.)[ \t]+\S')

def separate_lists(source):
    # Notes put a list right under a line of text, and the next line right under the list. Markdown wants empty lines there.
    lines=[]; in_list=in_code=False
    for line in source.split('\n'):
        if line.lstrip().startswith('```'): in_code=not in_code
        if not in_code:
            if LIST_ITEM.match(line):
                if lines and lines[-1].strip() and not in_list: lines.append('')
                in_list=True
            elif line.strip() and not line[0].isspace():
                if in_list and lines[-1].strip(): lines.append('')
                in_list=False
        lines.append(line)
    return '\n'.join(lines)

def render_markdown(source, keep_lines=False):
    source = re.sub(r'\A---\s*\n.*?\n---\s*\n', '', source, flags=re.S)
    source = re.sub(r'\{\{([^}]+)\}\}', r'\1', source)
    def wiki(match):
        target, _, label = match.group(1).partition('|')
        title=target.rsplit('/',1)[-1].split('#')[0]
        return f'[{label or title}](/lore/{links[title]})' if title in links else (label or title)
    links={}
    if '[[' in source:
        with db() as con: links={row['title']:row['id'] for row in con.execute("SELECT id,title FROM entries WHERE kind='lore' AND published=1")}
    source=re.sub(r'!?\[\[([^\]]+)\]\]', wiki, source)
    html=markdown.markdown(separate_lists(source), extensions=['extra','sane_lists']+(['nl2br'] if keep_lines else []))
    return Markup(bleach.clean(html, tags={'p','br','em','strong','h1','h2','h3','h4','ul','ol','li','blockquote','hr','a','code','pre','table','thead','tbody','tr','td','th','del'}, attributes={'a':['href','title']}, protocols=['https','http','mailto'], strip=True))
app.jinja_env.filters['markdown']=render_markdown
def character_facts(source):
    header=re.match(r'\A---\s*\n(.*?)\n---',source,re.S)
    if not header: return []
    fields={'race':'Heritage','age':'Age','gender':'Gender','height':'Height','occupation':'Occupation','affiliation':'Affiliation','status':'Status'}
    facts=[]
    for key,label in fields.items():
        match=re.search(r'^'+key+r':\s*([^\n]+)$',header.group(1),re.M)
        if match:
            value=match.group(1).strip().strip('\"')
            if value and value not in ['[]','null']: facts.append((label,value))
    return facts
app.jinja_env.filters['character_facts']=character_facts

def render_lore(source):
    # Hide empty template sections only in the public presentation; stored notes are unchanged.
    source=re.sub(r'^#{1,6}[^\n]*\n(?=\s*(?:#{1,6} |\Z))','',source,flags=re.M)
    # Lore is written as short notes, one to a line, so each line keeps its own line as it does in Obsidian.
    return render_markdown(source, keep_lines=True)
app.jinja_env.filters['lore_markdown']=render_lore


# The address of a style or script changes when the file does, so browsers never mix an old one with a new page.
ASSET_VERSION=hashlib.sha256(b''.join(p.read_bytes() for p in sorted((ROOT/'static').glob('*.*')))).hexdigest()[:10]
@app.template_global()
def asset(name): return url_for('static',filename=name,v=ASSET_VERSION)

@app.template_filter('day')
def day(stamp): return f"{datetime.fromisoformat(stamp):%-d %B %Y}"

@app.context_processor
def context():
    if 'csrf' not in session: session['csrf']=secrets.token_urlsafe(32)
    return dict(authentik=signin.ENABLED, csrf=session['csrf'], categories=CATEGORIES, disclaimer='All artwork is AI-generated. The story is my own original work.')

def is_admin():
    if signin.ENABLED: return bool(session.get('admin')) and session.get('auth_version')==signin.VERSION
    return bool(session.get('admin')) and session.get('auth_version') == hashlib.sha256(setting('password').encode()).hexdigest()

def save_game_file(upload):
    extension=upload.filename.rsplit('.',1)[-1].lower() if '.' in upload.filename else ''
    head=upload.stream.read(16); upload.stream.seek(0)
    looks_right={'mp3':head[:3]==b'ID3' or (len(head)>1 and head[0]==0xFF and head[1]&0xE0==0xE0), 'ogg':head[:4]==b'OggS', 'wav':head[:4]==b'RIFF' and head[8:12]==b'WAVE', 'flac':head[:4]==b'fLaC', 'm4a':head[4:8]==b'ftyp', 'mp4':head[4:8]==b'ftyp', 'webm':head[:4]==b'\x1aE\xdf\xa3'}
    known=[*AUDIO_TYPES,*VIDEO_TYPES,*FILE_TYPES]
    if extension not in known: abort(400,'Please choose one of these file types: '+', '.join(sorted(known))+'.')
    if not looks_right.get(extension,True): abort(400,'That file does not look like a real '+extension+' file.')
    stored=secrets.token_hex(16)+'.'+extension
    upload.save(GAME_FILES/stored)
    if (GAME_FILES/stored).stat().st_size>GAME_FILE_LIMIT:
        (GAME_FILES/stored).unlink(); abort(413,'Files can be up to 100 MB.')
    return stored, re.sub(r'[^\w .()-]','_',Path(upload.filename).name)[-120:]

def visitor():
    # Behind NGINX every request arrives from NGINX itself, which passes on the visitor's own address.
    address=(request.headers.get('X-Real-IP','') if os.environ.get('FR_BEHIND_PROXY')=='1' else '') or request.remote_addr or 'unknown'
    try: ip=ipaddress.ip_address(address)
    except ValueError: return 'unknown'
    # One home usually has a whole /64 of IPv6 addresses.
    return str(ipaddress.ip_network((ip,64),strict=False)) if ip.version==6 else str(ip)

@app.template_filter('is_audio')
def is_audio(name): return name.rsplit('.',1)[-1] in AUDIO_TYPES

@app.template_filter('is_video')
def is_video(name): return name.rsplit('.',1)[-1] in VIDEO_TYPES

@app.before_request
def protect():
    if request.method=='POST':
        if request.path.startswith('/admin/edit/game') and is_admin(): request.max_content_length=GAME_FILE_LIMIT+16*1024*1024
        if not secrets.compare_digest(session.get('csrf','missing'),request.form.get('csrf','')): abort(400,'Your session expired. Reload the page and try again.')

@app.after_request
def headers(response):
    response.headers['X-Content-Type-Options']='nosniff'
    response.headers['X-Frame-Options']='DENY'
    response.headers['Referrer-Policy']='same-origin'
    response.headers['Content-Security-Policy']="default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; font-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'"
    if request.path.startswith('/admin'): response.headers['Cache-Control']='no-store'
    return response

def admin_required(fn):
    @functools.wraps(fn)
    def wrapped(*args,**kwargs):
        if not is_admin():
            session.clear(); return redirect(url_for('login'))
        return fn(*args,**kwargs)
    return wrapped

@app.get('/')
def landing(): return render_template('landing.html', page='landing')

@app.get('/home')
def home(): return render_template('home.html',page='home', overview=setting('overview'), chapters=entries('chapter'))

@app.get('/chapters')
@app.get('/chapters/<int:entry_id>')
def chapters(entry_id=None):
    rows=entries('chapter'); selected=next((r for r in rows if r['id']==entry_id),None) if entry_id else (rows[0] if rows else None)
    if entry_id and not selected: abort(404)
    return show_chapter(rows,selected)

def show_chapter(rows,selected,draft=None,problem=None):
    return render_template('chapters.html',page='chapters',chapters=rows,selected=selected,thread=thread(selected,draft,problem) if selected else None)

def comment_mode(): return setting('comments','open')

def thread(entry,draft=None,problem=None):
    with db() as con: comments=con.execute('SELECT * FROM comments WHERE entry_id=?'+('' if is_admin() else ' AND waiting=0')+' ORDER BY id',(entry['id'],)).fetchall()
    return dict(entry=entry,comments=comments,mode=comment_mode(),draft=draft or {},problem=problem,is_author=is_admin(),author_name=AUTHOR_NAME)

def tidy(text,lines=False):
    # Plain text only: no control characters, and none of the marks that make text run backwards.
    text=''.join(c for c in text.replace('\r\n','\n') if (c=='\n' and lines) or not (unicodedata.category(c) in ['Cc','Cs'] or c in '\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069'))
    return re.sub(r'\n{3,}','\n\n',text).strip() if lines else ' '.join(text.split())

@app.post('/comment/<int:entry_id>')
def comment(entry_id):
    rows=[r for kind in COMMENT_KINDS for r in entries(kind)]; entry=next((r for r in rows if r['id']==entry_id),None)
    if not entry: abort(404)
    author=is_admin(); mode=comment_mode()
    name=AUTHOR_NAME if author else tidy(request.form.get('name','')); body=tidy(request.form.get('body',''),lines=True)
    def again(problem,code): return show_chapter(rows,entry,dict(name=name,body=body),problem),code
    if mode=='closed' and not author: return again('Comments are closed at the moment.',403)
    if not name or not body: return again('Please fill in both your name and your comment.',400)
    if len(name)>40 or len(body)>2000: return again('Names can be up to 40 characters and comments up to 2,000.',400)
    plain=''.join(c for c in unicodedata.normalize('NFKC',name).casefold() if c.isalnum())
    if not author and (not plain or plain in RESERVED_NAMES): return again('Please choose a different name.',400)
    thanks='Thank you! Your comment is up.'
    # People never see this box. Spam programs fill in everything they find.
    if request.form.get('subject'): flash(thanks,'comment'); return redirect(url_for('chapters',entry_id=entry_id)+'#comments')
    # The address itself is never stored, only a code made from it, and that is gone after a day.
    code=hmac.new(app.secret_key.encode(),visitor().encode(),'sha256').hexdigest()[:32]; now=time.time()
    with db() as con:
        waiting=int(mode=='approve' or bool(LINK.search(name+'\n'+body)))
        if not author:
            con.execute('DELETE FROM comment_attempts WHERE stamp<?',(now-86400,))
            recent=[r['stamp'] for r in con.execute('SELECT stamp FROM comment_attempts WHERE visitor=?',(code,))]
            too_many=len(recent)>=COMMENTS_PER_DAY or sum(s>now-900 for s in recent)>=COMMENTS_PER_15_MINUTES
            if not too_many:
                if con.execute('SELECT COUNT(*) FROM comment_attempts WHERE stamp>?',(now-3600,)).fetchone()[0]>=COMMENTS_PER_HOUR_FROM_EVERYONE: waiting=1
                con.execute('INSERT INTO comment_attempts(visitor,stamp) VALUES (?,?)',(code,now))
        else: too_many=False; waiting=0
        # Pressing the button twice does not post twice.
        if not too_many and not con.execute('SELECT 1 FROM comments WHERE entry_id=? AND name=? AND body=?',(entry_id,name,body)).fetchone():
            con.execute('INSERT INTO comments(entry_id,name,body,author,waiting) VALUES (?,?,?,?,?)',(entry_id,name,body,int(author),waiting))
    if too_many: return again('That is a lot of comments in a short time. Please wait a while and try again.',429)
    flash('Thank you! Your comment will appear once the author has seen it.' if waiting else thanks,'comment')
    return redirect(url_for('chapters',entry_id=entry_id)+'#comments')

@app.get('/lore')
@app.get('/lore/<int:entry_id>')
def lore(entry_id=None):
    rows=entries('lore'); selected=next((r for r in rows if r['id']==entry_id),None)
    if entry_id and not selected: abort(404)
    return render_template('lore.html',page='lore',entries=rows,selected=selected)

@app.get('/map')
def world_map():
    places=json.loads((ROOT/'map_locations.json').read_text())
    with db() as con:
        published={row['title']:row['id'] for row in con.execute("SELECT id,title FROM entries WHERE kind='lore' AND category='Locations' AND published=1")}
    for index,place in enumerate(places):
        place['key']='place-'+str(index)
        place['lore_id']=published.get(place['lore_title'])
    return render_template('map.html',page='map',places=places)

@app.get('/artwork')
def artwork(): return render_template('artwork.html',page='artwork',artworks=entries('artwork'))

@app.get('/artwork/image/<name>')
def artwork_image(name):
    with db() as con:
        row=con.execute("SELECT id FROM entries WHERE image=? AND (published=1 OR ?=1)",(name, int(is_admin()))).fetchone()
    if not row: abort(404)
    return send_from_directory(DATA/'uploads',name)

@app.get('/game')
def game():
    items=sorted(entries('game'),key=lambda r:(r['position'],-r['id']))
    groups=[(name,[r for r in items if r['category']==name]) for name in GAME_CATEGORIES]
    return render_template('game.html',page='game',intro=setting('game_intro',GAME_INTRO),groups=[g for g in groups if g[1]])

@app.get('/game/<any(play,download):action>/<int:entry_id>')
def game_file(action,entry_id):
    with db() as con: row=con.execute("SELECT * FROM entries WHERE id=? AND kind='game' AND file!=''",(entry_id,)).fetchone()
    if not row or not (row['published'] or is_admin()): abort(404)
    if action=='play':
        playable={**AUDIO_TYPES,**VIDEO_TYPES}.get(row['file'].rsplit('.',1)[-1])
        if not playable: abort(404)
        return send_from_directory(GAME_FILES,row['file'],mimetype=playable,conditional=True)
    if not (row['download'] or is_admin()): abort(404)
    return send_from_directory(GAME_FILES,row['file'],mimetype='application/octet-stream',as_attachment=True,download_name=row['file_name'])

@app.route('/admin/login',methods=['GET','POST'])
def login():
    if signin.ENABLED:
        if request.method=='POST': abort(404)
        return render_template('login.html',page='admin')
    if request.method=='POST':
        ip=visitor(); now=time.time()
        with db() as con:
            con.execute('DELETE FROM attempts WHERE stamp<?',(now-900,))
            count=con.execute('SELECT COUNT(*) FROM attempts WHERE ip=?',(ip,)).fetchone()[0]
            if count>=10: abort(429,'Too many attempts. Try again in 15 minutes.')
            con.execute('INSERT INTO attempts VALUES (?,?)',(ip,now))
        if check_password_hash(setting('password'),request.form.get('password','')):
            session.clear(); session['admin']=True; session['auth_version']=hashlib.sha256(setting('password').encode()).hexdigest(); session.permanent=True
            return redirect(url_for('admin'))
        flash('Incorrect password. Please try again.','error')
    return render_template('login.html',page='admin')

@app.get('/admin/login/authentik')
def authentik_start():
    if not signin.ENABLED: abort(404)
    try: return signin.client.authorize_redirect(signin.PUBLIC_URL+url_for('authentik_finish'))
    except Exception:
        app.logger.exception('Authentik could not be reached')
        abort(503,'The sign-in service cannot be reached right now. Please try again in a moment.')

@app.get('/admin/login/authentik/done')
def authentik_finish():
    if not signin.ENABLED: abort(404)
    try: claims=signin.client.authorize_access_token().get('userinfo') or {}
    except Exception:
        app.logger.exception('Authentik sign-in failed')
        session.clear(); abort(400,'Sign-in did not finish. Please start again from the author’s desk.')
    session.clear()
    if not signin.allowed(claims): abort(403,'This account is not allowed to edit the website.')
    session['admin']=True; session['auth_version']=signin.VERSION; session.permanent=True
    return redirect(url_for('admin'))

@app.post('/admin/logout')
@admin_required
def logout(): session.clear(); return redirect(url_for('home'))

@app.get('/admin')
@admin_required
def admin(): return render_template('admin.html',page='admin',rows={k:entries(k,False) for k in ['chapter','lore','artwork','game']},removed=removed_entries(),waiting=waiting_comments())

def waiting_comments():
    with db() as con: return con.execute('SELECT COUNT(*) FROM comments WHERE waiting=1').fetchone()[0]

def removed_entries():
    with db() as con: return con.execute('SELECT id,kind,title,category FROM entries WHERE removed=1 ORDER BY kind,title').fetchall()

@app.post('/admin/<any(remove,restore_entry):action>/<int:entry_id>')
@admin_required
def remove(action,entry_id):
    # Nothing is deleted: a removed entry leaves the site and the lists, and can be brought back as a draft.
    with db() as con:
        cur=con.execute('UPDATE entries SET removed=?,published=0,updated=? WHERE id=?',(int(action=='remove'),secrets.token_hex(16),entry_id))
        if not cur.rowcount: abort(404)
    flash('Removed. You can bring it back from the bottom of this page.' if action=='remove' else 'Brought back as a private draft.')
    return redirect(url_for('admin'))

@app.route('/admin/comments',methods=['GET','POST'])
@admin_required
def all_comments():
    if request.method=='POST':
        mode=request.form.get('mode')
        if mode not in COMMENT_MODES: abort(400,'Choose one of the three options.')
        with db() as con: con.execute('INSERT INTO settings(key,value) VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',('comments',mode))
        flash('Saved: '+COMMENT_MODES[mode]+'.'); return redirect(url_for('all_comments'))
    with db() as con: rows=con.execute('SELECT c.*, e.title FROM comments c JOIN entries e ON e.id=c.entry_id ORDER BY c.waiting DESC, c.id DESC LIMIT 500').fetchall()
    return render_template('comments.html',page='admin',rows=rows,mode=comment_mode(),modes=COMMENT_MODES)

@app.post('/admin/comment/<any(delete,approve):action>/<int:comment_id>')
@admin_required
def change_comment(action,comment_id):
    with db() as con:
        row=con.execute('SELECT entry_id FROM comments WHERE id=?',(comment_id,)).fetchone()
        if not row: abort(404,'That comment is already gone.')
        con.execute('DELETE FROM comments WHERE id=?' if action=='delete' else 'UPDATE comments SET waiting=0 WHERE id=?',(comment_id,))
    done='Comment deleted.' if action=='delete' else 'Comment approved. Readers can see it now.'
    if request.form.get('back')=='chapter': flash(done,'comment'); return redirect(url_for('chapters',entry_id=row['entry_id'])+'#comments')
    flash(done); return redirect(url_for('all_comments'))

@app.route('/admin/edit/<kind>',defaults={'entry_id':None},methods=['GET','POST'])
@app.route('/admin/edit/<kind>/<int:entry_id>',methods=['GET','POST'])
@admin_required
def edit(kind,entry_id):
    if kind not in ['chapter','lore','artwork','game']: abort(404)
    with db() as con: entry=con.execute('SELECT * FROM entries WHERE id=? AND kind=? AND removed=0',(entry_id,kind)).fetchone() if entry_id else None
    if entry_id and not entry: abort(404)
    if request.method=='POST':
        title=request.form.get('title','').strip(); body=request.form.get('body',''); category=request.form.get('category','') if kind in ['lore','game'] else ''
        if not title or len(title)>200 or len(body)>500000: abort(400,'A title (up to 200 characters) and text under 500,000 characters are required.')
        if kind=='lore' and category not in CATEGORIES: abort(400,'Choose a lore category.')
        if kind=='game' and category not in GAME_CATEGORIES: abort(400,'Choose a section of the game page.')
        try: position=int(request.form.get('position',0))
        except ValueError: abort(400,'Order must be a number.')
        image=entry['image'] if entry else ''
        upload=request.files.get('image')
        if kind in ['artwork','lore','game'] and upload and upload.filename:
            try:
                with Image.open(upload.stream) as im:
                    if im.format not in ['PNG','JPEG','WEBP'] or im.width*im.height>40000000: raise ValueError()
                    im.load(); im.thumbnail((2400,2400)); image=secrets.token_hex(16)+'.webp'; im.convert('RGB').save(DATA/'uploads'/image,'WEBP',quality=90)
            except (UnidentifiedImageError, ValueError, OSError, Image.DecompressionBombError): abort(400,'Please upload a valid PNG, JPEG, or WebP image, up to 40 megapixels.')
        file,file_name=(entry['file'],entry['file_name']) if entry else ('','')
        game_upload=request.files.get('file')
        if kind=='game' and game_upload and game_upload.filename: file,file_name=save_game_file(game_upload)
        download=int(kind=='game' and request.form.get('download')=='1')
        published=int(request.form.get('action')=='publish')
        if kind=='artwork' and published and not image: abort(400,'Add an image before publishing artwork.')
        with db() as con:
            if entry:
                con.execute('INSERT INTO revisions(entry_id,snapshot) VALUES (?,?)',(entry_id,json.dumps(dict(entry))))
                cur=con.execute('UPDATE entries SET title=?,category=?,body=?,published=?,position=?,image=?,file=?,file_name=?,download=?,updated=? WHERE id=? AND updated=?',(title,category,body,published,position,image,file,file_name,download,secrets.token_hex(16),entry_id,request.form.get('version','')))
                if not cur.rowcount: abort(409,'This entry changed in another tab. Copy your text, reload, and compare before saving.')
            else:
                cur=con.execute('INSERT INTO entries(kind,title,category,body,published,position,image,file,file_name,download) VALUES (?,?,?,?,?,?,?,?,?,?) RETURNING id',(kind,title,category,body,published,position,image,file,file_name,download)); entry_id=cur.fetchone()[0]
        flash('Published. Readers can now see this entry.' if published else 'Saved privately as a draft. This entry is not visible to readers.')
        return redirect(url_for('edit',kind=kind,entry_id=entry_id))
    with db() as con: history=con.execute('SELECT id, created FROM revisions WHERE entry_id=? ORDER BY id DESC LIMIT 20',(entry_id,)).fetchall()
    return render_template('edit.html',page='admin',game_categories=GAME_CATEGORIES,kind=kind,entry=entry,history=history)

@app.get('/admin/preview/<int:entry_id>')
@admin_required
def preview(entry_id):
    with db() as con: row=con.execute('SELECT * FROM entries WHERE id=?',(entry_id,)).fetchone()
    if not row: abort(404)
    if row['kind']=='chapter': return render_template('chapters.html',page='chapters',chapters=[row],selected=row,preview=True)
    return render_template('preview.html',page='lore',entry=row)

@app.post('/admin/restore/<int:revision_id>')
@admin_required
def restore(revision_id):
    with db() as con:
        revision=con.execute('SELECT * FROM revisions WHERE id=?',(revision_id,)).fetchone()
        if not revision: abort(404)
        old=json.loads(revision['snapshot']); current=con.execute('SELECT * FROM entries WHERE id=?',(revision['entry_id'],)).fetchone()
        con.execute('INSERT INTO revisions(entry_id,snapshot) VALUES (?,?)',(current['id'],json.dumps(dict(current))))
        con.execute('UPDATE entries SET title=?,category=?,body=?,position=?,image=?,file=?,file_name=?,download=?,published=0,updated=? WHERE id=?',(old['title'],old['category'],old['body'],old['position'],old['image'],old.get('file',''),old.get('file_name',''),old.get('download',0),secrets.token_hex(16),current['id']))
    flash('Earlier version restored as a private draft. Review it before publishing.')
    return redirect(url_for('edit',kind=old['kind'],entry_id=old['id']))

@app.route('/admin/settings',methods=['GET','POST'])
@admin_required
def settings():
    if request.method=='POST':
        if request.form.get('action')=='password':
            if signin.ENABLED: abort(404)
            if not check_password_hash(setting('password'),request.form.get('current_password','')): abort(400,'Current password is incorrect.')
            password=request.form.get('new_password','')
            if len(password)<14: abort(400,'Use at least 14 characters for your new password.')
            with db() as con:
                con.execute('UPDATE settings SET value=? WHERE key=?',(generate_password_hash(password),'password'))
            (DATA/'initial-password.txt').unlink(missing_ok=True)
            session.clear(); flash('Password changed. Please sign in again.'); return redirect(url_for('login'))
        key='game_intro' if request.form.get('action')=='game_intro' else 'overview'
        with db() as con: con.execute('INSERT INTO settings(key,value) VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(key,request.form.get(key,'')))
        flash('Game introduction updated.' if key=='game_intro' else 'Homepage overview updated.')
        return redirect(url_for('settings'))
    return render_template('settings.html',page='admin',overview=setting('overview'),game_intro=setting('game_intro',GAME_INTRO))

@app.get('/admin/export')
@admin_required
def export():
    with db() as con:
        payload={'entries':[dict(r) for r in con.execute('SELECT * FROM entries')], 'revisions':[dict(r) for r in con.execute('SELECT * FROM revisions')], 'comments':[dict(r) for r in con.execute('SELECT * FROM comments')], 'overview':setting('overview'), 'game_intro':setting('game_intro',GAME_INTRO)}
    return send_file(io.BytesIO(json.dumps(payload,ensure_ascii=False,indent=2).encode()),mimetype='application/json',as_attachment=True,download_name='fallen-aeons-content.json')

@app.errorhandler(400)
@app.errorhandler(403)
@app.errorhandler(404)
@app.errorhandler(409)
@app.errorhandler(413)
@app.errorhandler(429)
@app.errorhandler(503)
def error(e): return render_template('error.html',page='home',error=e), e.code

if __name__=='__main__':
    from waitress import serve
    print('The Fallen Aeons: http://127.0.0.1:'+os.environ.get('PORT','8765'),flush=True)
    serve(app,host=os.environ.get('FR_HOST','127.0.0.1'),port=int(os.environ.get('PORT','8765')))
