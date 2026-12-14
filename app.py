import os
import io
import json
import queue
import secrets
import socket
import subprocess
import sys
import shutil
import threading
import time
from functools import wraps
from datetime import datetime, timedelta

from flask import (
    Flask, render_template, request, jsonify, send_file, redirect,
    url_for, flash, abort, Response, session
)
from werkzeug.security import generate_password_hash, check_password_hash
from sqlalchemy import event
from sqlalchemy.engine import Engine

from extensions import db
from models import Category, Product, ProductIngredient, Client, Sale, SaleItem, Setting, DEFAULT_SETTINGS
from utils.pdf_ticket import generate_ticket_pdf
from utils.email_sender import send_ticket_email
from utils.tz import utc_to_local, local_to_utc, local_day_range_utc, iso_utc, local_now
from utils.export_import import export_all_data, import_all_data

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
# Dossier des données (base, sauvegardes, tickets PDF). Par défaut : à côté du code ;
# POS_DATA_DIR permet de le déplacer (utilisé par la version exécutable, voir launcher.py).
DATA_DIR = os.environ.get("POS_DATA_DIR") or BASE_DIR
INSTANCE_DIR = os.path.join(DATA_DIR, "instance")
TICKETS_DIR = os.path.join(DATA_DIR, "tickets")
os.makedirs(INSTANCE_DIR, exist_ok=True)
os.makedirs(TICKETS_DIR, exist_ok=True)

def _get_or_create_secret_key():
    """Génère une clé secrète aléatoire au premier lancement et la réutilise
    ensuite, pour éviter d'invalider les sessions à chaque redémarrage tout en
    remplaçant la valeur par défaut non sécurisée."""
    key_path = os.path.join(INSTANCE_DIR, ".secret_key")
    if os.path.exists(key_path):
        with open(key_path, "r") as f:
            return f.read().strip()
    key = secrets.token_hex(32)
    with open(key_path, "w") as f:
        f.write(key)
    return key


app = Flask(__name__)


def _asset_version():
    """Empreinte des fichiers statiques : change dès qu'un fichier change, ce qui permet de les garder en cache."""
    import hashlib
    h = hashlib.sha1()
    for folder, _dirs, files in sorted(os.walk(app.static_folder)):
        for name in sorted(files):
            path = os.path.join(folder, name)
            h.update(f"{os.path.relpath(path, app.static_folder)}:{os.path.getsize(path)}:{int(os.path.getmtime(path))}".encode())
    return h.hexdigest()[:10]


# Les fichiers statiques sont référencés avec ?v=<empreinte> : le navigateur les garde en cache
# (pas de re-validation à chaque page), et les récupère dès qu'ils changent.
app.config["SEND_FILE_MAX_AGE_DEFAULT"] = timedelta(days=365)
ASSET_VERSION = _asset_version()


@app.url_defaults
def _version_static(endpoint, values):
    if endpoint == "static":
        values["v"] = ASSET_VERSION
app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{os.path.join(INSTANCE_DIR, 'pos.db')}"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.secret_key = os.environ.get("POS_SECRET_KEY") or _get_or_create_secret_key()
# Sessions longue durée : une fois connecté, un appareil reste connecté (pas de
# reconnexion à chaque service) — le "verrouillage" de caisse est une fonctionnalité
# séparée, purement côté navigateur, qui ne détruit pas la session.
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(days=365)
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024  # 16 Mo : images produits et fichiers d'import
db.init_app(app)


# Mode WAL (Write-Ahead Logging) : plusieurs caisses peuvent écrire dans la base
# quasi simultanément sans se bloquer mutuellement ("database is locked"), ce que
# le mode SQLite par défaut ne permet pas bien. busy_timeout fait patienter
# quelques secondes une écriture concurrente plutôt que d'échouer immédiatement.
@event.listens_for(Engine, "connect")
def _set_sqlite_pragma(dbapi_connection, connection_record):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA busy_timeout=5000")
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


# ---------------------------------------------------------------- helpers --
def get_settings():
    rows = Setting.query.all()
    s = dict(DEFAULT_SETTINGS)
    for r in rows:
        s[r.key] = r.value
    return s


def _categories_data():
    return [c.to_dict() for c in Category.query.order_by(Category.position, Category.name).all()]


def _products_data(active_only=False):
    q = Product.query
    if active_only:
        q = q.filter_by(active=True)
    return [p.to_dict() for p in q.order_by(Product.name).all()]


def _clients_data(search=""):
    search = (search or "").strip().lower()
    q = Client.query
    if search:
        q = q.filter(Client.name.ilike(f"%{search}%"))
    return [c.to_dict() for c in q.order_by(Client.name).all()]


def _parked_data():
    return [s.to_dict() for s in Sale.query.filter_by(status="parked").order_by(Sale.created_at.desc()).all()]


def ensure_settings_defaults():
    existing = {r.key for r in Setting.query.all()}
    for k, v in DEFAULT_SETTINGS.items():
        if k not in existing:
            db.session.add(Setting(key=k, value=v))
    db.session.commit()


@app.context_processor
def inject_globals():
    s = get_settings()
    return {
        "asso_name": s.get("asso_name", "Association"),
        "theme": ("ink" if s.get("theme") == "dark" else s.get("theme", "auto")) if s.get("theme") in ("light", "dark", "ink", "graphite", "auto") else "auto",
        "auth_enabled": bool(s.get("admin_password_hash")),
        "session_role": session.get("role"),
        "parked_count": Sale.query.filter_by(status="parked").count(),
    }


# ----------------------------------------------------------------- erreurs --
def _json_error(message, status):
    return jsonify({"error": message}), status


@app.errorhandler(404)
def _handle_404(e):
    if request.path.startswith("/api/"):
        return _json_error("Élément introuvable.", 404)
    return render_template("error.html", code=404, message="Cette page n'existe pas."), 404


@app.errorhandler(413)
def _handle_413(e):
    return _json_error("Fichier trop volumineux (16 Mo maximum).", 413)


@app.errorhandler(500)
def _handle_500(e):
    db.session.rollback()
    if request.path.startswith("/api/"):
        return _json_error("Erreur interne du serveur. Réessayez ou consultez le journal du serveur.", 500)
    return render_template("error.html", code=500, message="Une erreur est survenue côté serveur."), 500


def _payload():
    """Corps JSON de la requête, ou {} s'il est absent ou invalide."""
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def _clean_name(data, current=None, label="Le nom"):
    name = data.get("name", current)
    name = (name or "").strip() if isinstance(name, str) else ""
    if not name:
        raise ValueError(f"{label} est requis.")
    return name


def _number(value, label, minimum=0.0, default=0.0):
    try:
        v = float(value) if value not in (None, "") else default
    except (TypeError, ValueError):
        raise ValueError(f"{label} : valeur invalide.")
    if v < minimum:
        raise ValueError(f"{label} ne peut pas être négatif.")
    return v


@app.errorhandler(ValueError)
def _handle_value_error(e):
    db.session.rollback()
    return _json_error(str(e), 400)


# ------------------------------------------------------------------- auth --
def _password_hashes():
    s = get_settings()
    return s.get("admin_password_hash") or "", s.get("staff_password_hash") or ""


def _auth_enabled():
    admin_hash, _ = _password_hashes()
    return bool(admin_hash)


def login_required(min_role="staff"):
    """Protège une route. Tant qu'aucun mot de passe admin n'a été configuré
    dans Paramètres, l'accès reste libre (comportement actuel préservé) — la
    protection s'active automatiquement dès qu'un mot de passe est défini."""
    def decorator(f):
        @wraps(f)
        def wrapped(*args, **kwargs):
            if not _auth_enabled():
                return f(*args, **kwargs)
            role = session.get("role")
            is_api = request.path.startswith("/api/")
            if not role:
                if is_api:
                    return jsonify({"error": "Authentification requise."}), 401
                return redirect(url_for("login_page", next=request.path))
            if min_role == "admin" and role != "admin":
                if is_api:
                    return jsonify({"error": "Réservé aux administrateurs."}), 403
                # Déjà connecté (en staff) mais rôle insuffisant : on renvoie à la
                # caisse plutôt que vers /login, pour éviter une boucle de
                # redirection (le mot de passe staff ne débloquera jamais l'accès).
                return redirect(url_for("pos_screen"))
            return f(*args, **kwargs)
        return wrapped
    return decorator


