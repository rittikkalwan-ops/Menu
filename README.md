# QR Restaurant Menu (black & gold, INR)

Flask + SQLite/Postgres. Public menu at `/`, owner dashboard at `/admin`. Images and logo are stored in the database, so nothing depends on a server's local disk when using Postgres.

## Run locally (2 minutes)
```bash
pip install -r requirements.txt
DEV=1 ADMIN_PASSWORD='choose-a-long-password' python app.py     # Windows PowerShell: $env:DEV=1; $env:ADMIN_PASSWORD='...'; python app.py
```
Public menu: http://127.0.0.1:5000/  · Owner: http://127.0.0.1:5000/admin (username `owner`).
Run the automated tests: `python test_app.py` (needs `opencv-python` only to verify QR decoding).

## Environment variables
| Name | Required | Purpose |
|---|---|---|
| `ADMIN_PASSWORD` (or `ADMIN_PASSWORD_HASH` from `make_hash.py`) | yes | Owner password, min 10 chars. No default exists; without it, login is disabled. |
| `ADMIN_USERNAME` | no | Default `owner` |
| `SECRET_KEY` | yes in production | Long random string; signs login cookies |
| `DATABASE_URL` | for Postgres | Neon/Postgres URL. If unset, SQLite file `data/menu.db` is used |
| `PUBLIC_URL` | recommended | Exact public address encoded in the QR, e.g. `https://menu.myrestaurant.in` |
| `SEED_SAMPLE` | no | `0` = start with an empty menu instead of sample dishes |
| `DEV` | local only | `1` allows http cookies. Never set on the live site |

## Deploy option A: Render (web) + Neon (database), both free
1. Push this folder to a GitHub repo.
2. neon.com → create a free project → copy the connection string (`postgresql://…?sslmode=require`).
3. render.com → New → Blueprint (uses `render.yaml`) or New Web Service (Python; build `pip install -r requirements.txt`; start `gunicorn app:app --workers 1 --threads 4 --bind 0.0.0.0:$PORT`; plan Free).
4. Set env vars: `DATABASE_URL`, `ADMIN_PASSWORD`, `PUBLIC_URL` (your final https address), keep the generated `SECRET_KEY`.
5. Open `https://YOUR-SITE/admin`, sign in, then **QR code** tab → download PNG.
6. Cold starts: Render's free web service sleeps after 15 min idle and takes about a minute to wake. Add a free uptime monitor (UptimeRobot / cron-job.org) hitting `https://YOUR-SITE/healthz` every 10 minutes. That endpoint does not touch the database, so Neon can still sleep.
   Do **not** use Render's own free Postgres: it expires.

## Deploy option B: PythonAnywhere free account (SQLite on persistent disk)
1. Create a free account → Web → Add a new web app → Flask (Python 3.12) → upload this folder to `/home/YOU/menuapp` (Files tab or `git clone`).
2. Bash console: `pip3 install --user reportlab` (Flask and Pillow are preinstalled).
3. Edit the WSGI file:
```python
import os, sys
sys.path.insert(0, "/home/YOU/menuapp")
os.environ["ADMIN_PASSWORD"] = "your-long-password"
os.environ["SECRET_KEY"] = "paste-64-random-characters"
os.environ["PUBLIC_URL"] = "https://YOU.pythonanywhere.com"
from app import app as application
```
4. Reload the web app, then use `/admin`. No sleeping, but **free web apps expire unless you click the extend button** on the Web tab (about monthly for new accounts). Expiry takes the menu offline until extended.

## Owner guide
- **Menu tab:** add/rename/reorder/delete categories; per dish: photo, description, price (whole rupees), optional offer price (shown struck-through with an OFFER badge), veg/non-veg, and the Available switch (sold-out dishes stay visible, greyed).
- **Offers tab:** banners shown at the top of the public menu; hide/show without deleting.
- **Restaurant tab:** name, tagline, logo.
- **QR code tab:** download PNG for printing or SVG for signage. Download it from the **live https address**, never from localhost.
- Change password: change the env var and restart. Delete the sample dishes before launch, or deploy with `SEED_SAMPLE=0`.

## Limitations (please read)
- **QR permanence** = permanence of the web address. Editing the menu never changes the QR. A `*.onrender.com` / `*.pythonanywhere.com` address lasts as long as that free account/service exists. For a code you print on tables for years, buy a domain (roughly ₹700–1,000/yr), point it at the host, set `PUBLIC_URL`, then download the QR.
- Free tiers change and have limits (sleep/cold start, monthly expiry, database size/compute). Check current terms before relying on them for a busy restaurant; a ~$7/month always-on Render instance removes the cold start.
- Single owner account, no password-reset flow (it's an env var). Prices are whole rupees (no paise). Dishes list in creation order; categories are reorderable.
- Login throttling is per server process (hence one gunicorn worker). Uploaded images are converted to WEBP, max 8 MB upload.
- **Backups:** Neon/SQLite files are not backed up by this app. Periodically export your DB (`pg_dump` for Neon, or download `data/menu.db`).
- Postgres mode could not be run in the build sandbox (no network); SQLite mode is what the tests exercised. See notes in the reply.
- The public menu shows prices only; there's no ordering/payment.
