"""Signing in to the author's desk with Authentik (OpenID Connect).

Used only when FR_OIDC_ISSUER is set. The password form is then switched off, and only members
of FR_OIDC_GROUP get in: anyone else with an Authentik account is refused.
"""
import hashlib, os
from pathlib import Path

ISSUER = os.environ.get('FR_OIDC_ISSUER', '')
ENABLED = bool(ISSUER)
GROUP = os.environ.get('FR_OIDC_GROUP', '')
PUBLIC_URL = os.environ.get('FR_PUBLIC_URL', '').rstrip('/')
client = None
VERSION = ''


def setup(app):
    global client, VERSION
    if not ENABLED: return
    needed = ['FR_OIDC_CLIENT_ID', 'FR_OIDC_SECRET_FILE', 'FR_OIDC_GROUP', 'FR_PUBLIC_URL']
    missing = [name for name in needed if not os.environ.get(name)]
    if missing: raise SystemExit('Authentik sign-in is switched on, but these are not set: '+', '.join(missing))
    from authlib.integrations.flask_client import OAuth
    client_id = os.environ['FR_OIDC_CLIENT_ID']
    VERSION = 'authentik:'+hashlib.sha256('|'.join([ISSUER, client_id, GROUP]).encode()).hexdigest()
    client = OAuth(app).register('authentik', client_id=client_id,
        client_secret=Path(os.environ['FR_OIDC_SECRET_FILE']).read_text().strip(),
        server_metadata_url=ISSUER.rstrip('/')+'/.well-known/openid-configuration',
        client_kwargs={'scope': 'openid profile email', 'code_challenge_method': 'S256', 'timeout': 10})


def allowed(claims):
    groups = claims.get('groups')
    return isinstance(groups, list) and GROUP in groups
