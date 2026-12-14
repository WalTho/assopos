"""Export et import complet des données (sauvegarde / transfert vers un autre appareil)."""
import json
from datetime import datetime, date
from extensions import db
from models import Category, Product, ProductIngredient, Client, Sale, SaleItem, Setting


SECRET_SETTINGS = {"admin_password_hash", "staff_password_hash", "smtp_password", "lan_access"}  # propres à cet ordinateur : jamais exportés/importés


def _parse_dt(v):
    """ISO 8601 -> datetime UTC naïf (les dates sont stockées en UTC ; un suffixe Z ou +hh:mm est toléré)."""
    d = datetime.fromisoformat(v.replace("Z", "+00:00"))
    if d.tzinfo is not None:
        from datetime import timezone
        d = d.astimezone(timezone.utc).replace(tzinfo=None)
    return d


def _iso(v):
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    return v


def export_all_data():
    data = {
        "exported_at": datetime.utcnow().isoformat(),
        "version": 1,
        "categories": [],
        "products": [],
        "clients": [],
        "sales": [],
        "settings": [],
    }
    for c in Category.query.all():
        data["categories"].append({
            "id": c.id, "name": c.name, "kind": c.kind,
            "color": c.color, "position": c.position,
        })
    for p in Product.query.all():
        data["products"].append({
            "id": p.id, "name": p.name, "price": p.price,
            "category_id": p.category_id, "stock_enabled": p.stock_enabled,
            "stock_qty": p.stock_qty, "active": p.active,
            "is_event_ticket": p.is_event_ticket, "is_free_price": p.is_free_price, "event_date": p.event_date,
            "cost_price": p.cost_price, "image_url": p.image_url,
            "ingredients": [{"name": i.name, "quantity": i.quantity, "unit": i.unit, "cost": i.cost} for i in p.ingredients],
        })
    for cl in Client.query.all():
        data["clients"].append({
            "id": cl.id, "name": cl.name, "email": cl.email,
            "phone": cl.phone, "notes": cl.notes, "category": cl.category,
            "created_at": _iso(cl.created_at),
        })
    for s in Sale.query.all():
        data["sales"].append({
            "id": s.id, "client_id": s.client_id,
            "created_at": _iso(s.created_at), "completed_at": _iso(s.completed_at),
            "cancelled_at": _iso(s.cancelled_at), "cancel_reason": s.cancel_reason,
            "kitchen_status": s.kitchen_status,
            "kitchen_ready_at": _iso(s.kitchen_ready_at), "kitchen_served_at": _iso(s.kitchen_served_at),
            "cashier_name": s.cashier_name,
            "status": s.status, "payment_method": s.payment_method,
            "subtotal": s.subtotal, "discount_percent": s.discount_percent,
            "total": s.total, "note": s.note, "email_sent": s.email_sent,
            "amount_received": s.amount_received, "change_due": s.change_due,
            "items": [{
                "product_id": i.product_id, "name_snapshot": i.name_snapshot,
                "price_snapshot": i.price_snapshot, "cost_snapshot": i.cost_snapshot, "qty": i.qty,
                "note": i.note, "served": i.served, "served_at": _iso(i.served_at),
            } for i in s.items],
        })
    for st in Setting.query.all():
        if st.key in SECRET_SETTINGS:
            continue  # mots de passe et hash : jamais écrits dans un fichier de sauvegarde
        data["settings"].append({"key": st.key, "value": st.value})
    return data