@app.route("/login", methods=["GET", "POST"])
def login_page():
    if not _auth_enabled():
        return redirect(url_for("pos_screen"))
    error = None
    if request.method == "POST":
        password = request.form.get("password", "")
        admin_hash, staff_hash = _password_hashes()
        role = None
        if admin_hash and check_password_hash(admin_hash, password):
            role = "admin"
        elif staff_hash and check_password_hash(staff_hash, password):
            role = "staff"
        if role:
            session.clear()
            session["role"] = role
            session.permanent = True
            next_url = request.form.get("next") or ""
            if not next_url.startswith("/") or next_url.startswith("//"):
                next_url = url_for("pos_screen")
            return redirect(next_url)
        error = "Mot de passe incorrect."
    next_url = request.args.get("next", "")
    return render_template("login.html", error=error, next_url=next_url)


@app.route("/logout")
def logout_page():
    session.clear()
    return redirect(url_for("login_page"))


@app.route("/api/auth/verify", methods=["POST"])
@login_required()
def api_auth_verify():
    """Utilisé par le verrouillage de caisse : vérifie un mot de passe sans
    toucher à la session (qui reste connectée) — sert juste à lever l'écran
    de verrouillage côté navigateur."""
    data = request.get_json() or {}
    password = data.get("password", "")
    admin_hash, staff_hash = _password_hashes()
    if admin_hash and check_password_hash(admin_hash, password):
        return jsonify({"ok": True, "role": "admin"})
    if staff_hash and check_password_hash(staff_hash, password):
        return jsonify({"ok": True, "role": "staff"})
    return jsonify({"ok": False, "error": "Mot de passe incorrect."}), 401


# ---------------------------------------------------- notifications cuisine (SSE)
# Permet à l'écran cuisine de se mettre à jour instantanément (au lieu d'attendre
# le prochain sondage périodique) dès qu'une commande est créée ou change d'état.
_kitchen_subscribers = []


def _kitchen_notify():
    for q in list(_kitchen_subscribers):
        try:
            q.put_nowait("update")
        except Exception:
            pass


@app.route("/api/kitchen/stream")
@login_required()
def api_kitchen_stream():
    def gen():
        q = queue.Queue()
        _kitchen_subscribers.append(q)
        try:
            yield ": connecté\n\n"
            while True:
                try:
                    q.get(timeout=25)
                    yield "data: update\n\n"
                except queue.Empty:
                    yield ": heartbeat\n\n"
        finally:
            if q in _kitchen_subscribers:
                _kitchen_subscribers.remove(q)
    return Response(gen(), mimetype="text/event-stream", headers={
        "Cache-Control": "no-cache", "X-Accel-Buffering": "no",
    })


# --------------------------------------------------------------- pages ----
@app.route("/favicon.ico")
def favicon():
    return "", 204  # l'icône est intégrée dans les pages (data: URI)


@app.route("/")
@login_required()
def pos_screen():
    return render_template("pos.html", preload={
        "/api/settings": _settings_data(),
        "/api/products?active_only=1": _products_data(True),
        "/api/categories": _categories_data(),
        "/api/clients": _clients_data(),
    })


@app.route("/produits")
@login_required("admin")
def products_page():
    return render_template("products.html", preload={
        "/api/settings": _settings_data(),
        "/api/categories": _categories_data(),
        "/api/products": _products_data(),
    })


@app.route("/clients")
@login_required("admin")
def clients_page():
    return render_template("clients.html", preload={
        "/api/settings": _settings_data(),
        "/api/clients": _clients_data(),
    })


@app.route("/tickets-en-attente")
@login_required()
def parked_page():
    return render_template("parked.html", preload={
        "/api/settings": _settings_data(),
        "/api/products": _products_data(),
        "/api/sales/parked": _parked_data(),
    })


@app.route("/ventes")
@login_required("admin")
def sales_page():
    # Même période par défaut que l'écran (7 derniers jours) : si l'heure du navigateur diffère,
    # l'écran redemande simplement les données à l'API.
    today = local_now().date()
    start, end = (today - timedelta(days=6)).isoformat(), today.isoformat()
    return render_template("sales.html", preload={
        "/api/settings": _settings_data(),
        f"/api/sales?start={start}&end={end}": _sales_list_data(start, end, None),
    })


@app.route("/cuisine")
@login_required()
def kitchen_page():
    return render_template("kitchen.html", preload={
        "/api/settings": _settings_data(),
        "/api/kitchen/orders": _kitchen_orders_data(),
    })


@app.route("/cuisine/historique")
@login_required()
def kitchen_history_page():
    return render_template("kitchen_history.html")


@app.route("/rapports")
@login_required("admin")
def reports_page():
    today = local_now().date().isoformat()
    return render_template("reports.html", preload={
        "/api/settings": _settings_data(),
        "/api/products": _products_data(),
        f"/api/reports/summary?start={today}&end={today}": _reports_summary_data(today, today),
    })


@app.route("/parametres")
@login_required("admin")
def settings_page():
    return render_template("settings.html")


# ============================================================ API: CATEGORIES
@app.route("/api/categories", methods=["GET"])
@login_required()
def api_categories_list():
    return jsonify(_categories_data())


@app.route("/api/categories", methods=["POST"])
@login_required("admin")
def api_categories_create():
    data = _payload()
    name = _clean_name(data)
    if Category.query.filter(db.func.lower(Category.name) == name.lower()).first():
        return jsonify({"error": "Une catégorie porte déjà ce nom."}), 400
    c = Category(
        name=name,
        kind=data.get("kind", "autre"),
        color=data.get("color", "#6c5ce7"),
        position=data.get("position", 0),
    )
    db.session.add(c)
    db.session.commit()
    return jsonify(c.to_dict()), 201


@app.route("/api/categories/<int:cat_id>", methods=["PUT"])
@login_required("admin")
def api_categories_update(cat_id):
    c = Category.query.get_or_404(cat_id)
    data = _payload()
    name = _clean_name(data, c.name)
    clash = Category.query.filter(db.func.lower(Category.name) == name.lower(), Category.id != c.id).first()
    if clash:
        return jsonify({"error": "Une catégorie porte déjà ce nom."}), 400
    c.name = name
    c.kind = data.get("kind", c.kind)
    c.color = data.get("color", c.color)
    c.position = data.get("position", c.position)
    db.session.commit()
    return jsonify(c.to_dict())


@app.route("/api/categories/<int:cat_id>", methods=["DELETE"])
@login_required("admin")
def api_categories_delete(cat_id):
    c = Category.query.get_or_404(cat_id)
    if c.products:
        return jsonify({"error": "Catégorie utilisée par des produits, impossible de supprimer."}), 400
    db.session.delete(c)
    db.session.commit()
    return jsonify({"ok": True})


# ============================================================== API: PRODUCTS
@app.route("/api/products", methods=["GET"])
@login_required()
def api_products_list():
    return jsonify(_products_data(request.args.get("active_only") == "1"))


def _clean_event_date(value, required=False):
    """Date (et heure facultative) d'un évènement, heure locale : "YYYY-MM-DD" ou "YYYY-MM-DD HH:MM"."""
    value = (value or "").strip().replace("T", " ")
    if not value:
        if required:
            raise ValueError("Indiquez la date de l'évènement pour un billet d'évènement.")
        return None
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(value, fmt).strftime(fmt)
        except ValueError:
            continue
    raise ValueError("Date d'évènement invalide (format attendu : AAAA-MM-JJ, heure facultative HH:MM).")


