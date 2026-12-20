import os, io, time, secrets, sqlite3, hmac
from functools import wraps
from flask import Flask, request, jsonify, session, g, render_template, Response
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.middleware.proxy_fix import ProxyFix
from PIL import Image, ImageOps
import qr as qrlib

BASE = os.path.dirname(os.path.abspath(__file__))
DEV = os.environ.get("DEV") == "1"
DB_URL = os.environ.get("DATABASE_URL", "")
PG = DB_URL.startswith(("postgres://", "postgresql://"))
SQLITE_PATH = os.environ.get("SQLITE_PATH", os.path.join(BASE, "data", "menu.db"))

app = Flask(__name__)
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
if not os.environ.get("SECRET_KEY") and not DEV:
    print("WARNING: SECRET_KEY not set; sessions will reset on every restart.")
app.config.update(
    SECRET_KEY=os.environ.get("SECRET_KEY") or secrets.token_hex(32),
    MAX_CONTENT_LENGTH=8 * 1024 * 1024,
    SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=not DEV, PERMANENT_SESSION_LIFETIME=12 * 3600)

# ---- owner credentials (env only; no default password, no signup route) ----
ADMIN_USER = os.environ.get("ADMIN_USERNAME", "owner")
_HASH = os.environ.get("ADMIN_PASSWORD_HASH")
if not _HASH and os.environ.get("ADMIN_PASSWORD"):
    if len(os.environ["ADMIN_PASSWORD"]) < 10:
        raise SystemExit("ADMIN_PASSWORD must be at least 10 characters")
    _HASH = generate_password_hash(os.environ["ADMIN_PASSWORD"])
FAILS = {}  # ip -> [timestamps]  (per-process login throttle)


class ApiError(Exception):
    def __init__(self, msg, code=400): self.msg, self.code = msg, code


@app.errorhandler(ApiError)
def _api_err(e): return jsonify(error=e.msg), e.code


@app.errorhandler(413)
def _too_big(e): return jsonify(error="File too large (max 8 MB)"), 413


# ---- database (SQLite locally / Postgres via DATABASE_URL) ----
def db():
    if "db" not in g:
        if PG:
            import psycopg
            from psycopg.rows import dict_row
            g.db = psycopg.connect(DB_URL, row_factory=dict_row)
        else:
            os.makedirs(os.path.dirname(SQLITE_PATH), exist_ok=True)
            g.db = sqlite3.connect(SQLITE_PATH)
            g.db.row_factory = sqlite3.Row
            g.db.execute("PRAGMA foreign_keys=ON")
    return g.db


def run(sql, args=(), one=False, many=False):
    cur = db().execute(sql.replace("?", "%s") if PG else sql, args)
    if one:
        r = cur.fetchone(); return dict(r) if r else None
    if many:
        return [dict(r) for r in cur.fetchall()]


@app.after_request
def _finish(resp):
    if "db" in g and resp.status_code < 400:
        g.db.commit()
    resp.headers.update({
        "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
        "Referrer-Policy": "same-origin",
        "Content-Security-Policy": "default-src 'self'; img-src 'self' data: blob:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"})
    if not DEV: resp.headers["Strict-Transport-Security"] = "max-age=31536000"
    if request.path.startswith("/api/admin"): resp.headers["Cache-Control"] = "no-store"
    return resp


@app.teardown_appcontext
def _close(e):
    d = g.pop("db", None)
    if d is not None: d.close()


def init_db():
    pk = "SERIAL PRIMARY KEY" if PG else "INTEGER PRIMARY KEY AUTOINCREMENT"
    blob = "BYTEA" if PG else "BLOB"
    for ddl in [
        "CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY, v TEXT)",
        f"CREATE TABLE IF NOT EXISTS images(id {pk}, mime TEXT NOT NULL, data {blob} NOT NULL)",
        f"CREATE TABLE IF NOT EXISTS categories(id {pk}, name TEXT NOT NULL, sort INTEGER NOT NULL DEFAULT 0)",
        f"CREATE TABLE IF NOT EXISTS dishes(id {pk}, category_id INTEGER NOT NULL REFERENCES categories(id) ON DELETE CASCADE,"
        " name TEXT NOT NULL, description TEXT NOT NULL DEFAULT '', price INTEGER NOT NULL, offer_price INTEGER,"
        " veg INTEGER NOT NULL DEFAULT 1, available INTEGER NOT NULL DEFAULT 1, image_id INTEGER)",
        f"CREATE TABLE IF NOT EXISTS offers(id {pk}, title TEXT NOT NULL, details TEXT NOT NULL DEFAULT '', active INTEGER NOT NULL DEFAULT 1)"]:
        run(ddl)
    if os.environ.get("SEED_SAMPLE") != "0" and not run("SELECT v FROM settings WHERE k='seeded'", one=True):
        seed()
    db().commit()


