"""Génération d'un ticket / facture PDF pour une vente."""
import os
from utils.tz import utc_to_local
from reportlab.lib.units import mm as MM
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
)
from reportlab.lib import colors
from reportlab.lib.pagesizes import A5
from xml.sax.saxutils import escape

# Polices embarquées (SIL OFL 1.1) : Figtree (texte) et Red Hat Mono (montants),
# instances statiques tirées des polices variables du site (static/fonts/pdf/).
_FONT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static", "fonts", "pdf")
_FONTS = {
    "Sans": "Figtree-Regular.ttf", "Sans-Bold": "Figtree-Bold.ttf",
    "Mono": "RedHatMono-Regular.ttf", "Mono-Bold": "RedHatMono-Bold.ttf",
}
_FALLBACK = {"Sans": "Helvetica", "Sans-Bold": "Helvetica-Bold", "Mono": "Courier", "Mono-Bold": "Courier-Bold"}
F = dict(_FALLBACK)


def _register_fonts():
    for key, fn in _FONTS.items():
        path = os.path.join(_FONT_DIR, fn)
        try:
            name = "Caisse-" + key
            if name not in pdfmetrics.getRegisteredFontNames():
                pdfmetrics.registerFont(TTFont(name, path))
            F[key] = name
        except Exception:
            F[key] = _FALLBACK[key]


_register_fonts()

PAYMENT_LABELS = {"especes": "Espèces", "carte": "Carte bancaire", "cheque": "Chèque", "virement": "Virement", "autre": "Autre"}


def _event_label(item):
    """Date d'évènement (billet) au format français, ou None."""
    p = item.product
    if not (p and p.is_event_ticket and p.event_date):
        return None
    for fmt, out in (("%Y-%m-%d %H:%M", "%d/%m/%Y à %H:%M"), ("%Y-%m-%d", "%d/%m/%Y")):
        try:
            from datetime import datetime as _dt
            return _dt.strptime(p.event_date, fmt).strftime(out)
        except ValueError:
            continue
    return p.event_date


INK = colors.HexColor("#23122F")
SUN = colors.HexColor("#FFC22E")
# Gris assez foncés pour rester lisibles sur une imprimante thermique (1 bit, tramage).
MUTED = colors.HexColor("#4A3556")
LINE = colors.HexColor("#7D6E87")

W = 80 * MM
PAD = 6 * MM


def _wrap(text, font, size, max_w):
    """Coupe un texte en lignes qui tiennent dans max_w."""
    lines = []
    for para in str(text).split("\n"):
        cur = ""
        for word in para.split(" "):
            # mot plus large que la ligne (nom sans espaces) : coupe au caractère
            while stringWidth(word, font, size) > max_w and len(word) > 1:
                if cur:
                    lines.append(cur)
                    cur = ""
                k = len(word) - 1
                while k > 1 and stringWidth(word[:k], font, size) > max_w:
                    k -= 1
                lines.append(word[:k])
                word = word[k:]
            test = (cur + " " + word).strip()
            if stringWidth(test, font, size) <= max_w or not cur:
                cur = test
            else:
                lines.append(cur)
                cur = word
        lines.append(cur)
    return lines