def _apply_ingredients(product, data):
    """Option avancée : remplace le détail des ingrédients d'un produit et
    recalcule automatiquement son prix d'achat comme la somme de leurs coûts.
    N'a d'effet que si la clé "ingredients" est présente dans la requête ;
    une liste vide désactive le mode détaillé et rend la main au champ manuel."""
    if "ingredients" not in data:
        return
    for ing in list(product.ingredients):
        db.session.delete(ing)
    items = data.get("ingredients") or []
    total = 0.0
    for ing in items:
        name = (ing.get("name") or "").strip()
        if not name:
            continue
        cost = float(ing.get("cost", 0) or 0)
        quantity = float(ing.get("quantity", 1) or 1)
        unit = (ing.get("unit") or "").strip() or None
        db.session.add(ProductIngredient(product=product, name=name, quantity=quantity, unit=unit, cost=cost))
        total += cost
    if items:
        product.cost_price = round(total, 4)


@app.route("/api/products", methods=["POST"])
@login_required("admin")
def api_products_create():
    data = _payload()
    p = Product(
        name=_clean_name(data),
        price=_number(data.get("price"), "Le prix"),
        category_id=data.get("category_id") or None,
        stock_enabled=bool(data.get("stock_enabled", False)),
        stock_qty=max(0, int(_number(data.get("stock_qty"), "Le stock"))),
        active=bool(data.get("active", True)),
        is_event_ticket=bool(data.get("is_event_ticket", False)),
        is_free_price=bool(data.get("is_free_price", False)),
        event_date=_clean_event_date(data.get("event_date"), required=bool(data.get("is_event_ticket", False))),
        cost_price=(_number(data["cost_price"], "Le prix d'achat") if data.get("cost_price") not in (None, "") else None),
        image_url=data.get("image_url") or None,
    )
    db.session.add(p)
    db.session.flush()
    _apply_ingredients(p, data)
    db.session.commit()
    return jsonify(p.to_dict()), 201


@app.route("/api/products/<int:prod_id>", methods=["PUT"])
@login_required("admin")
def api_products_update(prod_id):
    p = Product.query.get_or_404(prod_id)
    data = _payload()
    p.name = _clean_name(data, p.name)
    p.price = _number(data.get("price", p.price), "Le prix")
    p.category_id = data.get("category_id", p.category_id) or None
    p.stock_enabled = bool(data.get("stock_enabled", p.stock_enabled))
    p.stock_qty = max(0, int(_number(data.get("stock_qty", p.stock_qty), "Le stock")))
    p.active = bool(data.get("active", p.active))
    p.is_event_ticket = bool(data.get("is_event_ticket", p.is_event_ticket))
    p.is_free_price = bool(data.get("is_free_price", p.is_free_price))
    p.event_date = _clean_event_date(data.get("event_date", p.event_date), required=p.is_event_ticket)
    if not p.is_event_ticket and "event_date" in data and not data.get("event_date"):
        p.event_date = None
    if "cost_price" in data:
        p.cost_price = _number(data["cost_price"], "Le prix d'achat") if data.get("cost_price") not in (None, "") else None
    if "image_url" in data:
        p.image_url = data.get("image_url") or None
    _apply_ingredients(p, data)
    db.session.commit()
    return jsonify(p.to_dict())


ALLOWED_IMAGE_EXT = {"png", "jpg", "jpeg", "gif", "webp"}


@app.route("/api/upload/product-image", methods=["POST"])
@login_required("admin")
def api_upload_product_image():
    if "file" not in request.files:
        return jsonify({"error": "Aucun fichier fourni."}), 400
    f = request.files["file"]
    if not f.filename:
        return jsonify({"error": "Aucun fichier fourni."}), 400
    ext = f.filename.rsplit(".", 1)[-1].lower() if "." in f.filename else ""
    if ext not in ALLOWED_IMAGE_EXT:
        return jsonify({"error": "Format d'image non supporté (png, jpg, gif, webp)."}), 400
    import uuid
    fname = f"{uuid.uuid4().hex}.{ext}"
    upload_dir = os.path.join(BASE_DIR, "static", "uploads", "products")
    os.makedirs(upload_dir, exist_ok=True)
    f.save(os.path.join(upload_dir, fname))
    url = url_for("static", filename=f"uploads/products/{fname}")
    return jsonify({"url": url}), 201


@app.route("/api/products/<int:prod_id>", methods=["DELETE"])
@login_required("admin")
def api_products_delete(prod_id):
    p = Product.query.get_or_404(prod_id)
    if SaleItem.query.filter_by(product_id=p.id).first():
        # Le produit figure dans des ventes (historique, rapports) : on l'archive
        # (masqué en caisse) au lieu de le supprimer, pour ne rien casser.
        p.active = False
        db.session.commit()
        return jsonify({"ok": True, "archived": True})
    db.session.delete(p)
    db.session.commit()
    return jsonify({"ok": True, "archived": False})


# =============================================================== API: CLIENTS
@app.route("/api/clients", methods=["GET"])
@login_required()
def api_clients_list():
    return jsonify(_clients_data(request.args.get("q", "")))


@app.route("/api/clients", methods=["POST"])
@login_required()
def api_clients_create():
    data = _payload()
    c = Client(
        name=_clean_name(data),
        email=(data.get("email") or "").strip() or None,
        phone=(data.get("phone") or "").strip() or None,
        notes=data.get("notes"),
        category=data.get("category", "client") or "client",
    )
    db.session.add(c)
    db.session.commit()
    return jsonify(c.to_dict()), 201


@app.route("/api/clients/<int:client_id>", methods=["PUT"])
@login_required("admin")
def api_clients_update(client_id):
    c = Client.query.get_or_404(client_id)
    data = _payload()
    c.name = _clean_name(data, c.name)
    c.email = (data.get("email") or "").strip() or None
    c.phone = (data.get("phone") or "").strip() or None
    c.notes = data.get("notes", c.notes)
    c.category = data.get("category", c.category) or "client"
    db.session.commit()
    return jsonify(c.to_dict())


@app.route("/api/clients/<int:client_id>", methods=["DELETE"])
@login_required("admin")
def api_clients_delete(client_id):
    c = Client.query.get_or_404(client_id)
    # Les ventes passées sont conservées, simplement détachées de la fiche client.
    for s in c.sales:
        s.client_id = None
    db.session.delete(c)
    db.session.commit()
    return jsonify({"ok": True})


@app.route("/api/clients/<int:client_id>/historique", methods=["GET"])
@login_required()
def api_client_history(client_id):
    c = Client.query.get_or_404(client_id)
    sales = Sale.query.filter_by(client_id=c.id, status="completed").order_by(Sale.completed_at.desc()).all()
    return jsonify([s.to_dict() for s in sales])


# ================================================================= API: SALES
@app.route("/api/sales", methods=["GET"])
@login_required("admin")
def api_sales_list():
    """Liste des ventes complétées ou annulées, pour l'écran Ventes (annulation)."""
    return jsonify(_sales_list_data(request.args.get("start"), request.args.get("end"), request.args.get("status")))


def _sales_list_data(start, end, status_filter):
    # status_filter : completed, cancelled, ou vide = les deux
    q = Sale.query.filter(Sale.status.in_(["completed", "cancelled"]))
    if status_filter in ("completed", "cancelled"):
        q = q.filter(Sale.status == status_filter)
    # Les dates du filtre sont des jours LOCAUX ; la base stocke de l'UTC.
    if start:
        try:
            q = q.filter(Sale.created_at >= local_day_range_utc(datetime.fromisoformat(start))[0])
        except ValueError:
            pass
    if end:
        try:
            q = q.filter(Sale.created_at < local_day_range_utc(datetime.fromisoformat(end))[1])
        except ValueError:
            pass
    sales = q.order_by(Sale.id.desc()).limit(300).all()
    return [s.to_dict() for s in sales]


