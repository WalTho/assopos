"""Smoke test des flux principaux contre un serveur local (ex. http://127.0.0.1:5170) sur la base de démo.
Usage : python tools/flow_check.py [URL]   — modifie la base : relancer seed_demo.py --force ensuite."""
import io, json, sys, urllib.request, urllib.error, http.cookiejar, uuid
BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:5170").rstrip("/")
jar = http.cookiejar.CookieJar()
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
fails = []


def call(method, path, body=None, raw=False, headers=None):
    h = dict(headers or {})
    data = None
    if body is not None and not raw:
        data = json.dumps(body).encode(); h["Content-Type"] = "application/json"
    elif raw:
        data = body
    req = urllib.request.Request(BASE + path, data=data, method=method, headers=h)
    try:
        r = op.open(req); t = r.read()
        return r.status, (json.loads(t) if "json" in r.headers.get("Content-Type", "") else t)
    except urllib.error.HTTPError as e:
        t = e.read()
        try: return e.code, json.loads(t)
        except Exception: return e.code, t


def check(name, cond, info=""):
    print(("PASS " if cond else "FAIL ") + name, info if not cond else "")
    if not cond: fails.append(name)


s, prods = call("GET", "/api/products")
p = [x for x in prods if not x.get("stock_enabled")][:2]
items = [{"product_id": p[0]["id"], "qty": 2, "price": p[0]["price"], "note": "sans oignons"}, {"product_id": p[1]["id"], "qty": 1, "price": p[1]["price"]}]
s, sale = call("POST", "/api/sales/checkout", {"items": items, "payment_method": "especes", "amount_received": 100})
check("checkout", s == 201 and sale["status"] == "completed", sale)
s, b = call("GET", f"/api/sales/{sale['id']}/ticket.pdf"); check("ticket pdf", s == 200 and b[:4] == b"%PDF")
s, pk = call("POST", "/api/sales/park", {"items": items, "payment_method": "carte"}); check("park", s == 201 and pk["status"] == "parked")
s, r = call("POST", f"/api/sales/{pk['id']}/complete", {"payment_method": "carte"}); check("complete parked", s == 200, r)
s, pk2 = call("POST", "/api/sales/park", {"items": items}); check("park 2", s == 201)
s, r = call("DELETE", f"/api/sales/{pk2['id']}"); check("delete parked allowed", s == 200)
s, r = call("DELETE", f"/api/sales/{sale['id']}"); check("delete completed refused", s == 400)
s, r = call("GET", "/api/kitchen/orders"); check("kitchen list", s == 200 and isinstance(r, (list, dict)))
kid = sale["id"]
s, r = call("POST", f"/api/kitchen/orders/{kid}/ready"); check("kitchen ready", s == 200, r)
s, r = call("POST", f"/api/kitchen/orders/{kid}/served"); check("kitchen served", s == 200, r)
s, r = call("POST", f"/api/sales/{sale['id']}/cancel", {"reason": "test"}); check("cancel", s == 200 and r["status"] == "cancelled")
s, r = call("GET", "/api/reports/summary?start=2020-01-01&end=2020-01-02"); check("report empty", s == 200 and r["nb_ventes"] == 0 and r["by_hour"] == [])
s, r = call("GET", "/api/reports/summary"); check("report default", s == 200 and "by_hour" in r and "by_day_count" in r)
s, r = call("GET", "/api/reports/export.csv"); check("csv", s == 200)
s, exp = call("GET", "/api/export"); check("export", s == 200 and (isinstance(exp, dict) and "products" in exp or isinstance(exp, bytes)), list(exp)[:5] if isinstance(exp, dict) else "")
body = exp if isinstance(exp, bytes) else json.dumps(exp).encode()
bd = uuid.uuid4().hex
mp = (f'--{bd}\r\nContent-Disposition: form-data; name="mode"\r\n\r\nreplace\r\n--{bd}\r\nContent-Disposition: form-data; name="file"; filename="x.json"\r\nContent-Type: application/json\r\n\r\n').encode() + body + f"\r\n--{bd}--\r\n".encode()
s, r = call("POST", "/api/import", mp, raw=True, headers={"Content-Type": f"multipart/form-data; boundary={bd}"}); check("import replace", s == 200, r)
# mots de passe
s, r = call("POST", "/api/settings/passwords", {"admin_password": "adminTest1", "admin_password_confirm": "adminTest1"}); check("set admin pw", s == 200, r)
try:
    urllib.request.build_opener().open(BASE + "/api/reports/summary"); st = 200
except urllib.error.HTTPError as e:
    st = e.code
check("protected after pw (401 w/o session)", st == 401, st)
s, r = call("POST", "/api/auth/verify", {"password": "adminTest1"}); check("verify admin", s == 200 and r.get("role") == "admin", r)
op.open(urllib.request.Request(BASE + "/login", data=b"password=adminTest1", method="POST"))
s, r = call("POST", "/api/settings/passwords", {"current_password": "adminTest1", "staff_password": "staffTest1", "staff_password_confirm": "staffTest1"}); check("set staff pw", s == 200, r)
s, r = call("POST", "/api/settings/passwords", {"current_password": "wrong", "remove_admin": True}); check("remove with wrong pw refused", s in (400, 401, 403), (s, r))
s, r = call("POST", "/api/settings/passwords", {"current_password": "adminTest1", "remove_admin": True}); check("remove admin pw", s == 200, r)
s, r = call("GET", "/api/reports/summary"); check("open again", s == 200)
print("RESULT:", "FAIL " + str(fails) if fails else "ALL PASS")
sys.exit(1 if fails else 0)