def seed():
    run("INSERT INTO settings(k,v) VALUES('name','Royal Spice Darbar'),('tagline','Authentic Indian flavours, served royal'),('seeded','1')")
    menu = {
        "Starters": [("Paneer Tikka", "Char-grilled cottage cheese marinated in yoghurt and spices", 289, 1, None, 1),
                     ("Hara Bhara Kebab", "Spinach and green pea patties, pan-seared golden", 249, 1, None, 1),
                     ("Chicken 65", "Spicy, crisp South Indian fried chicken with curry leaves", 299, 0, None, 1),
                     ("Amritsari Fish Fry", "Ajwain-spiced batter-fried fish with mint chutney", 369, 0, None, 1)],
        "Main Course": [("Butter Chicken", "Tandoori chicken in a velvety tomato-butter gravy", 399, 0, 349, 1),
                        ("Dal Makhani", "Black lentils slow-cooked overnight with cream and butter", 289, 1, None, 1),
                        ("Palak Paneer", "Cottage cheese cubes in a smooth spinach gravy", 319, 1, None, 1),
                        ("Mutton Rogan Josh", "Kashmiri-style slow-braised mutton in aromatic gravy", 489, 0, None, 0)],
        "Biryani & Rice": [("Hyderabadi Chicken Biryani", "Dum-cooked basmati layered with spiced chicken, served with raita", 379, 0, None, 1),
                           ("Veg Dum Biryani", "Seasonal vegetables and saffron basmati, sealed and slow-cooked", 299, 1, None, 1),
                           ("Jeera Rice", "Basmati tempered with cumin and ghee", 169, 1, None, 1)],
        "Breads": [("Butter Naan", "Soft tandoor-baked bread brushed with butter", 59, 1, None, 1),
                   ("Garlic Naan", "Naan topped with roasted garlic and coriander", 79, 1, None, 1),
                   ("Tandoori Roti", "Whole-wheat bread from the clay oven", 35, 1, None, 1)],
        "Desserts": [("Gulab Jamun", "Warm milk dumplings in cardamom-rose syrup (2 pcs)", 129, 1, None, 1),
                     ("Gajar Halwa", "Slow-cooked carrot pudding with nuts and khoya", 149, 1, None, 1),
                     ("Rasmalai", "Soft paneer discs in saffron-pistachio milk", 159, 1, None, 1)],
        "Beverages": [("Masala Chai", "Assam tea simmered with ginger and cardamom", 59, 1, None, 1),
                      ("Sweet Lassi", "Thick chilled yoghurt drink", 99, 1, None, 1),
                      ("Mango Lassi", "Alphonso mango blended with yoghurt", 119, 1, None, 1),
                      ("Fresh Lime Soda", "Sweet, salted or mixed", 89, 1, None, 1)]}
    for i, (cat, dishes) in enumerate(menu.items()):
        cid = run("INSERT INTO categories(name,sort) VALUES(?,?) RETURNING id", (cat, i), one=True)["id"]
        for n, d, p, v, o, a in dishes:
            run("INSERT INTO dishes(category_id,name,description,price,offer_price,veg,available) VALUES(?,?,?,?,?,?,?)", (cid, n, d, p, o, v, a))
    run("INSERT INTO offers(title,details,active) VALUES(?,?,1)", ("Weekend Thali Feast", "Flat 15% off on all thalis, Saturday & Sunday"))
    run("INSERT INTO offers(title,details,active) VALUES(?,?,1)", ("Free Masala Chai", "Complimentary chai with every biryani"))


