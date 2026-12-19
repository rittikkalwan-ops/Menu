import os, io, importlib, tempfile, cv2, numpy as np
from PIL import Image
tmp = tempfile.mkdtemp(); os.environ.update(DEV="1", SQLITE_PATH=f"{tmp}/t.db", ADMIN_PASSWORD="correct-horse-battery", SECRET_KEY="x"*32, PUBLIC_URL="https://menu.example.in")
import app as A
c = A.app.test_client(); ok = lambda cond, msg: print(("PASS " if cond else "FAIL ") + msg) or (cond or exit(1))

def png(color=(200,30,30), size=(1600,1200), mode="RGB"):
    b = io.BytesIO(); Image.new(mode, size, color).save(b, "PNG"); b.seek(0); return b

# public
m = c.get("/api/menu").json
ok(m["restaurant"]["name"] == "Royal Spice Darbar" and len(m["categories"]) == 6, "seeded public menu (6 categories)")
ok(any(not d["available"] for k in m["categories"] for d in k["dishes"]), "unavailable dish is flagged (not hidden)")
ok(c.get("/").status_code == 200 and b"Royal Spice Darbar" in c.get("/").data, "public page renders")
h = c.get("/").headers; ok("Content-Security-Policy" in h and h["X-Frame-Options"] == "DENY", "security headers present")

# authz
ok(c.get("/api/admin/menu").status_code == 401, "admin read blocked when signed out")
for meth, p in [("post","/api/admin/categories"),("put","/api/admin/settings"),("delete","/api/admin/dishes/1"),("post","/api/admin/offers"),("get","/api/admin/qr.png")]:
    ok(getattr(c, meth)(p, json={"name":"x"}).status_code == 401, f"{meth.upper()} {p} blocked when signed out")
ok(c.post("/api/admin/login", data={"username":"owner","password":"correct-horse-battery"}).status_code == 415, "login rejects non-JSON (cross-site form)")
for i in range(5): r = c.post("/api/admin/login", json={"username":"owner","password":"bad"})
ok(r.status_code == 401, "wrong password rejected")
ok(c.post("/api/admin/login", json={"username":"owner","password":"correct-horse-battery"}).status_code == 429, "brute-force lockout after 5 failures")
A.FAILS.clear()
r = c.post("/api/admin/login", json={"username":"owner","password":"correct-horse-battery"}); ok(r.status_code == 200, "owner login works")
T = {"X-CSRF-Token": r.json["csrf"]}
ok(c.post("/api/admin/categories", json={"name":"Chaat"}).status_code == 403, "write without CSRF token rejected")

# categories
cid = c.post("/api/admin/categories", json={"name":"Chaat"}, headers=T).json["id"]
ok(c.put(f"/api/admin/categories/{cid}", json={"name":"Street Chaat"}, headers=T).status_code == 200, "rename category")
c.post(f"/api/admin/categories/{cid}/move", json={"dir":"up"}, headers=T)
am = c.get("/api/admin/menu").json; ok(am["categories"][-2]["name"] == "Street Chaat", "reorder category (moved up)")
ok(c.post("/api/admin/categories", json={"name":"  "}, headers=T).status_code == 400, "empty category name rejected")

# dishes + images
r = c.post("/api/admin/dishes", headers=T, data={"category_id":cid,"name":"Pani Puri <script>alert(1)</script>","description":"6 pcs","price":"80","veg":"1","available":"1","image":(png(),"x.png")}, content_type="multipart/form-data")
ok(r.status_code == 200, "add dish with image upload"); did = r.json["id"]
d = [x for k in c.get("/api/menu").json["categories"] for x in k["dishes"] if x["id"] == did][0]
ok(d["image_id"] and d["price"] == 80, "dish visible publicly with image + price")
im = c.get(f"/img/{d['image_id']}"); pic = Image.open(io.BytesIO(im.data))
ok(im.mimetype == "image/webp" and max(pic.size) <= 1100 and "immutable" in im.headers["Cache-Control"], f"image resized to {pic.size}, webp, cached")
ok(c.put(f"/api/admin/dishes/{did}", headers=T, json={"price":"95"}).status_code == 200 and
   [x for k in c.get("/api/menu").json["categories"] for x in k["dishes"] if x["id"]==did][0]["price"] == 95, "edit price")
