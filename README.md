# The Fallen Aeons website

The website for *The Fallen Aeons: Myrath*, the book, and the game of the same name (called *Embers of Myrath* until 22 December 2026). It was called Forsaken Realms until December 2026; the web address, email and server folder names still use the old name.

Live at <https://forsakenrealmshq.com>. A Flask website with a private author editor, running in a container behind NGINX.

## Made with AI

This website was built with AI. The story, the world of Myrath and the creative direction are Ariella's (Aritheia's); the code was written by AI coding assistants (OpenAI Codex and Anthropic's Claude Code), and the artwork was generated with AI image tools from her ideas.

The story text and lore are not in this repository: they live in the local `data/` folder, which is never committed.

## Open locally

Run `./start.sh` in this directory, then visit <http://127.0.0.1:8765>. Stop with Ctrl+C. If port 8765 is occupied, run `PORT=8766 ./start.sh` and use that port instead.

The author editor is at <http://127.0.0.1:8765/admin>. Your generated initial password is in `data/initial-password.txt`. Open that local file, sign in, then use **Page introductions & password** to set your own password. Changing it removes the initial-password file. No password is committed to Git.

## Everyday writing

1. Open **Author’s desk** and sign in.
2. Choose an existing entry or **Add chapter**, **Add lore**, **Add artwork**, or **Add to game page**.
3. Enter a title and your writing. For lore, choose a category. Display order uses smaller numbers first.
4. **Save as private draft** keeps the entry private. If it was already published, this also removes it from public view.
5. **Preview saved entry** opens your last saved text. Save before previewing; unsaved changes are not included.
6. **Publish for readers** makes the entry visible immediately. For published entries, the button reads **Update published entry**.

Use blank lines between paragraphs, `# Heading`, `## Subheading`, `*italic*`, and `**bold**`. Chapter headings belong in the text itself: begin a new chapter with `# Chapter Two`, for example. Obsidian `[[links]]` resolve to published lore entries when available; unpublished targets display as plain names. Frontmatter is preserved in the editor but hidden from readers.

Earlier versions can be restored from the editor. Restore makes the entry a private draft; review and publish it again when ready. Changes to published entries are live on the next page load. There is no automatic synchronisation with Obsidian: website edits affect the website copy only.

**Remove this entry** (bottom of an entry's edit page) takes it off the site and out of the lists without deleting it. **Removed entries** at the bottom of the author's desk brings it back as a private draft.

Artwork supports PNG, JPEG, and WebP uploads up to 15 MB / 40 megapixels. Images are stored as web-sized WebP copies; keep your original art separately. The gallery includes the AI-generated artwork disclaimer.

## Continue where you left off

The reader's place in each chapter is kept in their own browser (`static/bookmark.js`). Nothing is sent to the website, there are no accounts, and it does not follow them to another device. Home shows a **Continue** button, and an opened chapter returns to the saved place. Private previews are not remembered.

## Game page

The rules for using downloaded assets (credit, no selling) are at the bottom of the page, in `templates/game.html`.

`/game` is about the game. **Add to game page** in the author editor puts an item under Devlog, Screenshots, Art, 3D models & assets, Animations, or Music & sound. Sections stay hidden until they have a published item. An item can have a picture and a sound, animation or file (up to 100 MB). Sounds and mp4/webm animations play on the page; a download button only appears when **Let visitors download this file** is ticked. The introduction is edited under **Page introductions & password**. The background is `static/images/game.webp`.

## Content and design

- The story, lore and uploaded artwork live in the private `data/` folder or the database, not in this repository. `import_vault.py` was the one-time first import and refuses to run if entries already exist.
- `design/` holds the original page designs and early screenshots, from when the site was called Forsaken Realms. The website does not use them. The backgrounds it does use are in `static/images/`. `design/originals/` keeps the full-size originals of pictures that were turned into WebP.
- Character facts on lore pages come from the note metadata. Empty template headings are hidden in the public view without changing the saved notes.
- Lore keeps its line breaks and lists the way Obsidian shows them, so short notes do not run together.
- Cinzel and Literata are served locally, including their font licences. Browsers make no external font requests.
- On desktop, chapters paginate over the book image. Narrow screens default to continuous reading for legibility; the reader can switch to the two-page book. Very narrow book views scroll horizontally. Font size controls and keyboard left/right navigation are available. **Full view** hides everything except the story; Esc or **Exit full view** brings the page back.
- Readers can comment under each chapter with just a name. Comments show straight away, except ones with links, which wait for the author. **Reader comments** on the author's desk lists them all, and can switch to approving every comment first or closing them. Comments are plain text, limited per visitor, and no address is stored: only a keyed code that is deleted within about a day, when the next comment arrives.

## Backups

**Export writing & revisions** downloads a JSON copy of writing, history, and the homepage overview. It does not include images or account settings and is not a complete backup.

**On Postgres** this script does not apply: use `pg_dump` for the database and copy the data and game folders as well.

For a complete backup of the local version, choose a destination outside the live `data/` directory and run:

```bash
.venv/bin/python backup.py /path/to/private/backups
```

The timestamped folder includes a SQLite backup plus uploads and account secrets. Keep it private. For a full snapshot during active image uploads, pause editing while taking it. To restore, stop the website, preserve its current `data` folder, replace it with the chosen backup folder, keep ownership and private permissions correct, and start the website. Restore instructions have not been exercised on your production server.

## Server deployment

### In a container

`Dockerfile` builds the program only: no writing, pictures or passwords go into it. `deploy/compose.example.yml` shows how to run it with a read-only system, no published ports, and passwords read from files.

- `/data` and `/game` must belong to user `10001`.
- Build and start it, then copy the writing once with `move_to_postgres.py` and copy the `uploads` folder into `/data`.
- In NGINX, use the location block from `deploy/nginx.conf.example` with the container's name in place of `127.0.0.1`.

To update: get the new code, rebuild, and start it again. The writing is not touched.

### Without a container

This website uses Python 3.11+ with Flask and Waitress. Writing is stored in Postgres when `FR_DB_HOST` is set, otherwise in a local SQLite file. NGINX proxies requests to Waitress on loopback. NGINX alone cannot save editor changes.

1. Choose a hostname, HTTPS configuration, installation path, and dedicated service account on your server.
2. Copy the source, templates, static assets, and the populated `data/` directory securely. Copying only Git-tracked files will omit your private content and account. Do not copy the local `.venv`; recreate it on the server.
3. Create the server virtual environment and install dependencies:

   ```bash
   python3 -m venv .venv
   .venv/bin/pip install -r requirements.txt
   ```

4. Adapt `deploy/forsaken-realms.service.example` to the chosen paths and service account. The example uses `/opt/forsaken-realms` for code and `/var/lib/forsaken-realms` for private data. Give that account ownership of the private data directory. Set `FR_HTTPS=1` when the public site uses HTTPS so authentication cookies are HTTPS-only.
5. Merge the location block from `deploy/nginx.conf.example` into the correct HTTPS virtual host. **Do not set the repository or data folder as a public document root.** The application serves only approved static files and published artwork.
6. Validate the NGINX configuration before reloading and test the public pages, login, draft isolation, edits, and uploads through the real hostname.

The app ignores forwarded client addresses unless `FR_BEHIND_PROXY=1` is set, which the container does. With it on, the app reads the visitor's address from NGINX's `X-Real-IP` header for the login throttle (10 attempts per 15 minutes) and the comment limits, so only turn it on when NGINX is the only way in. Sessions expire after two hours. Changing the password invalidates existing author sessions.

### Settings for the live site

| Setting | What it is |
|---|---|
| `FR_HOST`, `PORT` | Address to listen on. Default `127.0.0.1:8765`; a container needs `0.0.0.0` |
| `FR_HTTPS=1` | Sign-in cookies only over HTTPS |
| `FR_BEHIND_PROXY=1` | Trust `X-Real-IP` from NGINX to tell visitors apart |
| `FR_DATA` | Private folder for uploaded pictures and the session key |
| `FR_GAME_FILES` | Folder for game sounds, animations and models. Default: `uploads` inside `FR_DATA` |
| `FR_DB_HOST`, `FR_DB_PORT`, `FR_DB_NAME`, `FR_DB_USER` | Postgres. Name and user default to `forsaken_realms` |
| `FR_DB_PASSWORD_FILE` | File holding the database password |
| `FR_OIDC_ISSUER` | Authentik address for this site's provider, e.g. `https://auth.example/application/o/<slug>/`. Setting it switches the password form off |
| `FR_OIDC_CLIENT_ID`, `FR_OIDC_SECRET_FILE` | From the Authentik provider |
| `FR_OIDC_GROUP` | Authentik group allowed to edit. Everyone else is refused |
| `FR_PUBLIC_URL` | The site's public address. Authentik's redirect URI is this plus `/admin/login/authentik/done` |

To move the writing into the empty Postgres database, set the `FR_DB_*` settings and run `.venv/bin/python move_to_postgres.py /path/to/data`. It refuses to run if Postgres already has entries, and checks every row it copied. Copy `uploads` separately.

Signing out ends the website session only, not the Authentik one. Removing someone from the group takes effect when their website session ends (at most two hours without use).

## Checks

```bash
.venv/bin/python tests/test_site.py
.venv/bin/python tests/test_signin.py
```

Tests use an isolated temporary database and cover authentication, CSRF protection, private drafts, publish/restore, stale edit conflicts, upload validation, private images, HTML sanitisation, login throttling, and export. Browser checks verify reader pagination and navigation separately.

## Interactive map and community links

**World map** opens `/map`, also linked from the homepage, lore sidebar, and map artwork. The map supports drag, scroll-wheel zoom, touch pinch handling, zoom buttons, a fit/reset button, and a location selector. Focus the map and use arrow keys to pan, +/- to zoom, and 0 to reset. Fifteen markers are placed on named locations visible in the supplied map.

Location notes remain private. To activate a marker's **Read location lore** link, publish its existing Locations entry in the author editor. On the next map load, the link appears automatically. Saving that entry as a private draft removes the link again. Marker definitions and their matching lore titles are in `map_locations.json`; retain the matching entry title when updating its text. Marker editing and replacement of the map image are currently file-based, not part of the browser editor.

Royal Road, Discord, and the contact address are linked from the homepage and footer. The email link opens the visitor's email application.
