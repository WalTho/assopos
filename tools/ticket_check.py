"""Génère des tickets PDF de test (cas limites) et, si PyMuPDF est installé, les rend en PNG.
Usage : python tools/ticket_check.py SORTIE_DIR   (PyMuPDF : pip install pymupdf, dans un venv temporaire)"""
import os, sys
from datetime import datetime
from types import SimpleNamespace as NS
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from utils.pdf_ticket import generate_ticket_pdf
from utils.tz import local_to_utc

out = sys.argv[1]
os.makedirs(out, exist_ok=True)
now = local_to_utc(datetime.now())


def item(qty, name, price, note=None, event=None):
    prod = NS(is_event_ticket=bool(event), event_date=event) if event else None
    return NS(qty=qty, name_snapshot=name, price_snapshot=price, note=note, product=prod)


def sale(i, items, **kw):
    sub = sum(x.qty * x.price_snapshot for x in items)
    d = kw.get("discount", 0)
    total = round(sub * (1 - d / 100), 2)
    return NS(id=i, items=items, completed_at=now, created_at=now, client=kw.get("client"), cashier_name=kw.get("cashier"),
              payment_method=kw.get("pay", "carte"), subtotal=sub, discount_percent=d, total=total,
              amount_received=kw.get("recv"), change_due=(kw.get("recv", 0) or 0) - total)


S = {"asso_name": "Les Amis du Pré-Vert", "asso_address": "12 rue des Écoles, 69000 Lyon", "currency_symbol": "€"}
cases = {
  "simple": (sale(101, [item(2, "Café allongé", 1.5), item(1, "Crêpe sucre", 2.0)], pay="especes", recv=10), S),
  "long": (sale(102, [item(3, "Sandwich jambon-beurre cornichons fromage de chèvre miel et noix, grand format", 6.5, note="sans cornichons, bien grillé, coupé en deux et emballé séparément pour emporter"),
                      item(1, "Supercalifragilisticexpialidocious-Spécialité-Maison", 12.0), item(12, "Bière blonde artisanale 33cl", 3.0)],
            client=NS(name="Jean-Baptiste de la Tour-d'Auvergne Montmorency"), cashier="Élodie Ça-Va", discount=15, pay="carte"), S),
  "event": (sale(103, [item(2, "Entrée concert — 20 déc.", 8.0, event="2026-12-20 20:30"), item(1, "Entrée gala (œuvre caritative)", 25.0, event="2026-12-31")], pay="cheque"), S),
  "many": (sale(104, [item(i % 4 + 1, f"Article n°{i} — café, thé, œuf, été, à côté", 1.25 + i * .35) for i in range(1, 41)], pay="especes", recv=500, cashier="Zoé"),
           {"asso_name": "Association Culturelle et Sportive des Amis du Pré-Vert et des Environs", "asso_address": "Maison des associations, 1 place de la Mairie, Bâtiment B, 69000 Lyon, France", "currency_symbol": "€"}),
}
paths = []
for k, (s, st) in cases.items():
    p = os.path.join(out, f"ticket_{k}.pdf"); generate_ticket_pdf(s, st, p); paths.append(p)
try:
    import pymupdf
    for p in paths:
        d = pymupdf.open(p); pg = d[0]
        print(os.path.basename(p), "pages=%d" % len(d), "size_mm=%.1f x %.1f" % (pg.rect.width / 72 * 25.4, pg.rect.height / 72 * 25.4),
              "fonts=", sorted({f[3] for f in pg.get_fonts()}))
        pg.get_pixmap(dpi=203).save(p[:-4] + "_203dpi.png")
        pg.get_pixmap(dpi=300).save(p[:-4] + "_300dpi.png")
except ImportError:
    print("PyMuPDF absent : PDF créés seulement.")