def import_all_data(data, mode="replace"):
    """mode='replace' efface tout avant d'importer. mode='merge' ajoute à la suite.
    Tout se passe dans UNE transaction : en cas d'erreur (fichier incomplet...),
    l'appelant fait un rollback et rien n'est modifié."""
    if not isinstance(data, dict) or not any(k in data for k in ("categories", "products", "clients", "sales")):
        raise ValueError("fichier non reconnu (ce n'est pas une sauvegarde de la caisse)")
    if mode == "replace":
        SaleItem.query.delete()
        Sale.query.delete()
        ProductIngredient.query.delete()
        Product.query.delete()
        Client.query.delete()
        Category.query.delete()
        # Les réglages existants (dont les mots de passe) sont conservés ;
        # ceux du fichier viennent simplement les remplacer ci-dessous.

    existing_categories = {c.name: c.id for c in Category.query.all()} if mode == "merge" else {}
    cat_map = {}
    for c in data.get("categories", []):
        if mode == "merge" and c["name"] in existing_categories:
            cat_map[c["id"]] = existing_categories[c["name"]]
            continue
        obj = Category(name=c["name"], kind=c.get("kind", "autre"),
                        color=c.get("color", "#999"), position=c.get("position", 0))
        db.session.add(obj)
        db.session.flush()
        cat_map[c["id"]] = obj.id
        existing_categories[c["name"]] = obj.id

    prod_map = {}
    for p in data.get("products", []):
        obj = Product(
            name=p["name"], price=p["price"],
            category_id=cat_map.get(p.get("category_id")),
            stock_enabled=p.get("stock_enabled", False),
            stock_qty=p.get("stock_qty", 0), active=p.get("active", True),
            is_event_ticket=p.get("is_event_ticket", False),
            is_free_price=p.get("is_free_price", False),
            event_date=p.get("event_date"),
            cost_price=p.get("cost_price"),
            image_url=p.get("image_url"),
        )
        db.session.add(obj)
        db.session.flush()
        for ing in p.get("ingredients", []):
            if ing.get("name"):
                db.session.add(ProductIngredient(
                    product_id=obj.id, name=ing["name"],
                    quantity=ing.get("quantity", 1) or 1, unit=ing.get("unit"),
                    cost=ing.get("cost", 0) or 0,
                ))
        prod_map[p["id"]] = obj.id

    client_map = {}
    for cl in data.get("clients", []):
        obj = Client(name=cl["name"], email=cl.get("email"),
                     phone=cl.get("phone"), notes=cl.get("notes"),
                     category=cl.get("category", "client") or "client")
        if cl.get("created_at"):
            obj.created_at = _parse_dt(cl["created_at"])
        db.session.add(obj)
        db.session.flush()
        client_map[cl["id"]] = obj.id

    for s in data.get("sales", []):
        sale = Sale(
            client_id=client_map.get(s.get("client_id")),
            status=s.get("status", "completed"),
            payment_method=s.get("payment_method", "especes"),
            subtotal=s.get("subtotal", s.get("total", 0)),
            discount_percent=s.get("discount_percent", 0),
            total=s.get("total", 0), note=s.get("note"),
            email_sent=s.get("email_sent", False),
            amount_received=s.get("amount_received"), change_due=s.get("change_due"),
            cancel_reason=s.get("cancel_reason"),
            kitchen_status=s.get("kitchen_status", "pending"),
            cashier_name=s.get("cashier_name"),
        )
        if s.get("created_at"):
            sale.created_at = _parse_dt(s["created_at"])
        if s.get("completed_at"):
            sale.completed_at = _parse_dt(s["completed_at"])
        if s.get("cancelled_at"):
            sale.cancelled_at = _parse_dt(s["cancelled_at"])
        if s.get("kitchen_ready_at"):
            sale.kitchen_ready_at = _parse_dt(s["kitchen_ready_at"])
        if s.get("kitchen_served_at"):
            sale.kitchen_served_at = _parse_dt(s["kitchen_served_at"])
        db.session.add(sale)
        db.session.flush()
        for i in s.get("items", []):
            new_item = SaleItem(
                sale_id=sale.id,
                product_id=prod_map.get(i.get("product_id")),
                name_snapshot=i["name_snapshot"],
                price_snapshot=i["price_snapshot"],
                cost_snapshot=i.get("cost_snapshot"),
                qty=i["qty"],
                note=i.get("note"),
                served=i.get("served", False),
            )
            if i.get("served_at"):
                new_item.served_at = _parse_dt(i["served_at"])
            db.session.add(new_item)

    for st in data.get("settings", []):
        if st["key"] in SECRET_SETTINGS:
            continue
        row = db.session.get(Setting, st["key"])
        if row:
            row.value = st.get("value")
        else:
            db.session.add(Setting(key=st["key"], value=st.get("value")))

    db.session.commit()
    return {
        "categories": len(data.get("categories", [])),
        "products": len(data.get("products", [])),
        "clients": len(data.get("clients", [])),
        "sales": len(data.get("sales", [])),
    }