# ---- helpers ----
def body():
    return request.form if request.form else (request.get_json(silent=True) or {})


def txt(d, k, mx, req=False):
    v = str(d.get(k) if d.get(k) is not None else "").strip()
    if req and not v: raise ApiError(f"{k.replace('_', ' ').capitalize()} is required")
    if len(v) > mx: raise ApiError(f"{k.replace('_', ' ').capitalize()} is too long (max {mx})")
    return v


def num(v, label, req=True):
    if v is None or str(v).strip() == "":
        if req: raise ApiError(f"{label} is required")
        return None
    try: n = int(str(v).strip())
    except ValueError: raise ApiError(f"{label} must be a whole number of rupees")
    if not 0 <= n <= 100000: raise ApiError(f"{label} must be between 0 and 100000")
    return n


def flag(v): return 1 if str(v).lower() in ("1", "true", "on", "yes") else 0


def save_image(f, maxdim=1100):
    raw = f.read()
    try:
        Image.open(io.BytesIO(raw)).verify()
        im = Image.open(io.BytesIO(raw))
        if im.format not in ("JPEG", "PNG", "WEBP", "GIF"): raise ValueError
        im = ImageOps.exif_transpose(im)
        im.thumbnail((maxdim, maxdim))
        im = im.convert("RGBA" if (im.mode in ("RGBA", "LA") or "transparency" in im.info) else "RGB")
    except Exception:
        raise ApiError("Please upload a valid JPG, PNG, WEBP or GIF image")
    buf = io.BytesIO(); im.save(buf, "WEBP", quality=82)  # re-encoding strips metadata/payloads
    return run("INSERT INTO images(mime,data) VALUES('image/webp',?) RETURNING id", (buf.getvalue(),), one=True)["id"]


def drop_image(iid):
    if iid: run("DELETE FROM images WHERE id=?", (iid,))


def upload():
    f = request.files.get("image") or request.files.get("logo")
    return f if f and f.filename else None


def settings():
    s = {r["k"]: r["v"] for r in run("SELECT k,v FROM settings", many=True)}
    return {"name": s.get("name", "My Restaurant"), "tagline": s.get("tagline", ""),
            "logo": int(s["logo_id"]) if s.get("logo_id") else None,
            "diet_filter": s.get("diet_filter", "1") == "1"}


def set_setting(k, v):
    if v is None: run("DELETE FROM settings WHERE k=?", (k,))
    elif run("SELECT 1 AS x FROM settings WHERE k=?", (k,), one=True): run("UPDATE settings SET v=? WHERE k=?", (v, k))
    else: run("INSERT INTO settings(k,v) VALUES(?,?)", (k, v))


def menu_data(admin=False):
    cats = run("SELECT id,name FROM categories ORDER BY sort,id", many=True)
    dishes = run("SELECT id,category_id,name,description,price,offer_price,veg,available,image_id FROM dishes ORDER BY id", many=True)
    for c in cats:
        c["dishes"] = [{**d, "veg": bool(d["veg"]), "available": bool(d["available"])} for d in dishes if d["category_id"] == c["id"]]
    if not admin: cats = [c for c in cats if c["dishes"]]
    offers = run("SELECT id,title,details,active FROM offers ORDER BY id DESC", many=True)
    offers = [{**o, "active": bool(o["active"])} for o in offers if admin or o["active"]]
    return {"restaurant": settings(), "offers": offers, "categories": cats}


def admin_only(fn):
    @wraps(fn)
    def w(*a, **kw):
        if not session.get("admin"): raise ApiError("Please sign in", 401)
        if request.method not in ("GET", "HEAD") and not hmac.compare_digest(request.headers.get("X-CSRF-Token", ""), session.get("csrf", "x")):
            raise ApiError("Invalid CSRF token", 403)
        return fn(*a, **kw)
    return w


# ---- public ----
@app.get("/")
def home(): return render_template("menu.html", name=settings()["name"])


@app.get("/api/menu")
def api_menu():
    r = jsonify(menu_data()); r.headers["Cache-Control"] = "public, max-age=5"; return r


