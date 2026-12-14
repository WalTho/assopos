"""Test de fumée : base temporaire, données de démonstration, puis chaque page principale doit répondre 200
et un ticket PDF doit pouvoir être généré. Usage : python tests/smoke_test.py  (code de sortie 0 = OK)"""
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ["POS_DATA_DIR"] = tempfile.mkdtemp(prefix="pos_smoke_")
sys.path.insert(0, ROOT)

import seed_demo  # noqa: E402
from app import app  # noqa: E402
from models import Sale  # noqa: E402

PAGES = ["/", "/produits", "/clients", "/tickets-en-attente", "/ventes", "/cuisine",
         "/cuisine/historique", "/rapports", "/parametres"]
fails = []


def check(name, ok, detail=""):
    print(("OK   " if ok else "FAIL ") + name + (f"  {detail}" if detail and not ok else ""))
    if not ok:
        fails.append(name)


seed_demo.main()
client = app.test_client()
for path in PAGES:
    r = client.get(path)
    check(f"GET {path}", r.status_code == 200, f"-> {r.status_code}")
r = client.get("/static/css/style.css")
check("GET /static/css/style.css", r.status_code == 200)
with app.app_context():
    sale = Sale.query.filter(Sale.status == "completed").first()
    sale_id = sale.id if sale else None
check("données de démonstration présentes", sale_id is not None)
if sale_id:
    r = client.get(f"/api/sales/{sale_id}/ticket.pdf")
    check("ticket PDF", r.status_code == 200 and r.data[:4] == b"%PDF", f"-> {r.status_code}")

# --- Accès réseau (téléphones/tablettes) : jamais sans mot de passe admin ; non exporté ; non modifiable par la route générique
r = client.get("/api/system/network")
st = r.get_json() if r.status_code == 200 else {}
check("réseau : état par défaut (désactivé, local)", r.status_code == 200 and st.get("enabled") is False and st.get("listening") is False and st.get("password_set") is False, str(st))
r = client.post("/api/system/network", json={"enabled": True})
check("réseau : refusé sans mot de passe admin", r.status_code == 400, f"-> {r.status_code}")
client.post("/api/settings", json={"lan_access": "1"})
check("réseau : non modifiable via /api/settings", client.get("/api/system/network").get_json().get("enabled") is False)
r = client.post("/api/settings/passwords", json={"admin_password": "test1234", "admin_password_confirm": "test1234"})
check("réseau : mot de passe admin de test défini", r.status_code == 200, f"-> {r.status_code} {r.get_data(as_text=True)[:80]}")
r = client.post("/api/system/network", json={"enabled": True})
st = r.get_json() if r.status_code == 200 else {}
check("réseau : activable avec mot de passe (redémarrage requis)", r.status_code == 200 and st.get("enabled") is True and st.get("listening") is False, str(st))
st = client.get("/api/system/network").get_json()
check("réseau : nom de l'ordinateur fourni", bool(st.get("name_url")), str(st))
r = client.get("/api/system/network/qr.svg")
if st.get("url"):
    check("réseau : QR code SVG", r.status_code == 200 and b"<svg" in r.data and r.mimetype == "image/svg+xml", f"-> {r.status_code}")
else:
    check("réseau : QR code absent sans adresse (404)", r.status_code == 404, f"-> {r.status_code}")
check("réseau : liste d'adresses cohérente (privées, sans doublon)", st.get("ips") == list(dict.fromkeys(st.get("ips", []))) and all(i.startswith(("10.", "172.", "192.168.")) for i in st.get("ips", [])), str(st.get("ips")))
if st.get("ips"):
    r = client.get("/api/system/network/qr.svg?ip=" + st["ips"][-1])
    check("réseau : QR pour l'adresse choisie", r.status_code == 200 and b"<svg" in r.data, f"-> {r.status_code}")
    r2 = client.get("/api/system/network/qr.svg?ip=8.8.8.8")
    r3 = client.get("/api/system/network/qr.svg")
    check("réseau : QR refuse une adresse qui n'est pas celle de l'ordinateur", r2.status_code == 200 and r2.data == r3.data)
import socket  # noqa: E402
import launcher  # noqa: E402
with socket.socket() as busy:
    busy.bind(("127.0.0.1", 0)); busy.listen(1)
    taken = busy.getsockname()[1]
    check("lanceur : saute un port déjà occupé", launcher.free_port(taken) != taken)
if sys.platform == "win32":
    import tempfile
    _d = tempfile.mkdtemp(prefix="pos_single_")
    first = launcher.acquire_single_instance(_d)
    second = launcher.acquire_single_instance(_d)
    other = launcher.acquire_single_instance(tempfile.mkdtemp(prefix="pos_single_other_"))
    check("lanceur : une seule copie par dossier de données", first and not second and other, f"{first}/{second}/{other}")
os.environ.pop("POS_HOST", None)
import app as app_module  # noqa: E402
check("réseau : écoute 0.0.0.0 au prochain démarrage", app_module.listen_host() == "0.0.0.0")
exported = client.get("/api/export")
check("réseau : réglage absent de l'export", b"lan_access" not in exported.data, f"-> {exported.status_code}")
r = client.post("/api/settings/passwords", json={"remove_admin": True, "current_password": "test1234"})
check("réseau : retirer le mot de passe referme l'accès", r.status_code == 200 and app_module.listen_host() == "127.0.0.1", f"-> {r.status_code}")
print(f"\n{len(fails)} échec(s)")
sys.exit(1 if fails else 0)
