"""Modèles de données pour l'application de point de vente (POS)."""
from datetime import datetime
from extensions import db
from utils.tz import iso_utc


class Category(db.Model):
    __tablename__ = "categories"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False, unique=True)
    kind = db.Column(db.String(20), nullable=False, default="boisson")  # boisson, nourriture, evenement, autre
    color = db.Column(db.String(20), default="#6c5ce7")
    position = db.Column(db.Integer, default=0)

    products = db.relationship("Product", backref="category", lazy=True)

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "kind": self.kind,
            "color": self.color,
            "position": self.position,
        }


class Product(db.Model):
    __tablename__ = "products"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    price = db.Column(db.Float, nullable=False, default=0.0)
    category_id = db.Column(db.Integer, db.ForeignKey("categories.id"), nullable=True)
    stock_enabled = db.Column(db.Boolean, default=False)
    stock_qty = db.Column(db.Integer, default=0)
    active = db.Column(db.Boolean, default=True)
    is_event_ticket = db.Column(db.Boolean, default=False)
    is_free_price = db.Column(db.Boolean, default=False)  # montant demandé à chaque vente (don, prix libre)
    event_date = db.Column(db.String(40), nullable=True)
    cost_price = db.Column(db.Float, nullable=True)  # prix d'achat ; recalculé auto. si des ingrédients sont détaillés
    image_url = db.Column(db.String(300), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    ingredients = db.relationship(
        "ProductIngredient", backref="product", lazy=True,
        cascade="all, delete-orphan", order_by="ProductIngredient.id",
    )

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "price": self.price,
            "category_id": self.category_id,
            "category_name": self.category.name if self.category else None,
            "category_color": self.category.color if self.category else "#999",
            "stock_enabled": self.stock_enabled,
            "stock_qty": self.stock_qty,
            "active": self.active,
            "is_event_ticket": self.is_event_ticket,
            "is_free_price": self.is_free_price,
            "event_date": self.event_date,
            "cost_price": self.cost_price,
            "image_url": self.image_url,
            "ingredients": [i.to_dict() for i in self.ingredients],
        }


class ProductIngredient(db.Model):
    """Détail (interne, jamais montré au client) du coût d'achat des ingrédients
    d'un plat préparé — option avancée pour affiner la marge dans les rapports,
    et permettre un cumul par ingrédient (ex. "combien de saucisses vendues")."""
    __tablename__ = "product_ingredients"
    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey("products.id"), nullable=False)
    name = db.Column(db.String(120), nullable=False)
    quantity = db.Column(db.Float, nullable=False, default=1.0)  # quantité utilisée pour UNE portion
    unit = db.Column(db.String(20), nullable=True)  # ex: pièce, g, cl — libre, optionnel
    cost = db.Column(db.Float, nullable=False, default=0.0)  # coût pour cette quantité (une portion)

    def to_dict(self):
        return {"id": self.id, "name": self.name, "quantity": self.quantity, "unit": self.unit, "cost": self.cost}


class Client(db.Model):
    __tablename__ = "clients"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    email = db.Column(db.String(200), nullable=True)
    phone = db.Column(db.String(50), nullable=True)
    notes = db.Column(db.Text, nullable=True)
    category = db.Column(db.String(20), nullable=False, default="client")  # client, staff, artiste
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    sales = db.relationship("Sale", backref="client", lazy=True)

    def to_dict(self):
        total_spent = sum(s.total for s in self.sales if s.status == "completed")
        return {
            "id": self.id,
            "name": self.name,
            "email": self.email,
            "phone": self.phone,
            "notes": self.notes,
            "category": self.category,
            "nb_achats": len([s for s in self.sales if s.status == "completed"]),
            "total_depense": round(total_spent, 2),
        }