@app.route("/api/sales/<int:sale_id>/cancel", methods=["POST"])
@login_required()
def api_sale_cancel(sale_id):
    """Annule une vente encaissée : restitue le stock et marque le ticket comme annulé."""
    sale = Sale.query.get_or_404(sale_id)
    if sale.status != "completed":
        return jsonify({"error": "Seul un ticket encaissé peut être annulé."}), 400
    data = request.get_json() or {}

    for item in sale.items:
        if item.product_id:
            product = db.session.get(Product, item.product_id)
            if product and product.stock_enabled:
                product.stock_qty += item.qty

    sale.status = "cancelled"
    sale.cancelled_at = datetime.utcnow()
    sale.cancel_reason = (data.get("reason") or "").strip() or None
    db.session.commit()
    _kitchen_notify()
    return jsonify(sale.to_dict())


def _item_qty(it):
    try:
        qty = int(it.get("qty", 1))
    except (TypeError, ValueError):
        raise ValueError("Quantité invalide.")
    if qty < 1:
        raise ValueError("La quantité doit être d'au moins 1.")
    return qty


def _build_sale_from_payload(data, status):
    items_payload = data.get("items", [])
    if not items_payload:
        raise ValueError("Le panier est vide.")

    discount_percent = float(data.get("discount_percent", 0) or 0)
    discount_percent = max(0.0, min(100.0, discount_percent))

    sale = Sale(
        client_id=data.get("client_id") or None,
        status=status,
        payment_method=data.get("payment_method", "especes"),
        note=data.get("note"),
        discount_percent=discount_percent,
        cashier_name=(data.get("cashier_name") or "").strip() or None,
    )
    total = 0.0
    db.session.add(sale)
    db.session.flush()

    for it in items_payload:
        product = db.session.get(Product, it["product_id"]) if it.get("product_id") else None
        qty = _item_qty(it)
        price = _number(it["price"], "Le prix") if "price" in it else (product.price if product else 0)
        name = it.get("name") or (product.name if product else "Article")
        cost = product.cost_price if product else None

        if status == "completed" and product and product.stock_enabled:
            if product.stock_qty < qty:
                raise ValueError(f"Stock insuffisant pour « {product.name} » ({product.stock_qty} restant).")
            product.stock_qty -= qty

        db.session.add(SaleItem(
            sale_id=sale.id, product_id=product.id if product else None,
            name_snapshot=name, price_snapshot=price, cost_snapshot=cost, qty=qty,
            note=(it.get("note") or "").strip() or None,
        ))
        total += price * qty

    sale.subtotal = round(total, 2)
    sale.total = round(total * (1 - discount_percent / 100), 2)
    if status == "completed":
        sale.completed_at = datetime.utcnow()
        if sale.payment_method == "especes" and data.get("amount_received") not in (None, ""):
            received = round(float(data["amount_received"]), 2)
            if received < sale.total:
                raise ValueError("Le montant reçu est inférieur au total du ticket.")
            sale.amount_received = received
            sale.change_due = round(received - sale.total, 2)
    return sale


@app.route("/api/sales/checkout", methods=["POST"])
@login_required()
def api_sale_checkout():
    """Encaissement direct."""
    data = _payload()
    try:
        sale = _build_sale_from_payload(data, status="completed")
        db.session.commit()
    except ValueError as e:
        db.session.rollback()
        return jsonify({"error": str(e)}), 400
    _kitchen_notify()
    return jsonify(sale.to_dict()), 201


@app.route("/api/sales/park", methods=["POST"])
@login_required()
def api_sale_park():
    """Sauvegarde du ticket pour plus tard (pas d'impact sur le stock)."""
    data = _payload()
    try:
        sale = _build_sale_from_payload(data, status="parked")
        db.session.commit()
    except ValueError as e:
        db.session.rollback()
        return jsonify({"error": str(e)}), 400
    _kitchen_notify()
    return jsonify(sale.to_dict()), 201


@app.route("/api/sales/parked", methods=["GET"])
@login_required()
def api_sales_parked_list():
    return jsonify(_parked_data())


@app.route("/api/sales/<int:sale_id>", methods=["PUT"])
@login_required()
def api_sale_update(sale_id):
    """Modifie un ticket mis en attente (articles, client, réduction, note)
    avant qu'il ne soit encaissé. Uniquement possible tant que le ticket est 'parked'."""
    sale = Sale.query.get_or_404(sale_id)
    if sale.status != "parked":
        return jsonify({"error": "Seul un ticket en attente peut être modifié."}), 400
    data = _payload()
    items_payload = data.get("items", [])
    if not items_payload:
        return jsonify({"error": "Le panier est vide."}), 400

    discount_percent = float(data.get("discount_percent", 0) or 0)
    discount_percent = max(0.0, min(100.0, discount_percent))

    sale.client_id = data.get("client_id") or None
    sale.note = data.get("note")
    sale.discount_percent = discount_percent
    if "cashier_name" in data:
        sale.cashier_name = (data.get("cashier_name") or "").strip() or None

    # On repart d'une liste d'articles vierge : plus simple et plus sûr que de
    # tenter de faire correspondre les anciennes lignes aux nouvelles.
    for item in list(sale.items):
        db.session.delete(item)
    db.session.flush()

    total = 0.0
    for it in items_payload:
        product = db.session.get(Product, it["product_id"]) if it.get("product_id") else None
        qty = _item_qty(it)
        price = _number(it["price"], "Le prix") if "price" in it else (product.price if product else 0)
        name = it.get("name") or (product.name if product else "Article")
        cost = product.cost_price if product else None
        db.session.add(SaleItem(
            sale_id=sale.id, product_id=product.id if product else None,
            name_snapshot=name, price_snapshot=price, cost_snapshot=cost, qty=qty,
            note=(it.get("note") or "").strip() or None,
        ))
        total += price * qty

    sale.subtotal = round(total, 2)
    sale.total = round(total * (1 - discount_percent / 100), 2)
    db.session.commit()
    _kitchen_notify()
    return jsonify(sale.to_dict())


@app.route("/api/sales/<int:sale_id>/complete", methods=["POST"])
@login_required()
def api_sale_complete(sale_id):
    """Termine un ticket précédemment mis en attente (encaissement)."""
    sale = Sale.query.get_or_404(sale_id)
    if sale.status != "parked":
        return jsonify({"error": "Ce ticket n'est pas en attente."}), 400
    data = request.get_json() or {}
    payment_method = data.get("payment_method", sale.payment_method)
    if "cashier_name" in data:
        sale.cashier_name = (data.get("cashier_name") or "").strip() or None

    for item in sale.items:
        if item.product_id:
            product = db.session.get(Product, item.product_id)
            if product and product.stock_enabled:
                if product.stock_qty < item.qty:
                    return jsonify({"error": f"Stock insuffisant pour « {product.name} »."}), 400
                product.stock_qty -= item.qty

    sale.status = "completed"
    sale.payment_method = payment_method
    sale.completed_at = datetime.utcnow()
    if payment_method == "especes" and data.get("amount_received") not in (None, ""):
        received = round(float(data["amount_received"]), 2)
        if received < sale.total:
            return jsonify({"error": "Le montant reçu est inférieur au total du ticket."}), 400
        sale.amount_received = received
        sale.change_due = round(received - sale.total, 2)
    db.session.commit()
    _kitchen_notify()
    return jsonify(sale.to_dict())


@app.route("/api/sales/<int:sale_id>", methods=["DELETE"])
@login_required()
def api_sale_delete(sale_id):
    sale = Sale.query.get_or_404(sale_id)
    if sale.status != "parked":
        return jsonify({"error": "Seul un ticket en attente peut être supprimé (une vente encaissée s'annule depuis Ventes)."}), 400
    db.session.delete(sale)
    db.session.commit()
    _kitchen_notify()
    return jsonify({"ok": True})


@app.route("/api/sales/<int:sale_id>", methods=["GET"])
@login_required()
def api_sale_get(sale_id):
    sale = Sale.query.get_or_404(sale_id)
    return jsonify(sale.to_dict())


@app.route("/api/sales/<int:sale_id>/ticket.pdf", methods=["GET"])
@login_required()
def api_sale_ticket_pdf(sale_id):
    sale = Sale.query.get_or_404(sale_id)
    settings = get_settings()
    path = os.path.join(TICKETS_DIR, f"ticket_{sale.id}.pdf")
    generate_ticket_pdf(sale, settings, path)
    return send_file(path, as_attachment=True, download_name=f"ticket_{sale.id}.pdf")


