"""Remplit la base avec des données de DÉMONSTRATION (entièrement fictives).

Usage :
    python seed_demo.py            # ne fait rien si la base contient déjà des produits ou des ventes
    python seed_demo.py --force    # sauvegarde la base actuelle (instance/backups/), la vide, puis re-remplit

Aucune donnée réelle : association, clients, e-mails et téléphones sont inventés
(adresses en example.org / numéros factices). Aucun e-mail n'est envoyé.
Les dates des ventes sont relatives à "maintenant" (6 derniers jours), pour que
l'écran Cuisine, En attente et Rapports soient vivants à n'importe quelle date.
"""
import os
import random
import shutil
import sys
from datetime import datetime, timedelta

from app import app, db, DB_PATH, BACKUPS_DIR
from models import (
    Category, Product, ProductIngredient, Client, Sale, SaleItem, Setting,
)

RNG = random.Random(2026)


def set_setting(key, value):
    row = db.session.get(Setting, key)
    if row:
        row.value = value
    else:
        db.session.add(Setting(key=key, value=value))


def already_populated():
    return Product.query.count() > 0 or Sale.query.count() > 0 or Client.query.count() > 0


def wipe():
    """Sauvegarde puis vide les tables métier (les réglages sont conservés)."""
    if os.path.exists(DB_PATH):
        import sqlite3
        os.makedirs(BACKUPS_DIR, exist_ok=True)
        dest = os.path.join(BACKUPS_DIR, f"pos_avant_demo_{datetime.utcnow():%Y%m%d_%H%M%S}.db")
        src = sqlite3.connect(DB_PATH)
        dst = sqlite3.connect(dest)
        with dst:
            src.backup(dst)
        src.close()
        dst.close()
        print(f"Sauvegarde de la base actuelle : {dest}")
    SaleItem.query.delete()
    Sale.query.delete()
    ProductIngredient.query.delete()
    Product.query.delete()
    Client.query.delete()
    Category.query.delete()
    db.session.commit()


def get_category(name, kind, color, position):
    c = Category.query.filter_by(name=name).first()
    if not c:
        c = Category(name=name)
        db.session.add(c)
    c.kind, c.color, c.position = kind, color, position
    db.session.flush()
    return c


