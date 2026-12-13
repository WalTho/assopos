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
print(f"\n{len(fails)} échec(s)")
sys.exit(1 if fails else 0)