@app.route("/api/sales/<int:sale_id>/send-email", methods=["POST"])
@login_required()
def api_sale_send_email(sale_id):
    sale = Sale.query.get_or_404(sale_id)
    data = request.get_json() or {}
    to_email = data.get("email") or (sale.client.email if sale.client else None)
    if not to_email:
        return jsonify({"error": "Aucune adresse e-mail fournie."}), 400

    settings = get_settings()
    path = os.path.join(TICKETS_DIR, f"ticket_{sale.id}.pdf")
    generate_ticket_pdf(sale, settings, path)

    subject = f"Votre ticket {settings.get('asso_name', '')} n°{sale.id}"
    body = (
        f"Bonjour,\n\nVeuillez trouver ci-joint votre ticket de caisse n°{sale.id} "
        f"d'un montant de {sale.total:.2f} {settings.get('currency_symbol', '€')}.\n\n"
        f"Merci pour votre soutien !\n\n{settings.get('asso_name', '')}"
    )
    try:
        send_ticket_email(settings, to_email, subject, body, path, f"ticket_{sale.id}.pdf")
        sale.email_sent = True
        db.session.commit()
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    return jsonify({"ok": True})


# =============================================================== API: KITCHEN
def _kitchen_category_ids():
    settings = get_settings()
    raw = settings.get("kitchen_category_ids", "") or ""
    ids = []
    for part in raw.split(","):
        part = part.strip()
        if part.isdigit():
            ids.append(int(part))
    return ids


@app.route("/api/kitchen/orders", methods=["GET"])
@login_required()
def api_kitchen_orders():
    """Commandes à préparer en cuisine : ventes encaissées OU en attente de paiement
    (un client peut payer après avoir mangé), non annulées, contenant au moins un
    article d'une catégorie sélectionnée pour la cuisine. Renvoie les commandes
    'pending' (à préparer) et 'ready' (prêtes, pas encore retirées de l'écran) —
    les commandes 'served' (retirées) ne sont plus renvoyées."""
    return jsonify(_kitchen_orders_data())


def _kitchen_orders_data():
    cat_ids = _kitchen_category_ids()
    if not cat_ids:
        return []

    q = Sale.query.filter(
        Sale.status.in_(["completed", "parked"]),
        Sale.kitchen_status.in_(["pending", "ready"]),
    )
    sales = q.order_by(Sale.created_at.asc()).limit(150).all()

    orders = []
    for s in sales:
        kitchen_items = []
        for item in s.items:
            if item.product_id:
                product = db.session.get(Product, item.product_id)
                if product and product.category_id in cat_ids:
                    kitchen_items.append(item.to_dict())
        if kitchen_items:
            d = s.to_dict(include_items=False)
            d["items"] = kitchen_items
            orders.append(d)
    return orders


@app.route("/api/kitchen/orders/<int:sale_id>/ready", methods=["POST"])
@login_required()
def api_kitchen_order_ready(sale_id):
    sale = Sale.query.get_or_404(sale_id)
    sale.kitchen_status = "ready"
    sale.kitchen_ready_at = datetime.utcnow()
    db.session.commit()
    _kitchen_notify()
    return jsonify(sale.to_dict())


@app.route("/api/kitchen/orders/<int:sale_id>/pending", methods=["POST"])
@login_required()
def api_kitchen_order_pending(sale_id):
    sale = Sale.query.get_or_404(sale_id)
    sale.kitchen_status = "pending"
    sale.kitchen_ready_at = None
    db.session.commit()
    _kitchen_notify()
    return jsonify(sale.to_dict())


@app.route("/api/kitchen/orders/<int:sale_id>/served", methods=["POST"])
@login_required()
def api_kitchen_order_served(sale_id):
    """Retire définitivement le ticket de l'écran cuisine (sans toucher à la vente elle-même)."""
    sale = Sale.query.get_or_404(sale_id)
    sale.kitchen_status = "served"
    sale.kitchen_served_at = datetime.utcnow()
    if not sale.kitchen_ready_at:
        sale.kitchen_ready_at = sale.kitchen_served_at
    db.session.commit()
    _kitchen_notify()
    return jsonify(sale.to_dict())


@app.route("/api/kitchen/orders/clear-ready", methods=["POST"])
@login_required()
def api_kitchen_clear_ready():
    """Retire d'un coup toutes les commandes marquées 'prêtes' de l'écran cuisine (fin de service)."""
    sales = Sale.query.filter(
        Sale.status.in_(["completed", "parked"]), Sale.kitchen_status == "ready"
    ).all()
    count = 0
    now = datetime.utcnow()
    for s in sales:
        s.kitchen_status = "served"
        s.kitchen_served_at = now
        count += 1
    db.session.commit()
    _kitchen_notify()
    return jsonify({"ok": True, "count": count})


@app.route("/api/kitchen/items/<int:item_id>/serve", methods=["POST"])
@login_required()
def api_kitchen_item_serve(item_id):
    """Marque une ligne d'article comme remise au client (vue groupée, ex. BBQ) —
    permet de préparer en série tout en traçant qui a reçu quoi. Quand toutes les
    lignes concernées par la cuisine d'un ticket sont remises, le ticket entier
    est automatiquement retiré de l'écran cuisine."""
    item = SaleItem.query.get_or_404(item_id)
    data = request.get_json() or {}
    served = bool(data.get("served", True))
    item.served = served
    item.served_at = datetime.utcnow() if served else None
    db.session.flush()

    sale = db.session.get(Sale, item.sale_id)
    if sale and sale.status in ("completed", "parked"):
        cat_ids = _kitchen_category_ids()
        kitchen_items = []
        for it in sale.items:
            if it.product_id:
                product = db.session.get(Product, it.product_id)
                if product and product.category_id in cat_ids:
                    kitchen_items.append(it)
        if kitchen_items and all(it.served for it in kitchen_items):
            sale.kitchen_status = "served"
            sale.kitchen_served_at = datetime.utcnow()
            if not sale.kitchen_ready_at:
                sale.kitchen_ready_at = sale.kitchen_served_at
        elif sale.kitchen_status == "served":
            # On vient de décocher un article d'un ticket déjà clôturé : on le
            # rouvre pour qu'il réapparaisse dans la file (correction d'erreur).
            sale.kitchen_status = "pending"
            sale.kitchen_served_at = None

    db.session.commit()
    _kitchen_notify()
    return jsonify(item.to_dict())


@app.route("/api/kitchen/history", methods=["GET"])
@login_required()
def api_kitchen_history():
    """Commandes cuisine servies sur une date donnée (par défaut aujourd'hui), avec temps de préparation."""
    cat_ids = _kitchen_category_ids()
    if not cat_ids:
        return jsonify({"orders": [], "stats": {"count": 0, "avg_prep_minutes": None, "min_prep_minutes": None, "max_prep_minutes": None}})

    date_str = request.args.get("date")
    try:
        day = datetime.fromisoformat(date_str) if date_str else datetime.now()
    except ValueError:
        day = datetime.now()
    # Jour LOCAL -> intervalle UTC [début, fin[
    day_start, day_end = local_day_range_utc(day)

    sales = Sale.query.filter(
        Sale.status.in_(["completed", "parked"]),
        Sale.kitchen_status == "served",
        Sale.kitchen_served_at >= day_start,
        Sale.kitchen_served_at < day_end,
    ).order_by(Sale.kitchen_served_at.asc()).all()

    orders = []
    prep_times = []
    for s in sales:
        kitchen_items = []
        for item in s.items:
            if item.product_id:
                product = db.session.get(Product, item.product_id)
                if product and product.category_id in cat_ids:
                    kitchen_items.append(item.to_dict())
        if not kitchen_items:
            continue
        prep_minutes = None
        if s.kitchen_ready_at and s.created_at:
            prep_minutes = round((s.kitchen_ready_at - s.created_at).total_seconds() / 60, 1)
            prep_times.append(prep_minutes)
        d = s.to_dict(include_items=False)
        d["items"] = kitchen_items
        d["prep_minutes"] = prep_minutes
        orders.append(d)

    stats = {
        "count": len(orders),
        "avg_prep_minutes": round(sum(prep_times) / len(prep_times), 1) if prep_times else None,
        "min_prep_minutes": round(min(prep_times), 1) if prep_times else None,
        "max_prep_minutes": round(max(prep_times), 1) if prep_times else None,
    }
    return jsonify({"orders": orders, "stats": stats})