def seed():
    boissons = get_category("Boissons", "boisson", "#0984e3", 1)
    food = get_category("Nourriture", "nourriture", "#e17055", 2)
    events = get_category("Évènements", "evenement", "#6c5ce7", 3)

    # (nom, prix, catégorie, stock initial ou None, prix d'achat, options)
    catalogue = [
        ("Café", 1.00, boissons, None, 0.15, {}),
        ("Thé / infusion", 1.20, boissons, None, 0.12, {}),
        ("Eau plate 50 cl", 1.00, boissons, 60, 0.25, {}),
        ("Eau gazeuse 50 cl", 1.20, boissons, 48, 0.30, {}),
        ("Jus de pomme local", 2.00, boissons, 40, 0.85, {}),
        ("Limonade artisanale", 2.50, boissons, 36, 0.90, {}),
        ("Bière blonde 33 cl", 3.00, boissons, 90, 1.10, {}),
        ("Bière IPA 33 cl", 3.50, boissons, 60, 1.40, {}),
        ("Vin chaud", 2.50, boissons, None, 0.70, {}),
        ("Sandwich jambon-beurre", 4.00, food, 30, 1.60, {}),
        ("Crêpe sucre", 2.00, food, None, 0.35, {}),
        ("Crêpe chocolat", 2.50, food, None, 0.55, {}),
        ("Saucisse-frites", 5.00, food, None, None, {"ingredients": [
            ("Saucisse", 1, "pièce", 0.90), ("Frites", 150, "g", 0.35), ("Pain", 1, "pièce", 0.25)]}),
        ("Hot-dog", 3.50, food, None, None, {"ingredients": [
            ("Saucisse", 1, "pièce", 0.90), ("Pain", 1, "pièce", 0.25), ("Moutarde", 1, "portion", 0.05)]}),
        ("Part de gâteau maison", 2.00, food, 24, 0.50, {}),
        ("Soupe de potiron", 3.00, food, 10, 0.80, {}),
        ("Entrée concert — 20 déc.", 8.00, events, 120, None, {"is_event_ticket": True, "event_date": "2026-12-20"}),
        ("Entrée tarif réduit — 20 déc.", 5.00, events, 40, None, {"is_event_ticket": True, "event_date": "2026-12-20"}),
        ("Atelier cuisine enfants", 6.00, events, 12, 1.50, {"is_event_ticket": True, "event_date": "2026-12-19"}),
        ("Ticket de tombola", 1.00, events, None, 0.05, {}),
        ("Don libre", 0.00, events, None, None, {"is_free_price": True}),
        ("Galette des rois (janvier)", 2.50, food, None, 0.60, {"active": False}),
    ]
    products = {}
    for name, price, cat, stock, cost, opt in catalogue:
        p = Product(
            name=name, price=price, category_id=cat.id,
            stock_enabled=stock is not None, stock_qty=stock or 0,
            cost_price=cost, active=opt.get("active", True),
            is_event_ticket=opt.get("is_event_ticket", False),
            is_free_price=opt.get("is_free_price", False),
            event_date=opt.get("event_date"),
        )
        db.session.add(p)
        db.session.flush()
        ings = opt.get("ingredients")
        if ings:
            for iname, qty, unit, cost_i in ings:
                db.session.add(ProductIngredient(product_id=p.id, name=iname, quantity=qty, unit=unit, cost=cost_i))
            p.cost_price = round(sum(i[3] for i in ings), 4)
        products[name] = p
    db.session.flush()

    client_rows = [
        ("Lucie Marchand", "client", "lucie.marchand@example.org", "06 00 00 01 12", "Adhérente depuis 2024."),
        ("Antoine Berthier", "client", "antoine.berthier@example.org", None, None),
        ("Sofia Benali", "client", "sofia.benali@example.org", "06 00 00 02 34", "Allergique aux arachides."),
        ("Mathis Roussel", "client", None, "06 00 00 03 56", None),
        ("Élodie Fontaine", "staff", "elodie.fontaine@example.org", None, "Bénévole bar."),
        ("Paul Gauthier", "staff", None, "06 00 00 04 78", "Responsable cuisine."),
        ("Les Cordes Sensibles", "artiste", "contact@cordes-sensibles.example.org", None, "Groupe invité du concert du 20 décembre."),
        ("Hélène Vidal", "client", "helene.vidal@example.org", "06 00 00 05 90", None),
    ]
    clients = []
    for name, cat, email, phone, notes in client_rows:
        c = Client(name=name, category=cat, email=email, phone=phone, notes=notes,
                   created_at=datetime.utcnow() - timedelta(days=RNG.randint(8, 120)))
        db.session.add(c)
        clients.append(c)
    db.session.flush()

    volunteers = ["Camille", "Léo", "Inès", "Hugo", "Manon"]
    now = datetime.utcnow().replace(microsecond=0)

    def P(name):
        return products[name]

    # Paniers types : (poids, [(produit, quantité), ...])
    baskets = [
        (10, [("Café", 1)]),
        (6, [("Café", 2), ("Part de gâteau maison", 1)]),
        (6, [("Bière blonde 33 cl", 2)]),
        (5, [("Bière IPA 33 cl", 1), ("Bière blonde 33 cl", 1)]),
        (5, [("Saucisse-frites", 1), ("Eau plate 50 cl", 1)]),
        (5, [("Saucisse-frites", 2), ("Limonade artisanale", 2)]),
        (5, [("Hot-dog", 1), ("Jus de pomme local", 1)]),
        (4, [("Crêpe sucre", 2), ("Vin chaud", 1)]),
        (4, [("Crêpe chocolat", 1), ("Thé / infusion", 1)]),
        (4, [("Sandwich jambon-beurre", 1), ("Eau gazeuse 50 cl", 1)]),
        (3, [("Entrée concert — 20 déc.", 2)]),
        (2, [("Entrée tarif réduit — 20 déc.", 1)]),
        (2, [("Atelier cuisine enfants", 1), ("Jus de pomme local", 1)]),
        (3, [("Ticket de tombola", 5)]),
        (2, [("Vin chaud", 2), ("Part de gâteau maison", 2)]),
        (2, [("Soupe de potiron", 1)]),
    ]

    def pick_basket():
        total = sum(w for w, _ in baskets)
        r = RNG.uniform(0, total)
        acc = 0
        for w, items in baskets:
            acc += w
            if r <= acc:
                return items
        return baskets[0][1]

    food_ids = {p.id for p in products.values() if p.category_id == food.id}
    notes_pool = {"Saucisse-frites": ["sans moutarde", "bien cuite"], "Hot-dog": ["sans oignons"],
                  "Sandwich jambon-beurre": ["à emporter"], "Crêpe sucre": ["à emporter"]}
    stock_left = {p.id: p.stock_qty for p in products.values() if p.stock_enabled}

    def make_sale(created, items, status="completed", payment=None, client=None, discount=0.0,
                  cashier=None, kitchen=None, note=None, cancel_reason=None):
        """kitchen = None | ("pending",) | ("ready", minutes_ago) | ("served", prep_min)."""
        sale = Sale(client_id=client.id if client else None, status=status, created_at=created,
                    payment_method=payment or RNG.choice(["especes", "especes", "carte", "carte", "especes"]),
                    discount_percent=discount, cashier_name=cashier or RNG.choice(volunteers), note=note)
        db.session.add(sale)
        db.session.flush()
        sub = 0.0
        has_food = False
        for prod, qty, price, item_note in items:
            db.session.add(SaleItem(sale_id=sale.id, product_id=prod.id, name_snapshot=prod.name,
                                    price_snapshot=price, cost_snapshot=prod.cost_price, qty=qty, note=item_note))
            sub += price * qty
            has_food = has_food or prod.id in food_ids
            if status in ("completed", "cancelled") and prod.id in stock_left:
                stock_left[prod.id] -= qty
                if status == "cancelled":
                    stock_left[prod.id] += qty
        sale.subtotal = round(sub, 2)
        sale.total = round(sub * (1 - discount / 100), 2)
        if status in ("completed", "cancelled"):
            sale.completed_at = created + timedelta(seconds=RNG.randint(20, 90))
            if sale.payment_method == "especes" and sale.total > 0:
                received = float(int(sale.total // 5 + 1) * 5) if sale.total % 5 else sale.total
                if RNG.random() < 0.7:
                    sale.amount_received = round(received, 2)
                    sale.change_due = round(received - sale.total, 2)
        if status == "cancelled":
            sale.cancelled_at = sale.completed_at + timedelta(minutes=2)
            sale.cancel_reason = cancel_reason
        if has_food and kitchen:
            sale.kitchen_status = kitchen[0]
            if kitchen[0] == "ready":
                sale.kitchen_ready_at = now - timedelta(minutes=kitchen[1])
            if kitchen[0] == "served":
                sale.kitchen_ready_at = created + timedelta(minutes=kitchen[1])
                sale.kitchen_served_at = sale.kitchen_ready_at + timedelta(minutes=RNG.randint(1, 3))
                for it in sale.items:
                    if it.product_id in food_ids:
                        it.served, it.served_at = True, sale.kitchen_served_at
        elif has_food:
            # Ventes anciennes : la commande a été servie depuis longtemps.
            sale.kitchen_status = "served"
            sale.kitchen_ready_at = created + timedelta(minutes=RNG.randint(3, 11))
            sale.kitchen_served_at = sale.kitchen_ready_at + timedelta(minutes=RNG.randint(1, 3))
        return sale

    def lines(basket):
        out = []
        for name, qty in basket:
            p = P(name)
            note = RNG.choice(notes_pool[name]) if name in notes_pool and RNG.random() < 0.25 else None
            out.append((p, qty, p.price, note))
        return out

    # --- ventes encaissées sur les 6 derniers jours
    per_day = {5: 3, 4: 3, 3: 4, 2: 5, 1: 13, 0: 8}
    for back, count in per_day.items():
        day = (now - timedelta(days=back)).replace(hour=0, minute=0, second=0)
        times = []
        for _ in range(count):
            if back == 0:
                t = now - timedelta(minutes=RNG.randint(45, 300))
            else:
                t = day + timedelta(hours=RNG.randint(10, 19), minutes=RNG.randint(0, 59))
            times.append(t)
        for t in sorted(times):
            basket = pick_basket()
            client = RNG.choice(clients) if RNG.random() < 0.3 else None
            discount = 100.0 if (client and client.category == "artiste") else (10.0 if RNG.random() < 0.06 else 0.0)
            make_sale(t, lines(basket), client=client, discount=discount)

    # Un don à prix libre
    don = P("Don libre")
    make_sale(now - timedelta(days=1, hours=2), [(don, 1, 20.0, None)], payment="carte", client=clients[0])

    # Deux ventes annulées (erreur de caisse)
    make_sale(now - timedelta(days=1, hours=5), lines([("Bière blonde 33 cl", 3)]), status="cancelled",
              cancel_reason="Erreur de saisie (client reparti)")
    make_sale(now - timedelta(hours=6), lines([("Hot-dog", 2)]), status="cancelled", cancel_reason="Doublon")

    # --- cuisine du jour : 3 commandes à préparer (dont une en retard), 2 prêtes
    make_sale(now - timedelta(minutes=2), lines([("Saucisse-frites", 2), ("Limonade artisanale", 1)]),
              kitchen=("pending",), cashier="Camille", client=clients[1])
    make_sale(now - timedelta(minutes=9), [(P("Hot-dog"), 1, 3.5, "sans oignons"), (P("Crêpe sucre"), 2, 2.0, None)],
              kitchen=("pending",), cashier="Léo")
    make_sale(now - timedelta(minutes=19), lines([("Sandwich jambon-beurre", 2), ("Eau plate 50 cl", 2)]),
              kitchen=("pending",), cashier="Inès", client=clients[7])
    make_sale(now - timedelta(minutes=14), lines([("Saucisse-frites", 1), ("Bière IPA 33 cl", 1)]),
              kitchen=("ready", 3), cashier="Hugo")
    make_sale(now - timedelta(minutes=16), lines([("Crêpe chocolat", 1), ("Café", 1)]),
              kitchen=("ready", 1), cashier="Manon")

    # --- 3 tickets en attente (dont une précommande payée à l'arrivée, une commande cuisine)
    make_sale(now - timedelta(minutes=35), lines([("Entrée concert — 20 déc.", 4), ("Vin chaud", 2)]),
              status="parked", client=clients[3], cashier="Camille", payment="especes")
    make_sale(now - timedelta(minutes=12), lines([("Saucisse-frites", 3), ("Bière blonde 33 cl", 3)]),
              status="parked", cashier="Léo", client=clients[4], kitchen=("pending",),
              note="Table du fond — règle à la fin du repas")
    make_sale(now - timedelta(minutes=5), lines([("Café", 4), ("Part de gâteau maison", 4)]),
              status="parked", cashier="Inès")
    # Stock restant cohérent avec les ventes ; une rupture visible en caisse
    for pid, left in stock_left.items():
        p = db.session.get(Product, pid)
        p.stock_qty = max(0, left)
    P("Soupe de potiron").stock_qty = 0

    # Réglages de démonstration
    set_setting("asso_name", "Les Amis du Pré-Vert")
    set_setting("asso_address", "Salle des fêtes — 12 place de la Mairie, 00000 Villeneuve-sur-Exemple")
    set_setting("volunteer_names", "\n".join(volunteers))
    set_setting("kitchen_category_ids", str(food.id))
    db.session.commit()


def main():
    force = "--force" in sys.argv
    with app.app_context():
        if already_populated():
            if not force:
                print("La base contient déjà des données : rien n'a été modifié. "
                      "Utilisez --force pour la sauvegarder, la vider et la re-remplir.")
                return 0
            wipe()
        seed()
        print(f"Données de démonstration créées : {Product.query.count()} produits, "
              f"{Client.query.count()} clients, {Sale.query.count()} tickets "
              f"({Sale.query.filter_by(status='completed').count()} encaissés, "
              f"{Sale.query.filter_by(status='parked').count()} en attente, "
              f"{Sale.query.filter_by(status='cancelled').count()} annulés).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