def generate_ticket_pdf(sale, settings, output_path):
    """Ticket de caisse (80 mm de large, hauteur selon le contenu) : bandeau jaune,
    lignes à points de conduite, bord crénelé et perforation."""
    asso_name = settings.get("asso_name", "Association")
    asso_address = settings.get("asso_address", "")
    currency = settings.get("currency_symbol", "€")
    inner = W - 2 * PAD

    # --- 1) On compose la liste des "blocs" à dessiner, pour connaître la hauteur.
    ops = []  # (kind, payload, height)
    when = utc_to_local(sale.completed_at or sale.created_at)
    meta = [when.strftime("%d/%m/%Y %H:%M")]
    if sale.client:
        meta.append(f"Client : {sale.client.name}")
    if getattr(sale, "cashier_name", None):
        meta.append(f"Encaissé par : {sale.cashier_name}")
    meta.append(f"Paiement : {PAYMENT_LABELS.get(sale.payment_method, sale.payment_method)}")
    for m in meta:
        for ln in _wrap(m, F["Mono"], 8.5, inner):
            ops.append(("text", (ln, F["Mono"], 8.5, INK), 4.2 * MM))
    ops.append(("space", None, 3 * MM))
    ops.append(("rule", None, 4 * MM))

    for item in sale.items:
        name_lines = _wrap(f"{item.qty} x {item.name_snapshot}", F["Sans-Bold"], 9.5, inner - 22 * MM)
        total = f"{item.price_snapshot * item.qty:.2f} {currency}"
        for k, ln in enumerate(name_lines):
            ops.append(("item", (ln, total if k == 0 else None), 4.8 * MM))
        if item.qty != 1:
            ops.append(("text", (f"   {item.price_snapshot:.2f} {currency} l'unité", F["Mono"], 8, MUTED), 3.8 * MM))
        event_label = _event_label(item)
        if event_label:
            for ln in _wrap(f"Évènement : {event_label}", F["Mono"], 8, inner - 4 * MM):
                ops.append(("text", ("   " + ln, F["Mono"], 8, MUTED), 3.8 * MM))
        if item.note:
            for ln in _wrap(f"Note : {item.note}", F["Mono"], 8, inner - 4 * MM):
                ops.append(("text", ("   " + ln, F["Mono"], 8, MUTED), 3.8 * MM))
        ops.append(("space", None, 1.2 * MM))

    ops.append(("rule", None, 4 * MM))
    subtotal = sale.subtotal if sale.subtotal is not None else sale.total
    if sale.discount_percent:
        ops.append(("kv", ("Sous-total", f"{subtotal:.2f} {currency}"), 4.6 * MM))
        ops.append(("kv", (f"Réduction ({sale.discount_percent:.0f} %)", f"-{(subtotal - sale.total):.2f} {currency}"), 4.6 * MM))
    ops.append(("total", f"{sale.total:.2f} {currency}", 11 * MM))
    if sale.payment_method == "especes" and sale.amount_received is not None:
        ops.append(("kv", ("Montant reçu", f"{sale.amount_received:.2f} {currency}"), 4.6 * MM))
        ops.append(("kv", ("Monnaie rendue", f"{sale.change_due:.2f} {currency}"), 4.6 * MM))
    ops.append(("space", None, 3 * MM))

    addr_lines = _wrap(asso_address, F["Sans"], 7.5, inner) if asso_address else []
    name_lines = _wrap(asso_name, F["Sans-Bold"], 14, inner)
    head_h = (6 + 6.2 * len(name_lines) + 3.6 * len(addr_lines) + 5) * MM
    num_h = 13 * MM
    foot_names = _wrap(asso_name, F["Mono"], 7, inner)
    foot_h = (17 + 3.4 * len(foot_names)) * MM
    body_h = sum(h for _, _, h in ops)
    H = head_h + num_h + body_h + foot_h

    c = canvas.Canvas(output_path, pagesize=(W, H))
    c.setTitle(f"Ticket n°{sale.id}")
    # bandeau jaune
    c.setFillColor(SUN)
    c.rect(0, H - head_h, W, head_h, stroke=0, fill=1)
    c.setFillColor(INK)
    y = H - 8.5 * MM
    c.setFont(F["Sans-Bold"], 14)
    for ln in name_lines:
        c.drawCentredString(W / 2, y, ln)
        y -= 6.2 * MM
    c.setFont(F["Sans"], 7.5)
    for ln in addr_lines:
        c.drawCentredString(W / 2, y + 1.2 * MM, ln)
        y -= 3.6 * MM
    # perforation sous le bandeau, avec encoches
    py = H - head_h
    c.setStrokeColor(INK); c.setDash(1.5, 2); c.setLineWidth(0.8)
    c.line(0, py, W, py)
    c.setDash()
    c.setFillColor(colors.white); c.setStrokeColor(colors.white)
    c.circle(0, py, 2.6 * MM, stroke=0, fill=1)
    c.circle(W, py, 2.6 * MM, stroke=0, fill=1)

    # numéro de ticket, façon panneau
    ny = py - 9 * MM
    label = f"TICKET n° {sale.id}"
    c.setFont(F["Sans-Bold"], 15)
    tw = stringWidth(label, F["Sans-Bold"], 15)
    c.setFillColor(SUN)
    c.roundRect((W - tw) / 2 - 3 * MM, ny - 2.2 * MM, tw + 6 * MM, 8.6 * MM, 2 * MM, stroke=0, fill=1)
    c.setFillColor(INK)
    c.drawCentredString(W / 2, ny, label)
    y = py - num_h

    # corps
    for kind, p, h in ops:
        if kind == "text":
            txt, font, size, col = p
            c.setFont(font, size); c.setFillColor(col)
            c.drawString(PAD, y - 3 * MM, txt)
        elif kind == "item":
            ln, total = p
            c.setFont(F["Sans-Bold"], 9.5); c.setFillColor(INK)
            c.drawString(PAD, y - 3.4 * MM, ln)
            if total:
                c.setFont(F["Mono-Bold"], 9)
                c.drawRightString(W - PAD, y - 3.4 * MM, total)
        elif kind == "rule":
            c.setStrokeColor(LINE); c.setDash(1, 2); c.setLineWidth(0.7)
            c.line(PAD, y - h / 2, W - PAD, y - h / 2)
            c.setDash()
        elif kind == "kv":
            k, v = p
            c.setFont(F["Mono"], 8.5); c.setFillColor(INK)
            c.drawString(PAD, y - 3.4 * MM, k)
            c.setFont(F["Mono-Bold"], 8.5)
            c.drawRightString(W - PAD, y - 3.4 * MM, v)
        elif kind == "total":
            c.setFillColor(INK)
            c.setFont(F["Sans-Bold"], 12)
            c.drawString(PAD, y - 7.5 * MM, "TOTAL")
            c.setFont(F["Sans-Bold"], 17)
            c.drawRightString(W - PAD, y - 7.5 * MM, p)
            c.setStrokeColor(INK); c.setLineWidth(1.4)
            c.line(PAD, y - 1 * MM, W - PAD, y - 1 * MM)
        y -= h

    # pied : merci + bord crénelé
    c.setFillColor(INK)
    c.setFont(F["Sans-Bold"], 11)
    c.drawCentredString(W / 2, y - 5 * MM, "Merci pour votre soutien !")
    c.setFont(F["Mono"], 7); c.setFillColor(MUTED)
    for k, ln in enumerate(foot_names):
        c.drawCentredString(W / 2, y - 9.5 * MM - k * 3.4 * MM, ln)
    c.setFillColor(colors.white)
    tooth = 3 * MM
    x = 0
    p = c.beginPath()
    p.moveTo(0, 0)
    while x < W:
        p.lineTo(x + tooth / 2, 2 * MM)
        p.lineTo(x + tooth, 0)
        x += tooth
    p.close()
    c.setFillColor(SUN)
    c.drawPath(p, stroke=0, fill=1)
    c.rect(0, 0, W, 0.1, stroke=0, fill=0)
    c.showPage()
    c.save()
    return output_path