# =============================================================== API: REPORTS
def _report_range_utc(start, end):
    """start/end = jours LOCAUX (YYYY-MM-DD, bornes incluses) -> [début, fin[ en UTC.
    Sans paramètres : hier et aujourd'hui (jours locaux)."""
    today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    start_day = datetime.fromisoformat(start) if start else today - timedelta(days=1)
    end_day = datetime.fromisoformat(end) if end else today
    return local_day_range_utc(start_day)[0], local_day_range_utc(end_day)[1]


@app.route("/api/reports/summary", methods=["GET"])
@login_required("admin")
def api_reports_summary():
    try:
        return jsonify(_reports_summary_data(request.args.get("start"), request.args.get("end")))
    except ValueError:
        return jsonify({"error": "Dates invalides."}), 400


def _reports_summary_data(start, end):
    start_dt, end_dt = _report_range_utc(start, end)  # ValueError si les dates sont invalides

    sales = Sale.query.filter(
        Sale.status == "completed",
        Sale.completed_at >= start_dt,
        Sale.completed_at < end_dt,
    ).all()

    total_ca = round(sum(s.total for s in sales), 2)
    nb_ventes = len(sales)
    panier_moyen = round(total_ca / nb_ventes, 2) if nb_ventes else 0

    by_category = {}
    by_product = {}
    by_payment = {}
    by_day = {}
    by_day_count = {}
    by_hour = {}
    by_hour_total = {}
    by_ingredient = {}
    total_cost = 0.0
    cost_known = False

    for s in sales:
        by_payment[s.payment_method] = by_payment.get(s.payment_method, 0) + s.total
        day_key = utc_to_local(s.completed_at or s.created_at).strftime("%Y-%m-%d")
        by_day[day_key] = by_day.get(day_key, 0) + s.total
        by_day_count[day_key] = by_day_count.get(day_key, 0) + 1
        hr = utc_to_local(s.completed_at or s.created_at).hour
        by_hour[hr] = by_hour.get(hr, 0) + 1
        by_hour_total[hr] = by_hour_total.get(hr, 0) + s.total
        # Facteur de réduction appliqué au niveau du ticket, reporté proportionnellement
        # sur chaque article pour que les ventilations correspondent au CA encaissé.
        discount_factor = 1 - ((s.discount_percent or 0) / 100)
        for item in s.items:
            key_p = item.name_snapshot
            by_product.setdefault(key_p, {"qty": 0, "total": 0.0, "cost": 0.0, "has_cost": False})
            item_revenue = item.price_snapshot * item.qty * discount_factor
            by_product[key_p]["qty"] += item.qty
            by_product[key_p]["total"] += item_revenue
            if item.cost_snapshot is not None:
                item_cost = item.cost_snapshot * item.qty
                by_product[key_p]["cost"] += item_cost
                by_product[key_p]["has_cost"] = True
                total_cost += item_cost
                cost_known = True

            cat_name = "Sans catégorie"
            prod = db.session.get(Product, item.product_id) if item.product_id else None
            if prod and prod.category:
                cat_name = prod.category.name
            by_category.setdefault(cat_name, {"total": 0.0, "cost": 0.0, "has_cost": False})
            by_category[cat_name]["total"] += item_revenue
            if item.cost_snapshot is not None:
                by_category[cat_name]["cost"] += item.cost_snapshot * item.qty
                by_category[cat_name]["has_cost"] = True

            # Cumul par ingrédient (recette actuelle du produit — voir la note dans
            # la réponse de l'API sur la limite "recette au moment de la requête").
            if prod:
                for ing in prod.ingredients:
                    key_i = (ing.name, ing.unit or "")
                    by_ingredient.setdefault(key_i, {"name": ing.name, "unit": ing.unit, "quantity": 0.0, "cost": 0.0})
                    by_ingredient[key_i]["quantity"] += ing.quantity * item.qty
                    by_ingredient[key_i]["cost"] += ing.cost * item.qty

    total_margin = round(total_ca - total_cost, 2) if cost_known else None

    return {
        "total_ca": total_ca,
        "nb_ventes": nb_ventes,
        "panier_moyen": panier_moyen,
        "total_cost": round(total_cost, 2) if cost_known else None,
        "total_margin": total_margin,
        "by_category": [
            {
                "name": k, "total": round(v["total"], 2),
                "cost": round(v["cost"], 2) if v["has_cost"] else None,
                "margin": round(v["total"] - v["cost"], 2) if v["has_cost"] else None,
            }
            for k, v in sorted(by_category.items(), key=lambda x: -x[1]["total"])
        ],
        "by_product": [
            {
                "name": k, "qty": v["qty"], "total": round(v["total"], 2),
                "cost": round(v["cost"], 2) if v["has_cost"] else None,
                "margin": round(v["total"] - v["cost"], 2) if v["has_cost"] else None,
            }
            for k, v in sorted(by_product.items(), key=lambda x: -x[1]["total"])
        ],
        "by_payment": [{"name": k, "total": round(v, 2)} for k, v in by_payment.items()],
        "by_day": [{"date": k, "total": round(v, 2)} for k, v in sorted(by_day.items())],
        "by_day_count": by_day_count,
        "by_hour": [{"hour": h, "count": by_hour[h], "total": round(by_hour_total[h], 2)} for h in sorted(by_hour)],
        "by_ingredient": [
            {
                "name": v["name"], "unit": v["unit"],
                "quantity": round(v["quantity"], 3), "cost": round(v["cost"], 2),
            }
            for v in sorted(by_ingredient.values(), key=lambda x: -x["cost"])
        ],
    }


# ============================================== RÉSEAU LOCAL (téléphones, tablettes)
def _is_lan_address(ip):
    """Adresse privée utilisable depuis un autre appareil (ni boucle locale, ni adresse auto « 169.254 »)."""
    import ipaddress
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return a.version == 4 and a.is_private and not a.is_loopback and not a.is_link_local


def lan_ips():
    """Toutes les adresses de cet ordinateur sur un réseau local, la plus probable (celle de la sortie vers
    Internet : Wi-Fi/Ethernet) en premier. Plusieurs sont possibles (VPN, Hyper-V, VirtualBox, Docker...)."""
    found = []
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("10.255.255.255", 1))  # aucun paquet n'est envoyé
            found.append(sock.getsockname()[0])
    except OSError:
        pass
    try:
        found += socket.gethostbyname_ex(socket.gethostname())[2]
    except OSError:
        pass
    out = []
    for ip in found:
        if ip not in out and _is_lan_address(ip):
            out.append(ip)
    return out


def lan_ip():
    """Adresse la plus probable de cet ordinateur sur le réseau local, ou None."""
    ips = lan_ips()
    return ips[0] if ips else None


def listen_host():
    """Adresse d'écoute au démarrage : POS_HOST s'il est défini ; sinon tout le réseau local si l'option est
    activée dans Paramètres ET qu'un mot de passe admin existe (jamais d'ouverture au réseau sans mot de passe) ;
    sinon cet ordinateur uniquement."""
    if os.environ.get("POS_HOST"):
        return os.environ["POS_HOST"]
    with app.app_context():
        s = get_settings()
    return "0.0.0.0" if s.get("lan_access") == "1" and s.get("admin_password_hash") else "127.0.0.1"


def _network_status():
    s = get_settings()
    port = app.config.get("LISTEN_PORT") or int(os.environ.get("POS_PORT", "5000"))
    listening = app.config.get("LISTEN_HOST", "127.0.0.1") not in ("127.0.0.1", "localhost", "::1")
    ips = lan_ips()
    ip = ips[0] if ips else None
    return {
        "enabled": s.get("lan_access") == "1",
        "password_set": bool(s.get("admin_password_hash")),
        "listening": listening,
        "ip": ip,
        "ips": ips,
        "port": port,
        "url": f"http://{ip}:{port}" if ip else None,
        "name_url": f"http://{socket.gethostname()}:{port}",
    }


