"""Authentik sign-in, tested against a small pretend Authentik on this PC."""
import base64, hashlib, json, os, sys, tempfile, threading, time, unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from joserfc import jwt
from joserfc.jwk import RSAKey

key = RSAKey.generate_key(2048, {'kid': 'test'}); state = {'groups': ['website-authors'], 'nonce': None, 'challenge': None, 'audience': 'website'}
class Pretend(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def send(self, data):
        body = json.dumps(data).encode(); self.send_response(200); self.send_header('Content-Type', 'application/json'); self.send_header('Content-Length', str(len(body))); self.end_headers(); self.wfile.write(body)
    def do_GET(self):
        if self.path.endswith('openid-configuration'): self.send({'issuer': ISSUER, 'authorization_endpoint': ISSUER+'authorize', 'token_endpoint': ISSUER+'token', 'jwks_uri': ISSUER+'jwks', 'id_token_signing_alg_values_supported': ['RS256']})
        else: self.send({'keys': [key.as_dict(private=False)]})
    def do_POST(self):
        form = parse_qs(self.rfile.read(int(self.headers['Content-Length'])).decode())
        proof = base64.urlsafe_b64encode(hashlib.sha256(form['code_verifier'][0].encode()).digest()).rstrip(b'=').decode()
        assert proof == state['challenge']
        now = int(time.time())
        claims = {'iss': ISSUER, 'aud': state['audience'], 'sub': '1', 'iat': now, 'exp': now+300, 'nonce': state['nonce'], 'groups': state['groups']}
        self.send({'access_token': 'x', 'token_type': 'Bearer', 'id_token': jwt.encode({'alg': 'RS256', 'kid': 'test'}, claims, key)})
server = HTTPServer(('127.0.0.1', 0), Pretend); threading.Thread(target=server.serve_forever, daemon=True).start()
ISSUER = f'http://127.0.0.1:{server.server_port}/application/o/website/'
scratch = tempfile.TemporaryDirectory(); (Path(scratch.name)/'oidc').write_text('pretend-secret')
os.environ.update(FR_DATA=scratch.name, FR_OIDC_ISSUER=ISSUER, FR_OIDC_CLIENT_ID='website', FR_OIDC_SECRET_FILE=scratch.name+'/oidc', FR_OIDC_GROUP='website-authors', FR_PUBLIC_URL='https://story.example')
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import app
app.logger.disabled = True

class SignIn(unittest.TestCase):
    def go(self, groups=['website-authors'], audience='website', change_state=False, change_nonce=False):
        client = app.test_client(); sent = client.get('/admin/login/authentik'); self.assertEqual(sent.status_code, 302)
        asked = {k: v[0] for k, v in parse_qs(urlparse(sent.location).query).items()}
        self.assertEqual(asked['redirect_uri'], 'https://story.example/admin/login/authentik/done'); self.assertEqual(asked['code_challenge_method'], 'S256')
        state.update(groups=groups, audience=audience, nonce='other' if change_nonce else asked['nonce'], challenge=asked['code_challenge'])
        return client, client.get('/admin/login/authentik/done?code=abc&state='+('forged' if change_state else asked['state']))
    def test_author_gets_in(self):
        client, done = self.go(); self.assertEqual(done.status_code, 302); self.assertEqual(client.get('/admin').status_code, 200)
        self.assertNotIn(b'Change password', client.get('/admin/settings').data)
    def test_everyone_else_is_refused(self):
        for groups in [[], ['family'], None, 'website-authors']:
            client, done = self.go(groups=groups); self.assertEqual(done.status_code, 403); self.assertEqual(client.get('/admin').status_code, 302)
    def test_forged_sign_ins_are_refused(self):
        for trick in [{'change_state': True}, {'change_nonce': True}, {'audience': 'another-app'}]:
            client, done = self.go(**trick); self.assertEqual(done.status_code, 400, trick); self.assertEqual(client.get('/admin').status_code, 302)
    def test_password_form_is_off(self):
        client = app.test_client(); page = client.get('/admin/login').data; self.assertIn(b'Sign in with Authentik', page); self.assertNotIn(b'type="password"', page)
        with client.session_transaction() as s: token = s['csrf']
        password = (Path(scratch.name)/'initial-password.txt').read_text().strip()
        self.assertEqual(client.post('/admin/login', data={'csrf': token, 'password': password}).status_code, 404)

if __name__ == '__main__': unittest.main()
