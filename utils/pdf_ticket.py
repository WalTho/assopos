"""Génération d'un ticket / facture PDF pour une vente."""
import os
from utils.tz import utc_to_local
from reportlab.lib.pagesizes import mm
from reportlab.lib.units import mm as MM
from reportlab.pdfgen import canvas
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
)
from reportlab.lib import colors
from reportlab.lib.pagesizes import A5
from xml.sax.saxutils import escape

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


def generate_ticket_pdf(sale, settings, output_path):
    """Génère un PDF récapitulatif de vente (facture / ticket) au format A5."""
    doc = SimpleDocTemplate(
        output_path, pagesize=A5,
        leftMargin=14 * MM, rightMargin=14 * MM,
        topMargin=14 * MM, bottomMargin=14 * MM,
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "TitleAsso", parent=styles["Title"], fontSize=16, spaceAfter=2,
    )
    small = ParagraphStyle("Small", parent=styles["Normal"], fontSize=8, textColor=colors.grey)
    normal = styles["Normal"]

    story = []

    asso_name = settings.get("asso_name", "Association")
    asso_address = settings.get("asso_address", "")
    currency = settings.get("currency_symbol", "€")

    story.append(Paragraph(escape(asso_name), title_style))
    if asso_address:
        story.append(Paragraph(escape(asso_address), small))
    story.append(Spacer(1, 8))

    story.append(Paragraph(f"Ticket n°{sale.id}", styles["Heading2"]))
    # Les dates sont stockées en UTC : on affiche l'heure locale du serveur.
    when = sale.completed_at or sale.created_at
    when = utc_to_local(when)
    date_str = when.strftime("%d/%m/%Y %H:%M")
    story.append(Paragraph(f"Date : {date_str}", normal))
    if sale.client:
        story.append(Paragraph(f"Client : {escape(sale.client.name)}", normal))
    story.append(Paragraph(f"Paiement : {PAYMENT_LABELS.get(sale.payment_method, sale.payment_method)}", normal))
    story.append(Spacer(1, 10))

    data = [["Article", "Qté", "PU", "Total"]]
    note_style = ParagraphStyle("ItemNote", parent=styles["Normal"], fontSize=7.5, textColor=colors.grey, leading=9)
    for item in sale.items:
        name_cell = item.name_snapshot
        event_label = _event_label(item)
        if item.note or event_label:
            extra = ""
            if event_label:
                extra += f"<br/><i>Évènement : {escape(event_label)}</i>"
            if item.note:
                extra += f"<br/><i>Note : {escape(item.note)}</i>"
            name_cell = Paragraph(f"{escape(item.name_snapshot)}{extra}", note_style)
        data.append([
            name_cell,
            str(item.qty),
            f"{item.price_snapshot:.2f} {currency}",
            f"{item.price_snapshot * item.qty:.2f} {currency}",
        ])
    subtotal = sale.subtotal if sale.subtotal is not None else sale.total
    if sale.discount_percent:
        data.append(["", "", "Sous-total", f"{subtotal:.2f} {currency}"])
        data.append(["", "", f"Réduction ({sale.discount_percent:.0f}%)", f"-{(subtotal - sale.total):.2f} {currency}"])
    data.append(["", "", "TOTAL", f"{sale.total:.2f} {currency}"])

    table = Table(data, colWidths=[70 * MM, 15 * MM, 30 * MM, 30 * MM])
    table.setStyle(TableStyle([
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("LINEBELOW", (0, 0), (-1, 0), 0.75, colors.black),
        ("LINEABOVE", (0, -1), (-1, -1), 0.75, colors.black),
        ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
        ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(table)

    if sale.payment_method == "especes" and sale.amount_received is not None:
        story.append(Spacer(1, 8))
        cash_data = [
            ["Montant reçu", f"{sale.amount_received:.2f} {currency}"],
            ["Monnaie rendue", f"{sale.change_due:.2f} {currency}"],
        ]
        cash_table = Table(cash_data, colWidths=[100 * MM, 45 * MM])
        cash_table.setStyle(TableStyle([
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
            ("TOPPADDING", (0, 0), (-1, -1), 2),
        ]))
        story.append(cash_table)

    story.append(Spacer(1, 16))
    story.append(Paragraph("Merci pour votre soutien !", small))

    doc.build(story)
    return output_path