@app.get("/img/<int:iid>")
def img(iid):
    r = run("SELECT mime,data FROM images WHERE id=?", (iid,), one=True)
    if not r: return Response(status=404)
    return Response(bytes(r["data"]), mimetype=r["mime"], headers={"Cache-Control": "public, max-age=31536000, immutable"})


@app.get("/healthz")
def health(): return "ok"  # deliberately no DB access: safe to ping without waking a sleeping database


@app.get("/admin")
def admin_page(): return render_template("admin.html")


# ---- auth ----
@app.post("/api/admin/login")
def login():
    if not request.is_json: raise ApiError("JSON required", 415)
    if not _HASH: raise ApiError("Owner login is not configured (set ADMIN_PASSWORD on the server)", 503)
    ip, now = request.remote_addr, time.time()
    FAILS[ip] = [t for t in FAILS.get(ip, []) if now - t < 900]
    if len(FAILS[ip]) >= 5: raise ApiError("Too many failed attempts. Try again in 15 minutes.", 429)
    d = request.get_json(silent=True) or {}
    ok_user = hmac.compare_digest(str(d.get("username", "")).encode(), ADMIN_USER.encode())
    ok_pw = check_password_hash(_HASH, str(d.get("password", "")))
    if not (ok_user and ok_pw):
        FAILS[ip].append(now); raise ApiError("Incorrect username or password", 401)
    FAILS.pop(ip, None); session.clear()
    session.update(admin=True, csrf=secrets.token_hex(16)); session.permanent = True
    return jsonify(csrf=session["csrf"])


@app.get("/api/admin/me")
def me():
    return jsonify(csrf=session["csrf"]) if session.get("admin") else (jsonify(error="Not signed in"), 401)


@app.post("/api/admin/logout")
def logout(): session.clear(); return jsonify(ok=True)


# ---- owner API ----
@app.get("/api/admin/menu")
@admin_only
def a_menu(): return jsonify(menu_data(admin=True))


@app.post("/api/admin/categories")
@admin_only
def cat_add():
    n = run("SELECT COALESCE(MAX(sort),0)+1 AS n FROM categories", one=True)["n"]
    cid = run("INSERT INTO categories(name,sort) VALUES(?,?) RETURNING id", (txt(body(), "name", 60, True), n), one=True)["id"]
    return jsonify(id=cid)


@app.put("/api/admin/categories/<int:cid>")
@admin_only
def cat_edit(cid):
    run("UPDATE categories SET name=? WHERE id=?", (txt(body(), "name", 60, True), cid)); return jsonify(ok=True)


@app.post("/api/admin/categories/<int:cid>/move")
@admin_only
def cat_move(cid):
    up = body().get("dir") == "up"
    cats = run("SELECT id FROM categories ORDER BY sort,id", many=True); ids = [c["id"] for c in cats]
    if cid not in ids: raise ApiError("Not found", 404)
    i = ids.index(cid); j = i - 1 if up else i + 1
    if 0 <= j < len(ids):
        ids[i], ids[j] = ids[j], ids[i]
        for pos, x in enumerate(ids): run("UPDATE categories SET sort=? WHERE id=?", (pos, x))
    return jsonify(ok=True)


@app.delete("/api/admin/categories/<int:cid>")
@admin_only
def cat_del(cid):
    for d in run("SELECT image_id FROM dishes WHERE category_id=?", (cid,), many=True): drop_image(d["image_id"])
    run("DELETE FROM dishes WHERE category_id=?", (cid,)); run("DELETE FROM categories WHERE id=?", (cid,))
    return jsonify(ok=True)


def dish_fields(d, cur=None):
    cur = cur or {}
    get = lambda k, default=None: d[k] if k in d else cur.get(k, default)
    try: cat = int(get("category_id", 0) or 0)
    except (TypeError, ValueError): cat = 0
    if not run("SELECT 1 AS x FROM categories WHERE id=?", (cat,), one=True): raise ApiError("Choose a valid category")
    price = num(get("price"), "Price")
    op = num(d["offer_price"], "Offer price", False) if "offer_price" in d else cur.get("offer_price")
    if op is not None and op >= price: raise ApiError("Offer price must be lower than the regular price")
    return dict(category_id=cat, name=txt({"name": get("name")}, "name", 80, True), description=txt({"description": get("description", "")}, "description", 400),
                price=price, offer_price=op, veg=flag(get("veg", 1)), available=flag(get("available", 1)))