c.put(f"/api/admin/dishes/{did}", headers=T, json={"available":0})
d = [x for k in c.get("/api/menu").json["categories"] for x in k["dishes"] if x["id"]==did][0]
ok(d["available"] is False and d["price"] == 95 and d["image_id"], "availability toggle keeps other fields")
ok(c.put(f"/api/admin/dishes/{did}", headers=T, json={"offer_price":"120"}).status_code == 400, "offer price must be < price")
ok(c.put(f"/api/admin/dishes/{did}", headers=T, json={"offer_price":"70"}).status_code == 200, "set offer price")
old = d["image_id"]
c.put(f"/api/admin/dishes/{did}", headers=T, data={"image":(png((0,0,200)),"y.png")}, content_type="multipart/form-data")
ok(c.get(f"/img/{old}").status_code == 404, "replaced image is deleted from DB")
bad = c.post("/api/admin/dishes", headers=T, data={"category_id":cid,"name":"Bad","price":"10","image":(io.BytesIO(b"<?php evil ?>"),"a.png")}, content_type="multipart/form-data")
ok(bad.status_code == 400, "non-image disguised as .png rejected")
ok(c.post("/api/admin/dishes", headers=T, json={"category_id":cid,"name":"Neg","price":"-5"}).status_code == 400, "negative price rejected")
ok(c.post("/api/admin/dishes", headers=T, json={"category_id":9999,"name":"Orphan","price":"5"}).status_code == 400, "invalid category rejected")
ok(c.put(f"/api/admin/dishes/{did}", headers=T, data={"remove_image":"1"}, content_type="multipart/form-data").status_code == 200, "remove image")
ok(c.delete(f"/api/admin/dishes/{did}", headers=T).status_code == 200, "delete dish")

# category cascade
x = c.post("/api/admin/dishes", headers=T, json={"category_id":cid,"name":"Sev Puri","price":"70"}).json["id"]
c.delete(f"/api/admin/categories/{cid}", headers=T)
ok(not any(k["id"] == cid for k in c.get("/api/admin/menu").json["categories"]), "delete category (cascades dishes)")

# offers
c.post("/api/admin/offers", headers=T, json={"title":"Lunch Combo ₹199","details":"12-3pm"})
off = c.get("/api/admin/menu").json["offers"][0]; ok(off["title"].startswith("Lunch"), "add offer")
c.put(f"/api/admin/offers/{off['id']}", headers=T, json={"active":0})
ok(all(o["id"] != off["id"] for o in c.get("/api/menu").json["offers"]), "inactive offer hidden publicly")
c.delete(f"/api/admin/offers/{off['id']}", headers=T)

# branding
r = c.put("/api/admin/settings", headers=T, data={"name":"Saffron & Gold","tagline":"Since 1998","logo":(png((212,175,55),(400,400)),"logo.png")}, content_type="multipart/form-data")
s = c.get("/api/menu").json["restaurant"]; ok(r.status_code == 200 and s["name"] == "Saffron & Gold" and s["logo"], "edit restaurant name + upload logo")
ok(b"Saffron &amp; Gold" in c.get("/").data, "page title reflects new name (HTML-escaped)")

# QR
q = c.get("/api/admin/qr.png"); arr = cv2.imdecode(np.frombuffer(q.data, np.uint8), 1)
ok(cv2.QRCodeDetector().detectAndDecode(arr)[0] == "https://menu.example.in/", "QR PNG decodes to public menu URL")
ok(b"<svg" in c.get("/api/admin/qr.svg").data and "attachment" in c.get("/api/admin/qr.png?download=1").headers["Content-Disposition"], "QR SVG + download header")
before = c.get("/api/admin/qr.png").data; c.post("/api/admin/categories", json={"name":"Zzz"}, headers=T)
ok(before == c.get("/api/admin/qr.png").data, "QR unchanged after menu edits (permanent)")

# logout + persistence
c.post("/api/admin/logout", headers=T); ok(c.get("/api/admin/menu").status_code == 401, "logout ends session")
importlib.reload(A); c2 = A.app.test_client()
ok(c2.get("/api/menu").json["restaurant"]["name"] == "Saffron & Gold", "data persists after app restart (reload)")
ok(len(c2.get("/api/menu").json["categories"]) >= 5, "seed not re-applied on restart")
print("\nALL TESTS PASSED")