@app.route("/api/system/network", methods=["GET"])
@login_required("admin")
def api_network_get():
    return jsonify(_network_status())


@app.route("/api/system/network/qr.svg", methods=["GET"])
@login_required("admin")
def api_network_qr():
    """QR code de l'adresse réseau (à scanner avec le téléphone) : noir sur blanc, seul format fiable pour les lecteurs."""
    import segno
    st = _network_status()
    # L'adresse demandée doit être l'une de celles de cet ordinateur (jamais un texte arbitraire).
    ip = request.args.get("ip")
    ip = ip if ip in st["ips"] else st["ip"]
    if not ip:
        return jsonify({"error": "Adresse réseau introuvable."}), 404
    url = f"http://{ip}:{st['port']}"
    buf = io.BytesIO()
    segno.make(url, error="m").save(buf, kind="svg", scale=6, border=1, dark="#000", light="#fff", xmldecl=False, svgns=True)
    resp = Response(buf.getvalue(), mimetype="image/svg+xml")
    resp.headers["Cache-Control"] = "no-store"
    return resp


@app.route("/api/system/network", methods=["POST"])
@login_required("admin")
def api_network_set():
    enabled = bool(_payload().get("enabled"))
    if enabled and not get_settings().get("admin_password_hash"):
        raise ValueError("Définissez d'abord un mot de passe admin (section Sécurité) : sans lui, "
                         "n'importe qui sur le même Wi-Fi pourrait utiliser la caisse.")
    _set_setting("lan_access", "1" if enabled else "0")
    db.session.commit()
    return jsonify(_network_status())


@app.route("/api/system/restart", methods=["POST"])
@login_required("admin")
def api_restart():
    """Relance l'application (pour appliquer le changement d'accès réseau) : la page se recharge toute seule."""
    def _restart():
        time.sleep(0.8)  # laisse partir la réponse
        # La page déjà ouverte se recharge d'elle-même (pas de nouvel onglet) ; la nouvelle copie attend la fin de celle-ci.
        env = dict(os.environ, POS_NO_BROWSER="1", POS_WAIT_PREVIOUS="1")
        args = [sys.executable] if getattr(sys, "frozen", False) else [sys.executable] + sys.argv
        subprocess.Popen(args, env=env, cwd=os.getcwd())
        stop_tray = app.config.get("TRAY_STOP")  # retire l'icône de la zone de notification (sinon elle reste « fantôme »)
        if stop_tray:
            try:
                stop_tray()
                time.sleep(0.4)
            except Exception:
                pass
        os._exit(0)
    threading.Thread(target=_restart, daemon=True).start()
    return jsonify({"ok": True})


def _csv(value):
    value = str(value or "").replace("\r", " ").replace("\n", " ")
    if value[:1] in ("=", "+", "-", "@"):
        value = "'" + value  # évite l'exécution de formules dans un tableur
    return '"' + value.replace('"', '""') + '"' if (";" in value or '"' in value) else value


@app.route("/api/reports/export.csv", methods=["GET"])
@login_required("admin")
def api_reports_export_csv():
    start = request.args.get("start")
    end = request.args.get("end")
    try:
        start_dt, end_dt = _report_range_utc(start, end)
    except ValueError:
        return jsonify({"error": "Dates invalides."}), 400

    sales = Sale.query.filter(
        Sale.status == "completed",
        Sale.completed_at >= start_dt,
        Sale.completed_at < end_dt,
    ).order_by(Sale.completed_at).all()

    lines = ["ticket_id;date;client;article;quantite;prix_unitaire;sous_total_article;reduction_pct;cout_achat;marge;paiement;total_ticket"]
    for s in sales:
        date_str = utc_to_local(s.completed_at or s.created_at).strftime("%Y-%m-%d %H:%M")
        client_name = s.client.name if s.client else ""
        for item in s.items:
            cost_str = f"{item.cost_snapshot:.2f}" if item.cost_snapshot is not None else ""
            margin_str = f"{(item.price_snapshot - item.cost_snapshot) * item.qty:.2f}" if item.cost_snapshot is not None else ""
            lines.append(";".join([
                str(s.id), date_str, _csv(client_name), _csv(item.name_snapshot),
                str(item.qty), f"{item.price_snapshot:.2f}",
                f"{item.price_snapshot * item.qty:.2f}", f"{s.discount_percent or 0:.0f}",
                cost_str, margin_str, s.payment_method, f"{s.total:.2f}",
            ]))
    csv_content = "\n".join(lines)
    buf = io.BytesIO(csv_content.encode("utf-8-sig"))
    return send_file(buf, as_attachment=True, download_name="rapport_ventes.csv", mimetype="text/csv")


# ============================================================== API: SETTINGS
def _settings_data():
    s = get_settings()
    # Les hash de mots de passe ne sortent jamais de l'API, quel que soit le rôle.
    s.pop("admin_password_hash", None)
    s.pop("staff_password_hash", None)
    s["admin_password_set"] = bool(get_settings().get("admin_password_hash"))
    s["staff_password_set"] = bool(get_settings().get("staff_password_hash"))
    # Le mot de passe SMTP reste réservé aux admins.
    if session.get("role") != "admin":
        s["smtp_password"] = ""
    return s


def _settings_response():
    return jsonify(_settings_data())


@app.route("/api/settings", methods=["GET"])
@login_required()
def api_settings_get():
    return _settings_response()


@app.route("/api/settings", methods=["POST"])
@login_required("admin")
def api_settings_update():
    data = _payload()
    # Les mots de passe ne passent JAMAIS par cette route générique (voir /api/settings/passwords).
    data.pop("admin_password", None)
    data.pop("staff_password", None)
    for k, v in data.items():
        if k not in DEFAULT_SETTINGS or k in ("admin_password_hash", "staff_password_hash", "lan_access"):
            continue
        row = db.session.get(Setting, k)
        if row:
            row.value = str(v)
        else:
            db.session.add(Setting(key=k, value=str(v)))
    db.session.commit()
    return _settings_response()


MIN_PASSWORD_LEN = 4


def _set_setting(key, value):
    row = db.session.get(Setting, key)
    if row:
        row.value = value
    else:
        db.session.add(Setting(key=key, value=value))