class Sale(db.Model):
    __tablename__ = "sales"
    id = db.Column(db.Integer, primary_key=True)
    client_id = db.Column(db.Integer, db.ForeignKey("clients.id"), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    completed_at = db.Column(db.DateTime, nullable=True)
    cancelled_at = db.Column(db.DateTime, nullable=True)
    status = db.Column(db.String(20), default="completed")  # completed, parked, cancelled
    cancel_reason = db.Column(db.String(300), nullable=True)
    kitchen_status = db.Column(db.String(20), default="pending")  # pending, ready, served
    kitchen_ready_at = db.Column(db.DateTime, nullable=True)
    kitchen_served_at = db.Column(db.DateTime, nullable=True)
    cashier_name = db.Column(db.String(80), nullable=True)  # bénévole qui a encaissé (déclaratif, sans mot de passe)
    payment_method = db.Column(db.String(30), default="especes")
    subtotal = db.Column(db.Float, default=0.0)  # avant réduction
    discount_percent = db.Column(db.Float, default=0.0)
    total = db.Column(db.Float, default=0.0)
    note = db.Column(db.String(300), nullable=True)
    email_sent = db.Column(db.Boolean, default=False)
    amount_received = db.Column(db.Float, nullable=True)
    change_due = db.Column(db.Float, nullable=True)

    items = db.relationship("SaleItem", backref="sale", lazy=True, cascade="all, delete-orphan")

    def to_dict(self, include_items=True):
        d = {
            "id": self.id,
            "client_id": self.client_id,
            "client_name": self.client.name if self.client else None,
            "created_at": iso_utc(self.created_at),
            "completed_at": iso_utc(self.completed_at),
            "cancelled_at": iso_utc(self.cancelled_at),
            "status": self.status,
            "cancel_reason": self.cancel_reason,
            "kitchen_status": self.kitchen_status,
            "kitchen_ready_at": iso_utc(self.kitchen_ready_at),
            "kitchen_served_at": iso_utc(self.kitchen_served_at),
            "cashier_name": self.cashier_name,
            "payment_method": self.payment_method,
            "subtotal": round(self.subtotal, 2) if self.subtotal is not None else round(self.total, 2),
            "discount_percent": self.discount_percent or 0,
            "total": round(self.total, 2),
            "note": self.note,
            "email_sent": self.email_sent,
            "amount_received": self.amount_received,
            "change_due": self.change_due,
        }
        if include_items:
            d["items"] = [i.to_dict() for i in self.items]
        return d


class SaleItem(db.Model):
    __tablename__ = "sale_items"
    id = db.Column(db.Integer, primary_key=True)
    sale_id = db.Column(db.Integer, db.ForeignKey("sales.id"), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey("products.id"), nullable=True)
    name_snapshot = db.Column(db.String(200), nullable=False)
    price_snapshot = db.Column(db.Float, nullable=False)
    cost_snapshot = db.Column(db.Float, nullable=True)  # prix d'achat au moment de la vente
    qty = db.Column(db.Integer, nullable=False, default=1)
    note = db.Column(db.String(200), nullable=True)  # ex. "sans oignons", "à emporter"
    served = db.Column(db.Boolean, default=False)  # remis au client (vue groupée cuisine, ex. BBQ)
    served_at = db.Column(db.DateTime, nullable=True)

    product = db.relationship("Product", lazy=True)

    def to_dict(self):
        return {
            "id": self.id,
            "product_id": self.product_id,
            "name": self.name_snapshot,
            "price": self.price_snapshot,
            "cost": self.cost_snapshot,
            "qty": self.qty,
            "note": self.note,
            "served": self.served,
            "served_at": iso_utc(self.served_at),
            "event_date": self.product.event_date if (self.product and self.product.is_event_ticket) else None,
            "subtotal": round(self.price_snapshot * self.qty, 2),
            "margin": round((self.price_snapshot - self.cost_snapshot) * self.qty, 2) if self.cost_snapshot is not None else None,
        }


class Setting(db.Model):
    __tablename__ = "settings"
    key = db.Column(db.String(80), primary_key=True)
    value = db.Column(db.Text, nullable=True)


DEFAULT_SETTINGS = {
    "asso_name": "Mon Association",
    "asso_address": "",
    "currency_symbol": "€",
    "smtp_host": "",
    "smtp_port": "587",
    "smtp_user": "",
    "smtp_password": "",
    "smtp_use_tls": "1",
    "smtp_from": "",
    "smtp_from_name": "",
    "kitchen_category_ids": "",  # ids de catégories séparés par des virgules, ex: "2,5"
    "auto_backup_minutes": "30",  # 0 = désactivé
    "volunteer_names": "",  # un nom par ligne, pour le sélecteur "qui encaisse"
    "theme": "auto",  # auto (préférence du système), light, ink ou graphite
    "fullscreen_button_enabled": "1",  # afficher le bouton plein écran (caisse + cuisine)
    "admin_password_hash": "",  # vide = authentification désactivée (accès libre)
    "staff_password_hash": "",  # vide = seul le mot de passe admin fonctionne
    "lan_access": "0",  # 1 = écoute sur le réseau local (téléphones/tablettes) au prochain démarrage ; exige un mot de passe admin
}
