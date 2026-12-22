import io, json, os, re, sys, tempfile, unittest
from pathlib import Path
scratch=tempfile.TemporaryDirectory();os.environ['FR_DATA']=scratch.name
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from app import app, db, DATA, render_markdown
from PIL import Image

class SiteTests(unittest.TestCase):
    def setUp(self):
        self.client=app.test_client()
        with db() as con:
            con.execute('DELETE FROM entries');con.execute('DELETE FROM revisions');con.execute('DELETE FROM attempts')
    def csrf(self):
        with self.client.session_transaction() as s: return s['csrf']
    def login(self):
        self.client.get('/admin/login')
        return self.client.post('/admin/login',data={'csrf':self.csrf(),'password':(DATA/'initial-password.txt').read_text().strip()})
    def create(self,kind='lore',action='draft',body='Private future story'):
        self.client.get('/admin/edit/'+kind)
        return self.client.post('/admin/edit/'+kind,data={'csrf':self.csrf(),'title':'Test entry','category':'Characters','body':body,'position':'0','action':action})
    def test_public_routes_and_auth(self):
        for route in ['/','/home','/lore','/artwork','/map','/game','/chapters','/admin/login']: self.assertEqual(self.client.get(route).status_code,200,route)
        for route in ['/admin','/admin/export','/admin/settings','/admin/preview/1']: self.assertEqual(self.client.get(route).status_code,302)
        self.assertEqual(self.client.post('/admin/edit/lore',data={'title':'forged'}).status_code,400)
    def test_draft_publish_restore_and_conflict(self):
        self.assertEqual(self.login().status_code,302)
        self.assertEqual(self.create().status_code,302)
        with db() as con: row=dict(con.execute('SELECT * FROM entries').fetchone())
        anon=app.test_client();self.assertEqual(anon.get('/lore/'+str(row['id'])).status_code,404)
        self.client.get('/admin/edit/lore/'+str(row['id']))
        data={'csrf':self.csrf(),'title':'Test entry','category':'Characters','body':'Published story','position':'0','action':'publish','version':row['updated']}
        self.assertEqual(self.client.post('/admin/edit/lore/'+str(row['id']),data=data).status_code,302)
        self.assertIn(b'Published story',anon.get('/lore/'+str(row['id'])).data)
        self.assertEqual(self.client.post('/admin/edit/lore/'+str(row['id']),data=data).status_code,409)
        with db() as con: rev=con.execute('SELECT id FROM revisions').fetchone()[0]
        self.assertEqual(self.client.post('/admin/restore/'+str(rev),data={'csrf':self.csrf()}).status_code,302)
        self.assertEqual(anon.get('/lore/'+str(row['id'])).status_code,404)
        with db() as con: self.assertEqual(con.execute('SELECT body FROM entries').fetchone()[0],'Private future story')
    def test_upload_validation_and_private_images(self):
        self.login();self.client.get('/admin/edit/artwork')
        data={'csrf':self.csrf(),'title':'Painting','body':'Caption','position':'0','action':'draft','image':(io.BytesIO(b'<svg onload="evil()"></svg>'),'bad.svg')}
        self.assertEqual(self.client.post('/admin/edit/artwork',data=data).status_code,400)
        content=io.BytesIO();Image.new('RGB',(20,20)).save(content,format='PNG');content.seek(0)
        data['image']=(content,'valid.png')
        self.assertEqual(self.client.post('/admin/edit/artwork',data=data).status_code,302)
        with db() as con: name=con.execute('SELECT image FROM entries').fetchone()[0]
        self.assertEqual(app.test_client().get('/artwork/image/'+name).status_code,404)
        response=self.client.get('/artwork/image/'+name)
        self.assertEqual(response.status_code,200); response.close()
    def test_render_safety_and_wikilinks(self):
        rendered=str(render_markdown('<script>alert(1)</script> [bad](javascript:alert(1)) ![bad](https://tracker.invalid/a)\n\n[[The Foundry/Forsaken Realms/Characters/Kaela Thorne]]'))
        self.assertNotIn('<script',rendered);self.assertNotIn('href="javascript',rendered);self.assertNotIn('<img',rendered);self.assertIn('Kaela Thorne',rendered)
    def test_map_links_only_published_locations(self):
        with db() as con:
            con.execute("INSERT INTO entries(kind,title,category,body,published) VALUES ('lore','Eldoria','Locations','SECRET LOCATION TEXT',0)")
            entry_id=con.execute('SELECT id FROM entries').fetchone()[0]
        page=self.client.get('/map')
        self.assertEqual(page.status_code,200)
        self.assertNotIn(b'SECRET LOCATION TEXT',page.data)
        self.assertNotIn(('/lore/'+str(entry_id)+'"').encode(),page.data)
        with db() as con: con.execute('UPDATE entries SET published=1 WHERE id=?',(entry_id,))
        self.assertIn(('/lore/'+str(entry_id)+'"').encode(),self.client.get('/map').data)

    def test_game_page_sounds_and_downloads(self):
        self.login();self.client.get('/admin/edit/game')
        def post(name,content,action='publish',**extra):
            return self.client.post('/admin/edit/game',data={'csrf':self.csrf(),'title':'Gate theme','category':'Music & sound','body':'First sketch','position':'0','action':action,'file':(io.BytesIO(content),name),**extra})
        wav=b'RIFF\x24\x00\x00\x00WAVEfmt '+b'\x00'*40
        self.assertEqual(post('page.html',b'<script>').status_code,400)
        self.assertEqual(post('fake.mp3',b'<script>alert(1)</script>').status_code,400)
        self.assertEqual(post('theme.wav',wav,action='draft').status_code,302)
        anon=app.test_client()
        def newest():
            with db() as con: return con.execute('SELECT * FROM entries ORDER BY id DESC').fetchone()
        row=newest();self.assertEqual(anon.get(f'/game/play/{row["id"]}').status_code,404)
        self.assertNotIn(b'Gate theme',anon.get('/game').data)
        self.assertEqual(post('theme.wav',wav).status_code,302);row=newest()
        page=anon.get('/game').data;self.assertIn(b'Gate theme',page);self.assertNotIn(b'/game/download/',page)
        heard=anon.get(f'/game/play/{row["id"]}');self.assertEqual(heard.data,wav);self.assertEqual(heard.mimetype,'audio/wav');heard.close()
        self.assertEqual(anon.get(f'/game/download/{row["id"]}').status_code,404)
        self.assertEqual(post('my theme.wav',wav,download='1').status_code,302);row=newest()
        got=anon.get(f'/game/download/{row["id"]}');self.assertEqual(got.status_code,200);self.assertIn('attachment',got.headers['Content-Disposition']);self.assertIn('my theme.wav',got.headers['Content-Disposition']);got.close()
    def test_large_uploads_only_for_the_signed_in_author(self):
        big=b'PK\x03\x04'+b'\x00'*(17*1024*1024)
        self.client.get('/admin/login')
        data=lambda:{'csrf':self.csrf(),'title':'Pack','category':'3D models & assets','position':'0','action':'draft','file':(io.BytesIO(big),'pack.zip')}
        self.assertEqual(self.client.post('/admin/edit/game',data=data()).status_code,413)
        self.login();self.client.get('/admin/edit/game')
        self.assertEqual(self.client.post('/admin/edit/game',data=data()).status_code,302)
    def test_remove_and_bring_back(self):
        self.login();self.create(action='publish')
        with db() as con: entry_id=con.execute('SELECT id FROM entries').fetchone()[0]
        anon=app.test_client();self.assertEqual(anon.get(f'/lore/{entry_id}').status_code,200)
        self.assertEqual(anon.post(f'/admin/remove/{entry_id}').status_code,400)
        self.assertEqual(self.client.post(f'/admin/remove/{entry_id}',data={'csrf':self.csrf()}).status_code,302)
        self.assertEqual(anon.get(f'/lore/{entry_id}').status_code,404);self.assertEqual(self.client.get(f'/admin/edit/lore/{entry_id}').status_code,404)
        self.assertIn(b'Removed entries (1)',self.client.get('/admin').data)
        self.client.post(f'/admin/restore_entry/{entry_id}',data={'csrf':self.csrf()})
        self.assertEqual(anon.get(f'/lore/{entry_id}').status_code,404);self.assertEqual(self.client.get(f'/admin/edit/lore/{entry_id}').status_code,200)
    def test_asset_rules_are_shown(self):
        page=app.test_client().get('/game').data; self.assertIn(b'Using my assets',page); self.assertIn(b'Give credit.',page)
    def test_game_introduction_can_be_edited(self):
        self.login();self.client.get('/admin/settings')
        self.assertEqual(self.client.post('/admin/settings',data={'csrf':self.csrf(),'action':'game_intro','game_intro':'A new introduction'}).status_code,302)
        self.assertIn(b'A new introduction',self.client.get('/game').data)
        with db() as con: con.execute("DELETE FROM settings WHERE key='game_intro'")

    def test_password_change_invalidates_old_sessions(self):
        self.login()
        cookie=self.client.get_cookie('session')
        stale=app.test_client();stale.set_cookie('session',cookie.value)
        self.client.get('/admin/settings')
        old=(DATA/'initial-password.txt').read_text().strip()
        new='A strong test password 482!'
        result=self.client.post('/admin/settings',data={'csrf':self.csrf(),'action':'password','current_password':old,'new_password':new})
        self.assertEqual(result.status_code,302)
        self.assertEqual(stale.get('/admin').status_code,302)
        self.assertFalse((DATA/'initial-password.txt').exists())
        # Restore the isolated test account for the remaining tests.
        from werkzeug.security import generate_password_hash
        with db() as con: con.execute("UPDATE settings SET value=? WHERE key='password'",(generate_password_hash(old),))
        (DATA/'initial-password.txt').write_text(old)

    def test_throttle_and_export(self):
        self.client.get('/admin/login')
        for _ in range(10): self.client.post('/admin/login',data={'csrf':self.csrf(),'password':'wrong'})
        self.assertEqual(self.client.post('/admin/login',data={'csrf':self.csrf(),'password':'wrong'}).status_code,429)
        with db() as con: con.execute('DELETE FROM attempts')
        self.login();self.create()
        export=self.client.get('/admin/export');self.assertEqual(export.status_code,200)
        self.assertNotIn('password',json.loads(export.data));self.assertEqual(len(json.loads(export.data)['entries']),1)

if __name__=='__main__':unittest.main()