@app.route("/api/settings/passwords", methods=["POST"])
@login_required("admin")
def api_settings_passwords():
    """Définir / changer / retirer les mots de passe admin et staff.

    Corps JSON (tous facultatifs) :
      current_password          mot de passe admin ACTUEL (obligatoire dès que l'accès est protégé)
      admin_password / admin_password_confirm
      staff_password / staff_password_confirm
      remove_staff              true = retire le mot de passe staff
      remove_admin              true = retire le mot de passe admin (désactive toute la protection,
                                 et efface aussi le mot de passe staff devenu sans objet)

    Garde-fous anti-verrouillage : changement/retrait exigent le mot de passe admin actuel,
    la confirmation doit être identique, le mot de passe staff ne peut pas être identique à
    l'admin, et un mot de passe staff ne peut pas exister sans mot de passe admin."""
    data = _payload()
    admin_hash, staff_hash = _password_hashes()
    auth_on = bool(admin_hash)
    new_admin = data.get("admin_password") or ""
    new_staff = data.get("staff_password") or ""
    remove_admin = bool(data.get("remove_admin"))
    remove_staff = bool(data.get("remove_staff"))

    if not (new_admin or new_staff or remove_admin or remove_staff):
        raise ValueError("Rien à modifier.")
    if auth_on and not check_password_hash(admin_hash, data.get("current_password") or ""):
        return jsonify({"error": "Mot de passe admin actuel incorrect."}), 403
    if remove_admin and new_admin:
        raise ValueError("Choisissez soit de changer, soit de retirer le mot de passe admin.")
    if remove_staff and new_staff:
        raise ValueError("Choisissez soit de changer, soit de retirer le mot de passe staff.")
    if new_admin:
        if len(new_admin) < MIN_PASSWORD_LEN:
            raise ValueError(f"Le mot de passe admin doit faire au moins {MIN_PASSWORD_LEN} caractères.")
        if new_admin != (data.get("admin_password_confirm") or ""):
            raise ValueError("La confirmation du mot de passe admin ne correspond pas.")
    if new_staff:
        if len(new_staff) < MIN_PASSWORD_LEN:
            raise ValueError(f"Le mot de passe staff doit faire au moins {MIN_PASSWORD_LEN} caractères.")
        if new_staff != (data.get("staff_password_confirm") or ""):
            raise ValueError("La confirmation du mot de passe staff ne correspond pas.")
        if not (auth_on or new_admin):
            raise ValueError("Définissez d'abord un mot de passe admin : sans lui, la protection est désactivée.")
        effective_admin = new_admin
        if not effective_admin and check_password_hash(admin_hash, new_staff):
            raise ValueError("Le mot de passe staff doit être différent du mot de passe admin.")
        if effective_admin and effective_admin == new_staff:
            raise ValueError("Le mot de passe staff doit être différent du mot de passe admin.")
    if new_admin and not new_staff and staff_hash and not remove_staff and check_password_hash(staff_hash, new_admin):
        raise ValueError("Le mot de passe admin doit être différent du mot de passe staff actuel.")
    if remove_staff and not staff_hash:
        raise ValueError("Aucun mot de passe staff à retirer.")
    if remove_admin and not auth_on:
        raise ValueError("Aucun mot de passe admin à retirer.")

    if remove_admin:
        _set_setting("admin_password_hash", "")
        _set_setting("staff_password_hash", "")
        _set_setting("lan_access", "0")  # sans mot de passe, pas d'ouverture au réseau
        session.clear()
    else:
        if new_admin:
            _set_setting("admin_password_hash", generate_password_hash(new_admin))
            session["role"] = "admin"  # on reste connecté : pas de verrouillage involontaire
            session.permanent = True
        if new_staff:
            _set_setting("staff_password_hash", generate_password_hash(new_staff))
        elif remove_staff:
            _set_setting("staff_password_hash", "")
    db.session.commit()
    return _settings_response()


# ========================================================= API: EXPORT/IMPORT
@app.route("/api/export", methods=["GET"])
@login_required("admin")
def api_export():
    data = export_all_data()
    buf = io.BytesIO(json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8"))
    fname = f"sauvegarde_pos_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    return send_file(buf, as_attachment=True, download_name=fname, mimetype="application/json")


@app.route("/api/import", methods=["POST"])
@login_required("admin")
def api_import():
    if "file" not in request.files:
        return jsonify({"error": "Aucun fichier fourni."}), 400
    f = request.files["file"]
    mode = request.form.get("mode", "replace")
    if mode not in ("replace", "merge"):
        return jsonify({"error": "Mode d'import inconnu."}), 400
    try:
        data = json.loads(f.read().decode("utf-8-sig"))
    except (ValueError, UnicodeDecodeError):
        return jsonify({"error": "Ce fichier n'est pas une sauvegarde valide (JSON attendu)."}), 400
    try:
        _run_backup()  # filet de sécurité avant toute importation
        result = import_all_data(data, mode=mode)
    except Exception as e:
        db.session.rollback()
        return jsonify({"error": f"Import impossible, aucune donnée n'a été modifiée : {e}"}), 400
    return jsonify({"ok": True, "result": result})


# ============================================================ API: SAUVEGARDES
BACKUPS_DIR = os.path.join(INSTANCE_DIR, "backups")
os.makedirs(BACKUPS_DIR, exist_ok=True)
DB_PATH = os.path.join(INSTANCE_DIR, "pos.db")
MAX_BACKUPS = 30


def _run_backup():
    """Copie sûre de la base (via l'API de sauvegarde SQLite, compatible avec le
    mode WAL et une base en cours d'utilisation) vers instance/backups/."""
    import sqlite3
    if not os.path.exists(DB_PATH):
        return None
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    dest_path = os.path.join(BACKUPS_DIR, f"pos_{timestamp}.db")
    src = sqlite3.connect(DB_PATH)
    dst = sqlite3.connect(dest_path)
    with dst:
        src.backup(dst)
    src.close()
    dst.close()
    _prune_old_backups()
    return dest_path


def _prune_old_backups():
    files = sorted(
        f for f in os.listdir(BACKUPS_DIR) if f.startswith("pos_") and f.endswith(".db")
    )
    while len(files) > MAX_BACKUPS:
        oldest = files.pop(0)
        try:
            os.remove(os.path.join(BACKUPS_DIR, oldest))
        except OSError:
            pass


def _auto_backup_loop():
    """Sauvegarde périodique en arrière-plan, fréquence réglable dans Paramètres
    (0 = désactivé). Tourne dans un thread séparé, ne bloque jamais la caisse."""
    while True:
        try:
            with app.app_context():
                minutes = int(get_settings().get("auto_backup_minutes", "30") or 0)
            if minutes > 0:
                _run_backup()
                time.sleep(minutes * 60)
            else:
                time.sleep(60)  # revérifie le réglage chaque minute si désactivé
        except Exception:
            time.sleep(60)


@app.route("/api/backups", methods=["GET"])
@login_required("admin")
def api_backups_list():
    files = sorted(
        (f for f in os.listdir(BACKUPS_DIR) if f.startswith("pos_") and f.endswith(".db")),
        reverse=True,
    )
    result = []
    for f in files:
        path = os.path.join(BACKUPS_DIR, f)
        stat = os.stat(path)
        result.append({
            "filename": f,
            "size_kb": round(stat.st_size / 1024, 1),
            "created_at": iso_utc(datetime.utcfromtimestamp(stat.st_mtime)),
        })
    return jsonify(result)


@app.route("/api/backups/run", methods=["POST"])
@login_required("admin")
def api_backups_run():
    path = _run_backup()
    if not path:
        return jsonify({"error": "Aucune base de données à sauvegarder pour le moment."}), 400
    return jsonify({"ok": True, "filename": os.path.basename(path)})


@app.route("/api/backups/<path:filename>", methods=["GET"])
@login_required("admin")
def api_backups_download(filename):
    safe_name = os.path.basename(filename)
    path = os.path.join(BACKUPS_DIR, safe_name)
    if not os.path.exists(path):
        abort(404)
    return send_file(path, as_attachment=True, download_name=safe_name)


# ---------------------------------------------------------------------------
with app.app_context():
    db.create_all()
    ensure_settings_defaults()
    if Category.query.count() == 0:
        # Petites données de démo pour démarrer
        c1 = Category(name="Boissons", kind="boisson", color="#0984e3", position=1)
        c2 = Category(name="Nourriture", kind="nourriture", color="#e17055", position=2)
        c3 = Category(name="Évènements", kind="evenement", color="#6c5ce7", position=3)
        db.session.add_all([c1, c2, c3])
        db.session.commit()

# Sauvegarde automatique en arrière-plan (fréquence réglable dans Paramètres,
# 0 = désactivé). daemon=True : le thread s'arrête proprement avec le serveur.
threading.Thread(target=_auto_backup_loop, daemon=True).start()


if __name__ == "__main__":
    # Par défaut l'application n'écoute que sur cet ordinateur (127.0.0.1). L'ouverture au réseau local
    # (mobile, tablette...) se règle dans Paramètres (ou, pour forcer : POS_HOST=0.0.0.0 python app.py ; POS_PORT pour le port).
    # threaded=True est nécessaire pour que le flux temps réel de l'écran cuisine
    # (connexion longue durée) ne bloque pas les autres requêtes.
    _host, _port = listen_host(), int(os.environ.get("POS_PORT", "5000"))
    app.config["LISTEN_HOST"], app.config["LISTEN_PORT"] = _host, _port
    app.run(host=_host, port=_port, debug=False, threaded=True)