@app.post("/api/admin/dishes")
@admin_only
def dish_add():
    f = dish_fields(body()); iid = save_image(upload()) if upload() else None
    did = run("INSERT INTO dishes(category_id,name,description,price,offer_price,veg,available,image_id) VALUES(?,?,?,?,?,?,?,?) RETURNING id",
              (f["category_id"], f["name"], f["description"], f["price"], f["offer_price"], f["veg"], f["available"], iid), one=True)["id"]
    return jsonify(id=did)


@app.put("/api/admin/dishes/<int:did>")
@admin_only
def dish_edit(did):
    cur = run("SELECT * FROM dishes WHERE id=?", (did,), one=True)
    if not cur: raise ApiError("Dish not found", 404)
    d = body(); f = dish_fields(d, cur); iid = cur["image_id"]
    if upload(): drop_image(iid); iid = save_image(upload())
    elif flag(d.get("remove_image", 0)): drop_image(iid); iid = None
    run("UPDATE dishes SET category_id=?,name=?,description=?,price=?,offer_price=?,veg=?,available=?,image_id=? WHERE id=?",
        (f["category_id"], f["name"], f["description"], f["price"], f["offer_price"], f["veg"], f["available"], iid, did))
    return jsonify(ok=True)


@app.delete("/api/admin/dishes/<int:did>")
@admin_only
def dish_del(did):
    cur = run("SELECT image_id FROM dishes WHERE id=?", (did,), one=True)
    if cur: drop_image(cur["image_id"]); run("DELETE FROM dishes WHERE id=?", (did,))
    return jsonify(ok=True)


@app.post("/api/admin/offers")
@admin_only
def offer_add():
    d = body(); run("INSERT INTO offers(title,details,active) VALUES(?,?,?)", (txt(d, "title", 80, True), txt(d, "details", 200), flag(d.get("active", 1))))
    return jsonify(ok=True)


@app.put("/api/admin/offers/<int:oid>")
@admin_only
def offer_edit(oid):
    d = body(); cur = run("SELECT * FROM offers WHERE id=?", (oid,), one=True)
    if not cur: raise ApiError("Offer not found", 404)
    t = txt({"title": d.get("title", cur["title"])}, "title", 80, True); de = txt({"details": d.get("details", cur["details"])}, "details", 200)
    run("UPDATE offers SET title=?,details=?,active=? WHERE id=?", (t, de, flag(d["active"]) if "active" in d else cur["active"], oid))
    return jsonify(ok=True)


@app.delete("/api/admin/offers/<int:oid>")
@admin_only
def offer_del(oid): run("DELETE FROM offers WHERE id=?", (oid,)); return jsonify(ok=True)


@app.put("/api/admin/settings")
@admin_only
def settings_put():
    d = body(); set_setting("name", txt(d, "name", 60, True)); set_setting("tagline", txt(d, "tagline", 120))
    set_setting("diet_filter", "1" if flag(d.get("diet_filter", 1)) else "0")
    old = settings()["logo"]
    if upload(): drop_image(old); set_setting("logo_id", str(save_image(upload(), 500)))
    elif flag(d.get("remove_logo", 0)): drop_image(old); set_setting("logo_id", None)
    return jsonify(ok=True)


def public_url():
    return (os.environ.get("PUBLIC_URL") or request.url_root).rstrip("/") + "/"


@app.get("/api/admin/qr-info")
@admin_only
def qr_info(): return jsonify(url=public_url())


@app.get("/api/admin/qr.<fmt>")
@admin_only
def qr_file(fmt):
    if fmt not in ("png", "svg"): raise ApiError("Not found", 404)
    data = qrlib.png(public_url()) if fmt == "png" else qrlib.svg(public_url())
    h = {"Content-Disposition": f'attachment; filename="menu-qr.{fmt}"'} if request.args.get("download") else {}
    return Response(data, mimetype="image/png" if fmt == "png" else "image/svg+xml", headers=h)


with app.app_context():
    init_db()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 5000)), debug=False)
