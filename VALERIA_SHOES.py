# -*- coding: utf-8 -*-
"""VALERIA SHOES — native Windows desktop store.

UI: PySide6 native widgets (no HTML, no Chromium, no browser window).
Backend: Flask + Flask-SQLAlchemy, called in-process through Flask's test client.
No HTTP server is started and no localhost port is opened.
"""
from __future__ import annotations

import os
import re
import sys
import uuid
import shutil
import secrets
from pathlib import Path
from datetime import datetime
from urllib.parse import urlencode

from flask import Flask, abort, jsonify, request, session
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import or_
from werkzeug.security import generate_password_hash, check_password_hash

from PySide6.QtCore import Qt, QSize, QUrl
from PySide6.QtGui import QPixmap, QIcon, QFont, QDesktopServices
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QFrame, QLabel, QPushButton,
    QLineEdit, QVBoxLayout, QHBoxLayout, QGridLayout, QStackedWidget,
    QScrollArea, QComboBox, QMessageBox, QDialog, QFormLayout, QTextEdit,
    QSpinBox, QDoubleSpinBox, QFileDialog, QTableWidget, QTableWidgetItem,
    QHeaderView, QAbstractItemView, QButtonGroup, QRadioButton, QSplitter,
    QSizePolicy, QSpacerItem, QInputDialog
)

APP_NAME = "VALERIA SHOES"
APP_VERSION = "0.6.4"


def app_root() -> Path:
    """Directory containing the .py file or the built .exe."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


ROOT = app_root()
PUBLIC_DIR = ROOT / "public"
PRODUCTS_DIR = PUBLIC_DIR / "images" / "products"
INSTANCE_DIR = ROOT / "instance"
USERS_FILE = ROOT / "users.txt"
DB_FILE = INSTANCE_DIR / "valeria_shoes.db"
INSTANCE_DIR.mkdir(parents=True, exist_ok=True)
PRODUCTS_DIR.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------------------
# Flask backend. It is never served over HTTP: PySide6 calls it in-process.
# ---------------------------------------------------------------------------
flask_app = Flask("valeria_shoes_backend")
flask_app.config.update(
    SECRET_KEY=os.getenv("VALERIA_SECRET_KEY") or secrets.token_hex(32),
    SQLALCHEMY_DATABASE_URI=f"sqlite:///{DB_FILE.as_posix()}",
    SQLALCHEMY_TRACK_MODIFICATIONS=False,
    SESSION_COOKIE_HTTPONLY=True,
)
db = SQLAlchemy(flask_app)


class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(180), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="buyer")
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)


class Product(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(180), nullable=False)
    brand = db.Column(db.String(80), nullable=False)
    category = db.Column(db.String(80), nullable=False, default="Кроссовки")
    price = db.Column(db.Integer, nullable=False)
    old_price = db.Column(db.Integer, nullable=False, default=0)
    stock = db.Column(db.Integer, nullable=False, default=0)
    sizes = db.Column(db.String(160), nullable=False, default="36,37,38,39,40,41,42")
    color = db.Column(db.String(60), nullable=False, default="Белый")
    season = db.Column(db.String(60), nullable=False, default="Демисезон")
    description = db.Column(db.Text, nullable=False, default="")
    photo = db.Column(db.String(180), nullable=False, default="court-white.jpg")
    rating = db.Column(db.Float, nullable=False, default=4.8)
    reviews = db.Column(db.Integer, nullable=False, default=0)
    active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)


class Favorite(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey("product.id"), nullable=False)
    __table_args__ = (db.UniqueConstraint("user_id", "product_id"),)


class Order(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    total = db.Column(db.Integer, nullable=False)
    address = db.Column(db.String(300), nullable=False)
    payment_method = db.Column(db.String(80), nullable=False)
    status = db.Column(db.String(60), nullable=False, default="Новый")
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)


class OrderItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey("order.id"), nullable=False)
    product_id = db.Column(db.Integer, nullable=True)
    product_name = db.Column(db.String(180), nullable=False)
    price = db.Column(db.Integer, nullable=False)
    quantity = db.Column(db.Integer, nullable=False)
    photo = db.Column(db.String(180), nullable=False, default="court-white.jpg")


def _json_product(product: Product) -> dict:
    return {
        "id": product.id, "name": product.name, "brand": product.brand,
        "category": product.category, "price": product.price,
        "old_price": product.old_price, "stock": product.stock,
        "sizes": product.sizes, "color": product.color,
        "season": product.season, "description": product.description,
        "photo": product.photo, "rating": product.rating,
        "reviews": product.reviews, "active": product.active,
    }


def _file_accounts() -> dict[str, dict]:
    """Read users.txt. Only a record marked 'admin' grants admin access."""
    records: dict[str, dict] = {}
    if not USERS_FILE.exists():
        return records
    for raw in USERS_FILE.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split("|")
        if len(parts) < 3:
            continue
        # Current format: name|email|password_hash|role
        if len(parts) >= 4:
            name, email, password_hash, role = parts[0], parts[1], parts[2], parts[3]
        else:
            # Previous three-part format: admin|email|password or admin|password|email
            first, second, third = parts[0], parts[1], parts[2]
            if first.lower() == "admin":
                if "@" in second:
                    name, email, password_hash, role = "Администратор", second, third, "admin"
                else:
                    name, email, password_hash, role = "Администратор", third, second, "admin"
            else:
                name, email, password_hash, role = first, second, third, "buyer"
        email = email.strip().lower()
        if email:
            stored_password = password_hash.strip()
            # Migrate older users.txt records containing plain passwords to hashes.
            if stored_password and not stored_password.startswith(("scrypt:", "pbkdf2:")):
                stored_password = generate_password_hash(stored_password)
            records[email] = {"name": name.strip(), "email": email,
                              "password_hash": stored_password,
                              "role": "admin" if role.strip().lower() == "admin" else "buyer"}
    return records


def _write_accounts(records: dict[str, dict]) -> None:
    lines = [
        "# VALERIA SHOES accounts",
        "# Format: name|email|password_hash|role",
        "# Passwords are stored as hashes, never as plain text.",
    ]
    for rec in records.values():
        lines.append("|".join((rec["name"], rec["email"], rec["password_hash"], rec["role"])))
    USERS_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _is_admin_record(email: str) -> bool:
    rec = _file_accounts().get((email or "").lower())
    return bool(rec and rec.get("role") == "admin")


def initialize_backend() -> str | None:
    """Create DB, synchronize users.txt and seed catalog; returns first-run admin password once."""
    with flask_app.app_context():
        db.create_all()
        accounts = _file_accounts()
        bootstrap_password = None
        # Normalize legacy account formats once at startup.
        if USERS_FILE.exists() and accounts:
            _write_accounts(accounts)
        if not any(r.get("role") == "admin" for r in accounts.values()):
            # A one-time password is shown locally on first launch.
            bootstrap_password = secrets.token_urlsafe(10)
            email = "admin@valeria.local"
            accounts[email] = {
                "name": "Администратор", "email": email,
                "password_hash": generate_password_hash(bootstrap_password), "role": "admin"
            }
            _write_accounts(accounts)

        for rec in accounts.values():
            user = User.query.filter_by(email=rec["email"]).first()
            if not user:
                user = User(name=rec["name"] or rec["email"].split("@")[0],
                            email=rec["email"], password_hash=rec["password_hash"] or "",
                            role=rec["role"])
                db.session.add(user)
            else:
                user.name = rec["name"] or user.name
                user.password_hash = rec["password_hash"] or user.password_hash
                # Admin status is controlled by users.txt, not by a public form.
                user.role = rec["role"]
        db.session.commit()

        if Product.query.count() == 0:
            samples = [
                ("Nike Air Force 1", "Nike", "Кроссовки", 12990, 15990, 25, "36,37,38,39,40,41,42,43", "Белый", "Демисезон", "Классические белые кроссовки на каждый день.", "court-white.jpg", 4.9, 127),
                ("Adidas Samba", "Adidas", "Кеды", 11990, 14990, 18, "37,38,39,40,41,42,43", "Чёрный", "Демисезон", "Лаконичная модель для городского образа.", "street-black.jpg", 4.8, 98),
                ("New Balance 530", "New Balance", "Кроссовки", 13990, 16990, 10, "38,39,40,41,42,43,44", "Серый", "Демисезон", "Комфортная амортизация и спортивный силуэт.", "velocity-grey.jpg", 4.9, 74),
                ("Puma Suede", "Puma", "Кеды", 7990, 9990, 0, "36,37,38,39,40,41", "Чёрный", "Всесезон", "Замшевые кеды с классическим дизайном.", "classic-black.jpg", 4.7, 61),
                ("Nike Dunk Low Pink", "Nike", "Кроссовки", 10990, 12990, 12, "36,37,38,39,40,41,42", "Розовый", "Весна", "Яркая повседневная модель.", "court-white.jpg", 4.8, 42),
                ("Street Classic", "Reebok", "Кеды", 6990, 8990, 8, "37,38,39,40,41,42", "Чёрный", "Всесезон", "Универсальная пара для города.", "street-black.jpg", 4.6, 29),
            ]
            for row in samples:
                db.session.add(Product(name=row[0], brand=row[1], category=row[2], price=row[3],
                    old_price=row[4], stock=row[5], sizes=row[6], color=row[7], season=row[8],
                    description=row[9], photo=row[10], rating=row[11], reviews=row[12]))
            db.session.commit()
        return bootstrap_password


def _current_user() -> User | None:
    email = session.get("user_email")
    return User.query.filter_by(email=email).first() if email else None


def _require_login() -> User:
    user = _current_user()
    if not user:
        abort(401, description="Войдите в аккаунт для этого действия.")
    return user


def _require_admin() -> User:
    user = _require_login()
    if user.role != "admin" or not _is_admin_record(user.email):
        abort(403, description="Доступ только для администратора.")
    return user


@flask_app.get("/api/products")
def api_products():
    query = Product.query.filter_by(active=True)
    q = request.args.get("q", "").strip().lower()
    brand = request.args.get("brand", "Все бренды")
    category = request.args.get("category", "Все категории")
    sort = request.args.get("sort", "popular")
    if q:
        query = query.filter(or_(Product.name.ilike(f"%{q}%"), Product.brand.ilike(f"%{q}%"), Product.description.ilike(f"%{q}%")))
    if brand and brand != "Все бренды":
        query = query.filter_by(brand=brand)
    if category and category != "Все категории":
        query = query.filter_by(category=category)
    if sort == "price_asc":
        query = query.order_by(Product.price.asc())
    elif sort == "price_desc":
        query = query.order_by(Product.price.desc())
    else:
        query = query.order_by(Product.rating.desc(), Product.created_at.desc())
    return jsonify([_json_product(p) for p in query.all()])


@flask_app.post("/api/register")
def api_register():
    data = request.get_json(silent=True) or {}
    name, email, password = (str(data.get(k, "")).strip() for k in ("name", "email", "password"))
    email = email.lower()
    if len(name) < 2 or "@" not in email or len(password) < 6:
        return jsonify(ok=False, error="Проверь имя, email и пароль (минимум 6 символов)."), 400
    if User.query.filter_by(email=email).first():
        return jsonify(ok=False, error="Аккаунт с таким email уже существует."), 409
    rec = {"name": name, "email": email, "password_hash": generate_password_hash(password), "role": "buyer"}
    accounts = _file_accounts()
    accounts[email] = rec
    _write_accounts(accounts)
    db.session.add(User(**rec))
    db.session.commit()
    session["user_email"] = email
    return jsonify(ok=True, user={"name": name, "email": email, "role": "buyer"})


@flask_app.post("/api/login")
def api_login():
    data = request.get_json(silent=True) or {}
    email = str(data.get("email", "")).strip().lower()
    password = str(data.get("password", ""))
    user = User.query.filter_by(email=email).first()
    rec = _file_accounts().get(email)
    if not user or not rec or not rec.get("password_hash") or not check_password_hash(rec["password_hash"], password):
        return jsonify(ok=False, error="Неверный email или пароль."), 401
    # Never trust a role supplied by the GUI or a database-only value.
    user.role = "admin" if rec.get("role") == "admin" else "buyer"
    db.session.commit()
    session["user_email"] = email
    return jsonify(ok=True, user={"name": user.name, "email": user.email, "role": user.role})


@flask_app.post("/api/logout")
def api_logout():
    session.clear()
    return jsonify(ok=True)


@flask_app.get("/api/session")
def api_session():
    user = _current_user()
    if not user:
        return jsonify(user=None)
    rec = _file_accounts().get(user.email, {})
    role = "admin" if rec.get("role") == "admin" else "buyer"
    return jsonify(user={"name": user.name, "email": user.email, "role": role})


def _cart_dict() -> dict[str, int]:
    raw = session.get("cart", {})
    return {str(k): max(1, int(v)) for k, v in raw.items() if str(k).isdigit()}


@flask_app.get("/api/cart")
def api_cart():
    items = []
    total = 0
    for pid, quantity in _cart_dict().items():
        product = db.session.get(Product, int(pid))
        if not product:
            continue
        line = product.price * quantity
        total += line
        items.append({"product": _json_product(product), "quantity": quantity, "line_total": line})
    return jsonify(items=items, total=total, count=sum(x["quantity"] for x in items))


@flask_app.post("/api/cart/add")
def api_cart_add():
    data = request.get_json(silent=True) or {}
    product = db.session.get(Product, int(data.get("product_id", 0)))
    quantity = max(1, min(20, int(data.get("quantity", 1))))
    if not product or not product.active:
        return jsonify(ok=False, error="Товар не найден."), 404
    cart = _cart_dict()
    current = cart.get(str(product.id), 0)
    if current + quantity > product.stock:
        return jsonify(ok=False, error="Недостаточно товара на складе."), 409
    cart[str(product.id)] = current + quantity
    session["cart"] = cart
    return jsonify(ok=True)


@flask_app.post("/api/cart/remove")
def api_cart_remove():
    data = request.get_json(silent=True) or {}
    cart = _cart_dict()
    cart.pop(str(data.get("product_id", "")), None)
    session["cart"] = cart
    return jsonify(ok=True)


@flask_app.get("/api/favorites")
def api_favorites():
    user = _require_login()
    ids = [x.product_id for x in Favorite.query.filter_by(user_id=user.id).all()]
    products = Product.query.filter(Product.id.in_(ids)).all() if ids else []
    return jsonify([_json_product(p) for p in products])


@flask_app.post("/api/favorites/toggle")
def api_favorite_toggle():
    user = _require_login()
    data = request.get_json(silent=True) or {}
    pid = int(data.get("product_id", 0))
    product = db.session.get(Product, pid)
    if not product:
        return jsonify(ok=False, error="Товар не найден."), 404
    fav = Favorite.query.filter_by(user_id=user.id, product_id=pid).first()
    if fav:
        db.session.delete(fav)
        added = False
    else:
        db.session.add(Favorite(user_id=user.id, product_id=pid))
        added = True
    db.session.commit()
    return jsonify(ok=True, added=added)


@flask_app.get("/api/orders")
def api_orders():
    user = _require_login()
    orders = Order.query.filter_by(user_id=user.id).order_by(Order.created_at.desc()).all()
    result = []
    for order in orders:
        rows = OrderItem.query.filter_by(order_id=order.id).all()
        result.append({"id": order.id, "total": order.total, "address": order.address,
            "payment_method": order.payment_method, "status": order.status,
            "created_at": order.created_at.strftime("%d.%m.%Y %H:%M"),
            "items": [{"name": r.product_name, "price": r.price, "quantity": r.quantity} for r in rows]})
    return jsonify(result)


@flask_app.post("/api/checkout")
def api_checkout():
    user = _require_login()
    data = request.get_json(silent=True) or {}
    address = str(data.get("address", "")).strip()
    payment = str(data.get("payment_method", "Оплата при получении"))
    if len(address) < 8:
        return jsonify(ok=False, error="Укажи полный адрес доставки."), 400
    cart = _cart_dict()
    if not cart:
        return jsonify(ok=False, error="Корзина пуста."), 400
    total = 0
    products = []
    for pid, quantity in cart.items():
        product = db.session.get(Product, int(pid))
        if not product or product.stock < quantity:
            return jsonify(ok=False, error="Один из товаров закончился. Обнови корзину."), 409
        total += product.price * quantity
        products.append((product, quantity))
    order = Order(user_id=user.id, total=total, address=address,
                  payment_method=payment, status="Новый")
    db.session.add(order)
    db.session.flush()
    for product, quantity in products:
        db.session.add(OrderItem(order_id=order.id, product_id=product.id,
            product_name=product.name, price=product.price, quantity=quantity, photo=product.photo))
        product.stock -= quantity
    db.session.commit()
    session["cart"] = {}
    return jsonify(ok=True, order_id=order.id, total=total)


@flask_app.get("/api/admin/products")
def api_admin_products():
    _require_admin()
    return jsonify([_json_product(p) for p in Product.query.order_by(Product.id.desc()).all()])


@flask_app.post("/api/admin/products")
def api_admin_product_create():
    _require_admin()
    data = request.get_json(silent=True) or {}
    try:
        product = Product(
            name=str(data.get("name", "")).strip(), brand=str(data.get("brand", "Другое")).strip(),
            category=str(data.get("category", "Кроссовки")).strip(), price=int(data.get("price", 0)),
            old_price=int(data.get("old_price", 0)), stock=max(0, int(data.get("stock", 0))),
            sizes=str(data.get("sizes", "36,37,38,39,40,41,42")), color=str(data.get("color", "Белый")),
            season=str(data.get("season", "Демисезон")), description=str(data.get("description", "")),
            photo=str(data.get("photo", "court-white.jpg")), rating=5.0, reviews=0,
        )
        if len(product.name) < 2 or product.price <= 0:
            return jsonify(ok=False, error="Укажи название и корректную цену."), 400
        db.session.add(product)
        db.session.commit()
        return jsonify(ok=True, product=_json_product(product))
    except (TypeError, ValueError):
        return jsonify(ok=False, error="Проверь цену и количество."), 400


@flask_app.patch("/api/admin/products/<int:product_id>")
def api_admin_product_update(product_id: int):
    _require_admin()
    product = db.session.get(Product, product_id)
    if not product:
        return jsonify(ok=False, error="Товар не найден."), 404
    data = request.get_json(silent=True) or {}
    for field in ("name", "brand", "category", "sizes", "color", "season", "description", "photo"):
        if field in data:
            setattr(product, field, str(data[field]))
    for field in ("price", "old_price", "stock"):
        if field in data:
            try:
                setattr(product, field, max(0, int(data[field])))
            except (TypeError, ValueError):
                return jsonify(ok=False, error="Проверь числовые поля."), 400
    db.session.commit()
    return jsonify(ok=True, product=_json_product(product))


@flask_app.delete("/api/admin/products/<int:product_id>")
def api_admin_product_delete(product_id: int):
    _require_admin()
    product = db.session.get(Product, product_id)
    if not product:
        return jsonify(ok=False, error="Товар не найден."), 404
    product.active = False
    db.session.commit()
    return jsonify(ok=True)


@flask_app.post("/api/admin/products/price-floor-preview")
def api_price_floor_preview():
    _require_admin()
    data = request.get_json(silent=True) or {}
    try:
        floor = int(data.get("minimum_price", 0))
        if floor < 1:
            raise ValueError
    except (TypeError, ValueError):
        return jsonify(ok=False, error="Минимальная цена должна быть целым числом больше нуля."), 400
    query = Product.query.filter(Product.price < floor)
    sample = query.order_by(Product.price.asc()).limit(8).all()
    return jsonify(ok=True, count=query.count(), minimum_price=floor,
                   examples=[{"name": p.name, "price": p.price} for p in sample])


@flask_app.post("/api/admin/products/prices-floor")
def api_prices_floor():
    _require_admin()
    data = request.get_json(silent=True) or {}
    try:
        floor = int(data.get("minimum_price", 0))
        if floor < 1:
            raise ValueError
    except (TypeError, ValueError):
        return jsonify(ok=False, error="Минимальная цена должна быть целым числом больше нуля."), 400
    changed = Product.query.filter(Product.price < floor).update(
        {Product.price: floor}, synchronize_session=False
    )
    db.session.commit()
    return jsonify(ok=True, changed=changed, minimum_price=floor,
                   message=f"Обновлено товаров: {changed}. Новая минимальная цена: {floor} ₽.")


@flask_app.get("/api/admin/users")
def api_admin_users():
    _require_admin()
    users = User.query.order_by(User.created_at.desc()).all()
    return jsonify([{"name": u.name, "email": u.email,
                     "role": "admin" if _is_admin_record(u.email) else "buyer"} for u in users])


# ---------------------------------------------------------------------------
# Native desktop UI — it looks like the storefront, but is not HTML.
# ---------------------------------------------------------------------------
PURPLE = "#8b35f4"
PINK = "#d34be8"
BG = "#0c0914"
PANEL = "#171123"
PANEL_2 = "#21172f"
TEXT = "#f7f1ff"
MUTED = "#a99bbd"
BORDER = "#39294e"

APP_QSS = f"""
QWidget {{ background: {BG}; color: {TEXT}; font-family: 'Segoe UI'; font-size: 10pt; }}
QMainWindow {{ background: {BG}; }}
QFrame#Sidebar {{ background: #110c1c; border-right: 1px solid {BORDER}; }}
QFrame#Topbar {{ background: #130e20; border-bottom: 1px solid {BORDER}; }}
QFrame#Panel, QFrame.ProductCard {{ background: {PANEL}; border: 1px solid {BORDER}; border-radius: 16px; }}
QFrame#Hero {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #24113c, stop:0.58 #3c176d, stop:1 #170e2a); border: 1px solid #6735a0; border-radius: 20px; }}
QLabel#Brand {{ font-size: 20pt; font-weight: 800; letter-spacing: 1px; }}
QLabel#PageTitle {{ font-size: 22pt; font-weight: 800; }}
QLabel#HeroTitle {{ font-size: 29pt; font-weight: 900; }}
QLabel#Muted {{ color: {MUTED}; }}
QPushButton {{ background: {PANEL_2}; color: {TEXT}; border: 1px solid {BORDER}; border-radius: 10px; padding: 9px 14px; font-weight: 600; }}
QPushButton:hover {{ background: #322049; border-color: {PURPLE}; }}
QPushButton#Primary {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 {PURPLE}, stop:1 {PINK}); border: 0; color: white; }}
QPushButton#Primary:hover {{ background: #a54cff; }}
QPushButton#Nav {{ text-align: left; padding: 13px 16px; border: 0; background: transparent; color: #c8badb; font-size: 11pt; }}
QPushButton#Nav:checked {{ background: #39205a; color: white; border: 1px solid #7040aa; }}
QLineEdit, QTextEdit, QComboBox, QSpinBox, QDoubleSpinBox {{ background: #100c19; color: {TEXT}; border: 1px solid {BORDER}; border-radius: 9px; padding: 9px; selection-background-color: {PURPLE}; }}
QComboBox QAbstractItemView {{ background: #1b1428; color: white; selection-background-color: {PURPLE}; }}
QTableWidget {{ background: {PANEL}; alternate-background-color: #1e172b; gridline-color: {BORDER}; border: 1px solid {BORDER}; border-radius: 10px; }}
QHeaderView::section {{ background: #241832; color: white; padding: 9px; border: 0; }}
QScrollArea {{ border: 0; background: transparent; }}
QScrollBar:vertical {{ background: #140f20; width: 11px; border-radius: 5px; }}
QScrollBar::handle:vertical {{ background: #65418c; border-radius: 5px; min-height: 24px; }}
QDialog {{ background: #151020; }}
QCheckBox, QRadioButton {{ spacing: 8px; }}
"""


def money(value: int | float) -> str:
    return f"{int(value):,}".replace(",", " ") + " ₽"


def product_image_path(filename: str) -> Path:
    candidate = (PRODUCTS_DIR / Path(filename).name).resolve()
    try:
        candidate.relative_to(PRODUCTS_DIR.resolve())
    except ValueError:
        candidate = PRODUCTS_DIR / "court-white.jpg"
    if not candidate.exists():
        candidate = PRODUCTS_DIR / "court-white.jpg"
    return candidate


def styled_button(text: str, primary: bool = False) -> QPushButton:
    button = QPushButton(text)
    if primary:
        button.setObjectName("Primary")
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    return button


class AccountDialog(QDialog):
    def __init__(self, parent=None, mode="login"):
        super().__init__(parent)
        self.setWindowTitle("Аккаунт — VALERIA SHOES")
        self.setMinimumWidth(410)
        self.result_data = None
        layout = QVBoxLayout(self)
        title = QLabel("С возвращением" if mode == "login" else "Создать аккаунт")
        title.setObjectName("PageTitle")
        layout.addWidget(title)
        subtitle = QLabel("Войдите, чтобы продолжить покупки." if mode == "login" else "Регистрация покупателя")
        subtitle.setObjectName("Muted")
        layout.addWidget(subtitle)
        form = QFormLayout()
        self.name = QLineEdit(); self.name.setPlaceholderText("Ваше имя")
        self.email = QLineEdit(); self.email.setPlaceholderText("name@example.com")
        self.password = QLineEdit(); self.password.setPlaceholderText("Пароль")
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        form.addRow("Имя", self.name) if mode == "register" else None
        form.addRow("Email", self.email)
        form.addRow("Пароль", self.password)
        layout.addLayout(form)
        self.error = QLabel(""); self.error.setStyleSheet("color:#ff7272")
        layout.addWidget(self.error)
        row = QHBoxLayout()
        submit = styled_button("Войти" if mode == "login" else "Зарегистрироваться", True)
        cancel = styled_button("Отмена")
        row.addWidget(submit); row.addWidget(cancel)
        layout.addLayout(row)
        submit.clicked.connect(self.submit)
        cancel.clicked.connect(self.reject)
        self.mode = mode

    def submit(self):
        if self.mode == "register":
            self.result_data = {"name": self.name.text().strip(), "email": self.email.text().strip(), "password": self.password.text()}
        else:
            self.result_data = {"email": self.email.text().strip(), "password": self.password.text()}
        self.accept()


class ProductDialog(QDialog):
    def __init__(self, parent=None, product: dict | None = None):
        super().__init__(parent)
        self.setWindowTitle("Товар — VALERIA SHOES")
        self.setMinimumWidth(520)
        self.product = product or {}
        self.photo_source = ""
        layout = QVBoxLayout(self)
        title = QLabel("Редактировать товар" if product else "Добавить товар")
        title.setObjectName("PageTitle")
        layout.addWidget(title)
        form = QFormLayout()
        self.name = QLineEdit(self.product.get("name", ""))
        self.brand = QComboBox(); self.brand.setEditable(True); self.brand.addItems(["Nike", "Adidas", "Puma", "New Balance", "Reebok", "Другое"]); self.brand.setCurrentText(self.product.get("brand", "Nike"))
        self.category = QComboBox(); self.category.setEditable(True); self.category.addItems(["Кроссовки", "Кеды", "Ботинки", "Туфли", "Сандалии"]); self.category.setCurrentText(self.product.get("category", "Кроссовки"))
        self.price = QSpinBox(); self.price.setRange(1, 10000000); self.price.setValue(int(self.product.get("price", 10000)))
        self.old_price = QSpinBox(); self.old_price.setRange(0, 10000000); self.old_price.setValue(int(self.product.get("old_price", 0)))
        self.stock = QSpinBox(); self.stock.setRange(0, 100000); self.stock.setValue(int(self.product.get("stock", 10)))
        self.sizes = QLineEdit(self.product.get("sizes", "36,37,38,39,40,41,42"))
        self.color = QLineEdit(self.product.get("color", "Белый"))
        self.season = QLineEdit(self.product.get("season", "Демисезон"))
        self.description = QTextEdit(); self.description.setPlainText(self.product.get("description", "")); self.description.setFixedHeight(90)
        self.photo_label = QLabel(self.product.get("photo", "court-white.jpg")); self.photo_label.setObjectName("Muted")
        photo_row = QHBoxLayout(); pick = styled_button("Выбрать фото…"); pick.clicked.connect(self.pick_photo); photo_row.addWidget(self.photo_label, 1); photo_row.addWidget(pick)
        form.addRow("Название", self.name); form.addRow("Бренд", self.brand); form.addRow("Категория", self.category)
        form.addRow("Цена, ₽", self.price); form.addRow("Старая цена, ₽", self.old_price); form.addRow("Остаток", self.stock)
        form.addRow("Размеры", self.sizes); form.addRow("Цвет", self.color); form.addRow("Сезон", self.season)
        form.addRow("Описание", self.description); form.addRow("Фотография", photo_row)
        layout.addLayout(form)
        buttons = QHBoxLayout(); save = styled_button("Сохранить товар", True); cancel = styled_button("Отмена")
        buttons.addWidget(save); buttons.addWidget(cancel); layout.addLayout(buttons)
        save.clicked.connect(self.accept); cancel.clicked.connect(self.reject)

    def pick_photo(self):
        filename, _ = QFileDialog.getOpenFileName(self, "Выбрать фотографию", "", "Изображения (*.png *.jpg *.jpeg *.webp)")
        if filename:
            self.photo_source = filename
            self.photo_label.setText(Path(filename).name)

    def values(self):
        photo = self.product.get("photo", "court-white.jpg")
        if self.photo_source:
            suffix = Path(self.photo_source).suffix.lower() or ".jpg"
            photo = f"product_{uuid.uuid4().hex[:12]}{suffix}"
            shutil.copy2(self.photo_source, PRODUCTS_DIR / photo)
        return {
            "name": self.name.text().strip(), "brand": self.brand.currentText().strip(),
            "category": self.category.currentText().strip(), "price": self.price.value(),
            "old_price": self.old_price.value(), "stock": self.stock.value(),
            "sizes": self.sizes.text().strip(), "color": self.color.text().strip(),
            "season": self.season.text().strip(), "description": self.description.toPlainText().strip(),
            "photo": photo,
        }


class ProductCard(QFrame):
    def __init__(self, product: dict, parent_window):
        super().__init__()
        self.product = product
        self.parent_window = parent_window
        self.setObjectName("ProductCard")
        self.setMinimumWidth(210)
        self.setMaximumWidth(280)
        layout = QVBoxLayout(self); layout.setContentsMargins(12, 12, 12, 12); layout.setSpacing(7)
        picture = QLabel(); picture.setAlignment(Qt.AlignmentFlag.AlignCenter); picture.setFixedHeight(175)
        picture.setStyleSheet("background:#211a2b;border-radius:12px;")
        pix = QPixmap(str(product_image_path(product.get("photo", ""))))
        if not pix.isNull():
            picture.setPixmap(pix.scaled(245, 170, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        else:
            picture.setText("VALERIA SHOES")
        layout.addWidget(picture)
        brand = QLabel(f"{product['brand']}  ·  {product['category']}"); brand.setObjectName("Muted")
        name = QLabel(product["name"]); name.setWordWrap(True); name.setStyleSheet("font-size:12pt;font-weight:700")
        rating = QLabel(f"★ {product['rating']:.1f}  ({product['reviews']} отзывов)"); rating.setStyleSheet("color:#ffc85a")
        price_row = QHBoxLayout(); price = QLabel(money(product["price"])); price.setStyleSheet("font-size:16pt;font-weight:800;color:#f7eaff")
        if product.get("old_price", 0) > product["price"]:
            old = QLabel(money(product["old_price"])); old.setStyleSheet("color:#837890;text-decoration:line-through")
            price_row.addWidget(price); price_row.addWidget(old); price_row.addStretch(1)
        else:
            price_row.addWidget(price); price_row.addStretch(1)
        stock = QLabel(f"● В наличии: {product['stock']} шт." if product["stock"] > 0 else "● Нет в наличии")
        stock.setStyleSheet("color:#65d98c" if product["stock"] > 0 else "color:#ff6c78")
        layout.addWidget(brand); layout.addWidget(name); layout.addWidget(rating); layout.addLayout(price_row); layout.addWidget(stock)
        buttons = QHBoxLayout(); add = styled_button("В корзину", True); fav = styled_button("♡")
        add.setEnabled(product["stock"] > 0); add.clicked.connect(lambda: parent_window.add_to_cart(product["id"]))
        fav.setFixedWidth(48); fav.clicked.connect(lambda: parent_window.toggle_favorite(product["id"]))
        buttons.addWidget(add, 1); buttons.addWidget(fav)
        layout.addLayout(buttons)


class MainWindow(QMainWindow):
    def __init__(self, first_admin_password: str | None = None):
        super().__init__()
        self.setWindowTitle("VALERIA SHOES — Магазин")
        self.setMinimumSize(1180, 760); self.resize(1480, 920)
        icon_path = PUBLIC_DIR / "valeria_shoes.ico"
        if icon_path.exists(): self.setWindowIcon(QIcon(str(icon_path)))
        self.client = flask_app.test_client()
        self.user = None
        self.page_name = "catalog"
        self.products_cache = []
        self.search_text = ""
        self.brand_filter = "Все бренды"
        self.sort_order = "popular"
        self._build_ui()
        self.refresh_session()
        self.show_page("catalog")
        if first_admin_password:
            QMessageBox.information(self, "Первый запуск — VALERIA SHOES",
                "Создан аккаунт администратора.\n\nEmail: admin@valeria.local\n"
                f"Пароль: {first_admin_password}\n\nПароль показывается только сейчас. Он сохранён в users.txt в виде хэша.")

    def _build_ui(self):
        central = QWidget(); self.setCentralWidget(central)
        root = QHBoxLayout(central); root.setContentsMargins(0, 0, 0, 0); root.setSpacing(0)
        sidebar = QFrame(); sidebar.setObjectName("Sidebar"); sidebar.setFixedWidth(225)
        side = QVBoxLayout(sidebar); side.setContentsMargins(18, 22, 18, 18); side.setSpacing(10)
        brand = QLabel("♛  VALERIA\n      SHOES"); brand.setObjectName("Brand"); brand.setStyleSheet("color:#e9d9ff;padding:6px 4px 18px")
        side.addWidget(brand)
        self.nav_group = QButtonGroup(self); self.nav_group.setExclusive(True)
        self.nav_buttons = {}
        nav_items = [("catalog", "⌂   Главная"), ("cart", "🛒  Корзина"), ("favorites", "♡   Избранное"), ("orders", "▤   Мои заказы"), ("admin", "⚙   Админ-панель")]
        for key, label in nav_items:
            btn = QPushButton(label); btn.setObjectName("Nav"); btn.setCheckable(True); btn.clicked.connect(lambda checked=False, k=key: self.show_page(k))
            self.nav_group.addButton(btn); self.nav_buttons[key] = btn; side.addWidget(btn)
        side.addStretch(1)
        version = QLabel(f"♛\nVALERIA SHOES\nv{APP_VERSION}\nНастольная версия")
        version.setAlignment(Qt.AlignmentFlag.AlignCenter); version.setStyleSheet("background:#1c142b;border:1px solid #493064;border-radius:14px;padding:18px;color:#bca5d8")
        side.addWidget(version)
        # Add the sidebar frame (a QWidget), not its QVBoxLayout.
        root.addWidget(sidebar)

        main = QVBoxLayout(); main.setContentsMargins(0, 0, 0, 0); main.setSpacing(0)
        top = QFrame(); top.setObjectName("Topbar"); top_layout = QHBoxLayout(top); top_layout.setContentsMargins(22, 14, 22, 14)
        self.page_title = QLabel("VALERIA SHOES"); self.page_title.setStyleSheet("font-size:14pt;font-weight:800")
        top_layout.addWidget(self.page_title); top_layout.addStretch(1)
        self.search = QLineEdit(); self.search.setPlaceholderText("⌕  Поиск товаров…"); self.search.setMinimumWidth(350); self.search.setMaximumWidth(520)
        self.search.returnPressed.connect(self.search_products); top_layout.addWidget(self.search)
        self.website_button = styled_button("Открыть веб-сайт")
        self.website_button.clicked.connect(self.open_website)
        self.website_button.setVisible(True)
        self.website_button.setToolTip("Открывает публичный сайт по актуальной ссылке из x.txt")
        top_layout.addWidget(self.website_button)
        self.account_button = styled_button("Войти"); self.account_button.clicked.connect(self.account_action); top_layout.addWidget(self.account_button)
        main.addWidget(top)
        self.stack = QStackedWidget(); main.addWidget(self.stack, 1)
        root.addLayout(main, 1)

    def api(self, method: str, path: str, data: dict | None = None):
        response = getattr(self.client, method.lower())(path, json=data) if data is not None else getattr(self.client, method.lower())(path)
        try: payload = response.get_json()
        except Exception: payload = {"error": response.get_data(as_text=True)[:300]}
        if response.status_code >= 400:
            raise RuntimeError((payload or {}).get("error") or f"Ошибка {response.status_code}")
        return payload

    def refresh_session(self):
        try: self.user = self.api("GET", "/api/session").get("user")
        except Exception: self.user = None
        if self.user:
            self.account_button.setText(self.user["name"] + "  ▾")
        else:
            self.account_button.setText("Войти")
        self.nav_buttons["admin"].setVisible(bool(self.user and self.user.get("role") == "admin"))

    def clear_stack(self):
        while self.stack.count():
            widget = self.stack.widget(0); self.stack.removeWidget(widget); widget.deleteLater()

    def show_page(self, page: str):
        if page == "admin" and not (self.user and self.user.get("role") == "admin"):
            page = "catalog"
        self.page_name = page
        if page in self.nav_buttons: self.nav_buttons[page].setChecked(True)
        self.clear_stack()
        if page == "catalog": widget = self.build_catalog()
        elif page == "cart": widget = self.build_cart()
        elif page == "favorites": widget = self.build_favorites()
        elif page == "orders": widget = self.build_orders()
        elif page == "admin": widget = self.build_admin()
        else: widget = self.build_catalog()
        self.stack.addWidget(widget); self.stack.setCurrentWidget(widget)

    def page_shell(self, title: str, subtitle: str = ""):
        page = QWidget(); outer = QVBoxLayout(page); outer.setContentsMargins(24, 20, 24, 24); outer.setSpacing(14)
        title_label = QLabel(title); title_label.setObjectName("PageTitle"); outer.addWidget(title_label)
        if subtitle:
            sub = QLabel(subtitle); sub.setObjectName("Muted"); outer.addWidget(sub)
        return page, outer

    def scroll_widget(self, parent_layout):
        scroll = QScrollArea(); scroll.setWidgetResizable(True); scroll.setFrameShape(QFrame.Shape.NoFrame)
        content = QWidget(); layout = QVBoxLayout(content); layout.setContentsMargins(0, 0, 8, 10)
        scroll.setWidget(content); parent_layout.addWidget(scroll, 1)
        return content, layout

    def build_catalog(self):
        page, outer = self.page_shell("Популярные товары", "Подбери пару для своего стиля — каталог VALERIA SHOES")
        hero = QFrame(); hero.setObjectName("Hero"); hero_layout = QHBoxLayout(hero); hero_layout.setContentsMargins(28, 22, 24, 22)
        text_col = QVBoxLayout(); headline = QLabel("VALERIA SHOES"); headline.setObjectName("HeroTitle")
        tagline = QLabel("Стиль. Комфорт. Качество."); tagline.setStyleSheet("font-size:17pt;color:#e5d7f5")
        description = QLabel("Новая пара — новое настроение."); description.setObjectName("Muted")
        go = styled_button("Перейти к покупкам  →", True); go.clicked.connect(lambda: self.search.setFocus())
        text_col.addWidget(headline); text_col.addWidget(tagline); text_col.addWidget(description); text_col.addSpacing(8); text_col.addWidget(go, 0, Qt.AlignmentFlag.AlignLeft); text_col.addStretch(1)
        hero_layout.addLayout(text_col, 2)
        hero_pic = QLabel(); hero_pic.setAlignment(Qt.AlignmentFlag.AlignCenter); hero_pic.setMinimumWidth(320)
        hero_pix = QPixmap(str(product_image_path("court-white.jpg")))
        if not hero_pix.isNull(): hero_pic.setPixmap(hero_pix.scaled(360, 205, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        hero_layout.addWidget(hero_pic, 1); outer.addWidget(hero)

        filter_row = QHBoxLayout(); filter_row.addWidget(QLabel("Бренд"))
        self.brand_combo = QComboBox(); self.brand_combo.addItems(["Все бренды", "Nike", "Adidas", "Puma", "New Balance", "Reebok", "Другое"])
        self.brand_combo.setCurrentText(self.brand_filter); self.brand_combo.currentTextChanged.connect(self.filter_brand); filter_row.addWidget(self.brand_combo)
        filter_row.addSpacing(12); filter_row.addWidget(QLabel("Сортировка"))
        self.sort_combo = QComboBox(); self.sort_combo.addItem("Популярные", "popular"); self.sort_combo.addItem("Сначала дешевле", "price_asc"); self.sort_combo.addItem("Сначала дороже", "price_desc")
        self.sort_combo.currentIndexChanged.connect(self.filter_sort); filter_row.addWidget(self.sort_combo); filter_row.addStretch(1)
        outer.addLayout(filter_row)
        self.catalog_content, self.catalog_layout = self.scroll_widget(outer)
        self.populate_catalog()
        return page

    def populate_catalog(self):
        while self.catalog_layout.count():
            item = self.catalog_layout.takeAt(0); w = item.widget()
            if w: w.deleteLater()
        params = urlencode({"q": self.search_text, "brand": self.brand_filter, "sort": self.sort_order})
        try: products = self.api("GET", "/api/products?" + params)
        except Exception as exc:
            self.catalog_layout.addWidget(QLabel(f"Не удалось загрузить каталог: {exc}")); return
        self.products_cache = products
        if not products:
            empty = QLabel("Ничего не найдено. Попробуй изменить запрос или фильтр."); empty.setObjectName("Muted"); self.catalog_layout.addWidget(empty); return
        grid_wrap = QWidget(); grid = QGridLayout(grid_wrap); grid.setSpacing(14)
        for index, product in enumerate(products):
            grid.addWidget(ProductCard(product, self), index // 4, index % 4)
        self.catalog_layout.addWidget(grid_wrap, 0, Qt.AlignmentFlag.AlignTop); self.catalog_layout.addStretch(1)

    def search_products(self):
        self.search_text = self.search.text().strip()
        if self.page_name != "catalog": self.show_page("catalog")
        else: self.populate_catalog()

    def filter_brand(self, value):
        self.brand_filter = value
        self.populate_catalog()

    def filter_sort(self):
        if hasattr(self, "sort_combo"):
            self.sort_order = self.sort_combo.currentData() or "popular"
            self.populate_catalog()

    def add_to_cart(self, product_id):
        try:
            self.api("POST", "/api/cart/add", {"product_id": product_id, "quantity": 1})
            QMessageBox.information(self, "Корзина", "Товар добавлен в корзину.")
            self.update_cart_badge()
        except Exception as exc: QMessageBox.warning(self, "Не удалось добавить товар", str(exc))

    def toggle_favorite(self, product_id):
        if not self.user:
            QMessageBox.information(self, "Избранное", "Войди в аккаунт, чтобы сохранять избранное.")
            self.account_action(); return
        try:
            result = self.api("POST", "/api/favorites/toggle", {"product_id": product_id})
            QMessageBox.information(self, "Избранное", "Добавлено в избранное." if result["added"] else "Удалено из избранного.")
        except Exception as exc: QMessageBox.warning(self, "Избранное", str(exc))

    def update_cart_badge(self):
        try: self.nav_buttons["cart"].setText(f"🛒  Корзина  ({self.api('GET', '/api/cart')['count']})")
        except Exception: pass

    def build_cart(self):
        page, outer = self.page_shell("Корзина", "Проверь товары перед оформлением заказа")
        try: data = self.api("GET", "/api/cart")
        except Exception as exc:
            outer.addWidget(QLabel(str(exc))); return page
        if not data["items"]:
            empty = QFrame(); empty.setObjectName("Panel"); el = QVBoxLayout(empty)
            label = QLabel("🛍\n\nВаша корзина пока пуста"); label.setAlignment(Qt.AlignmentFlag.AlignCenter); label.setStyleSheet("font-size:18pt;padding:36px")
            go = styled_button("Перейти в каталог", True); go.clicked.connect(lambda: self.show_page("catalog")); el.addWidget(label); el.addWidget(go, 0, Qt.AlignmentFlag.AlignCenter); outer.addWidget(empty); return page
        for item in data["items"]:
            product = item["product"]; row = QFrame(); row.setObjectName("Panel"); rl = QHBoxLayout(row)
            photo = QLabel(); photo.setFixedSize(100, 84); pix = QPixmap(str(product_image_path(product["photo"])))
            if not pix.isNull(): photo.setPixmap(pix.scaled(photo.size(), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
            rl.addWidget(photo)
            info = QVBoxLayout(); name = QLabel(product["name"]); name.setStyleSheet("font-size:12pt;font-weight:700")
            info.addWidget(name); info.addWidget(QLabel(money(product["price"]) + f"  ·  {item['quantity']} шт.")); rl.addLayout(info, 1)
            total = QLabel(money(item["line_total"])); total.setStyleSheet("font-size:13pt;font-weight:800"); rl.addWidget(total)
            remove = styled_button("Убрать"); remove.clicked.connect(lambda _, pid=product["id"]: self.remove_cart_item(pid)); rl.addWidget(remove)
            outer.addWidget(row)
        total_label = QLabel("Итого: " + money(data["total"])); total_label.setStyleSheet("font-size:18pt;font-weight:800")
        outer.addWidget(total_label)
        checkout = styled_button("Оформить заказ", True); checkout.clicked.connect(self.checkout); outer.addWidget(checkout, 0, Qt.AlignmentFlag.AlignRight); outer.addStretch(1)
        return page

    def remove_cart_item(self, product_id):
        try: self.api("POST", "/api/cart/remove", {"product_id": product_id}); self.update_cart_badge(); self.show_page("cart")
        except Exception as exc: QMessageBox.warning(self, "Корзина", str(exc))

    def checkout(self):
        if not self.user:
            QMessageBox.information(self, "Вход", "Для оформления заказа войди или зарегистрируйся.")
            self.account_action(); return
        dialog = CheckoutDialog(self)
        if dialog.exec() != QDialog.DialogCode.Accepted: return
        try:
            result = self.api("POST", "/api/checkout", dialog.values())
            QMessageBox.information(self, "Заказ оформлен", f"Заказ №{result['order_id']} создан.\nСумма: {money(result['total'])}\nОплата: при получении.")
            self.update_cart_badge(); self.show_page("orders")
        except Exception as exc: QMessageBox.warning(self, "Не удалось оформить заказ", str(exc))

    def build_favorites(self):
        page, outer = self.page_shell("Избранное", "Сохранённые пары")
        if not self.user:
            label = QLabel("Войди в аккаунт, чтобы смотреть избранное."); label.setObjectName("Muted"); outer.addWidget(label); button = styled_button("Войти", True); button.clicked.connect(self.account_action); outer.addWidget(button, 0, Qt.AlignmentFlag.AlignLeft); return page
        try: products = self.api("GET", "/api/favorites")
        except Exception as exc: outer.addWidget(QLabel(str(exc))); return page
        self.add_product_grid(outer, products)
        return page

    def add_product_grid(self, outer, products):
        content = QWidget(); grid = QGridLayout(content); grid.setSpacing(14)
        for index, product in enumerate(products): grid.addWidget(ProductCard(product, self), index // 4, index % 4)
        if not products: grid.addWidget(QLabel("Здесь пока пусто."), 0, 0)
        outer.addWidget(content); outer.addStretch(1)

    def build_orders(self):
        page, outer = self.page_shell("Мои заказы", "История покупок VALERIA SHOES")
        if not self.user:
            outer.addWidget(QLabel("Войди в аккаунт, чтобы просматривать заказы.")); btn = styled_button("Войти", True); btn.clicked.connect(self.account_action); outer.addWidget(btn, 0, Qt.AlignmentFlag.AlignLeft); return page
        try: orders = self.api("GET", "/api/orders")
        except Exception as exc: outer.addWidget(QLabel(str(exc))); return page
        table = QTableWidget(len(orders), 5); table.setHorizontalHeaderLabels(["Заказ", "Дата", "Состав", "Сумма", "Статус"]); table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch); table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        for r, order in enumerate(orders):
            table.setItem(r, 0, QTableWidgetItem(f"№{order['id']}")); table.setItem(r, 1, QTableWidgetItem(order["created_at"]))
            table.setItem(r, 2, QTableWidgetItem(", ".join(x["name"] for x in order["items"]))); table.setItem(r, 3, QTableWidgetItem(money(order["total"]))); table.setItem(r, 4, QTableWidgetItem(order["status"]))
        outer.addWidget(table); outer.addStretch(1)
        return page

    def build_admin(self):
        page, outer = self.page_shell("Админ-панель", "Управление ассортиментом и остатками")
        toolbar = QHBoxLayout(); add = styled_button("＋ Добавить товар", True); refresh = styled_button("Обновить")
        floor_button = styled_button("Минимальная цена")
        add.clicked.connect(self.add_product); refresh.clicked.connect(lambda: self.show_page("admin"))
        floor_button.clicked.connect(self.apply_price_floor)
        toolbar.addWidget(add); toolbar.addWidget(refresh); toolbar.addWidget(floor_button); toolbar.addStretch(1); outer.addLayout(toolbar)
        try: products = self.api("GET", "/api/admin/products")
        except Exception as exc: outer.addWidget(QLabel(str(exc))); return page
        table = QTableWidget(len(products), 7); table.setHorizontalHeaderLabels(["Фото", "Товар", "Бренд", "Цена", "Остаток", "Изменить", "Удалить"])
        table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        for c in (0,2,3,4,5,6): table.horizontalHeader().setSectionResizeMode(c, QHeaderView.ResizeMode.ResizeToContents)
        table.verticalHeader().setDefaultSectionSize(68); table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        for r, p in enumerate(products):
            img = QLabel(); img.setAlignment(Qt.AlignmentFlag.AlignCenter); pix = QPixmap(str(product_image_path(p["photo"])))
            if not pix.isNull(): img.setPixmap(pix.scaled(70, 56, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
            table.setCellWidget(r, 0, img); table.setItem(r, 1, QTableWidgetItem(p["name"])); table.setItem(r, 2, QTableWidgetItem(p["brand"]))
            table.setItem(r, 3, QTableWidgetItem(money(p["price"]))); table.setItem(r, 4, QTableWidgetItem(str(p["stock"])))
            edit = styled_button("Изменить"); edit.clicked.connect(lambda _, item=p: self.edit_product(item)); table.setCellWidget(r, 5, edit)
            delete = styled_button("Удалить"); delete.setStyleSheet("background:#67263c;border-color:#9d3d5b")
            delete.clicked.connect(lambda _, pid=p["id"]: self.delete_product(pid)); table.setCellWidget(r, 6, delete)
        outer.addWidget(table, 1)
        users_btn = styled_button("Пользователи")
        users_btn.clicked.connect(self.show_admin_users); outer.addWidget(users_btn, 0, Qt.AlignmentFlag.AlignLeft)
        return page

    def apply_price_floor(self):
        floor, accepted = QInputDialog.getInt(
            self, "Массовое изменение цен", "Установить такую цену всем товарам дешевле, ₽:",
            500, 1, 2_000_000_000, 1
        )
        if not accepted:
            return
        try:
            preview = self.api("POST", "/api/admin/products/price-floor-preview", {"minimum_price": floor})
            if preview["count"] == 0:
                QMessageBox.information(self, "Минимальная цена", f"Нет товаров дешевле {money(floor)}.")
                return
            examples = "\n".join(f"• {item['name']}: {money(item['price'])} → {money(floor)}" for item in preview["examples"])
            if preview["count"] > len(preview["examples"]):
                examples += "\n…"
            answer = QMessageBox.question(
                self, "Подтвердить изменение",
                f"Будет изменено товаров: {preview['count']}.\n\n{examples}\n\nПродолжить?"
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
            result = self.api("POST", "/api/admin/products/prices-floor", {"minimum_price": floor})
            QMessageBox.information(self, "Цены обновлены", result["message"])
            self.show_page("admin")
        except Exception as exc:
            QMessageBox.warning(self, "Не удалось изменить цены", str(exc))

    @staticmethod
    def configured_site_url() -> str:
        """Read the current public URL every time the website button is pressed.

        The first path is beside the running app/EXE. The parent fallback lets
        a desktop EXE in dist/ use the project-root x.txt as well.
        """
        from urllib.parse import urlparse

        config_files = [ROOT / "x.txt", ROOT.parent / "x.txt"]
        checked = set()
        for config_file in config_files:
            if config_file in checked or not config_file.exists():
                continue
            checked.add(config_file)
            try:
                lines = config_file.read_text(encoding="utf-8").splitlines()
            except OSError:
                continue
            for raw in lines:
                line = raw.strip()
                if not line or line.startswith("#"):
                    continue
                if line.upper().startswith("SITE_URL="):
                    line = line.split("=", 1)[1].strip()
                if not line:
                    continue
                parsed = urlparse(line)
                if parsed.scheme in {"https", "http"} and parsed.netloc:
                    return line.rstrip("/")
        return ""

    def open_website(self):
        url = self.configured_site_url() or "http://127.0.0.1:5000"
        if not QDesktopServices.openUrl(QUrl(url)):
            QMessageBox.warning(self, "Веб-сайт", "Не удалось открыть сайт. Проверь x.txt и запущен ли start.bat.")

    def show_admin_users(self):
        try: users = self.api("GET", "/api/admin/users")
        except Exception as exc: QMessageBox.warning(self, "Пользователи", str(exc)); return
        dialog = QDialog(self); dialog.setWindowTitle("Пользователи"); dialog.resize(650, 420); layout = QVBoxLayout(dialog)
        table = QTableWidget(len(users), 3); table.setHorizontalHeaderLabels(["Имя", "Email", "Роль"]); table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        for r, u in enumerate(users):
            for c, value in enumerate((u["name"], u["email"], u["role"])): table.setItem(r, c, QTableWidgetItem(value))
        layout.addWidget(table); close = styled_button("Закрыть"); close.clicked.connect(dialog.accept); layout.addWidget(close); dialog.exec()

    def add_product(self):
        dialog = ProductDialog(self)
        if dialog.exec() != QDialog.DialogCode.Accepted: return
        try:
            values = dialog.values(); self.api("POST", "/api/admin/products", values); self.show_page("admin")
        except Exception as exc: QMessageBox.warning(self, "Товар", str(exc))

    def edit_product(self, product):
        dialog = ProductDialog(self, product)
        if dialog.exec() != QDialog.DialogCode.Accepted: return
        try:
            self.api("PATCH", f"/api/admin/products/{product['id']}", dialog.values()); self.show_page("admin")
        except Exception as exc: QMessageBox.warning(self, "Товар", str(exc))

    def delete_product(self, product_id):
        answer = QMessageBox.question(self, "Удаление", "Скрыть этот товар из каталога?")
        if answer != QMessageBox.StandardButton.Yes: return
        try: self.api("DELETE", f"/api/admin/products/{product_id}"); self.show_page("admin")
        except Exception as exc: QMessageBox.warning(self, "Удаление", str(exc))

    def account_action(self):
        if self.user:
            menu = QDialog(self); menu.setWindowTitle("Аккаунт"); menu.setFixedWidth(360); layout = QVBoxLayout(menu)
            label = QLabel(f"{self.user['name']}\n{self.user['email']}\nРоль: {self.user['role']}"); layout.addWidget(label)
            logout = styled_button("Выйти", True); close = styled_button("Закрыть"); layout.addWidget(logout); layout.addWidget(close)
            logout.clicked.connect(lambda: (self.api("POST", "/api/logout"), menu.accept(), self.refresh_session(), self.show_page(self.page_name)))
            close.clicked.connect(menu.accept); menu.exec(); return
        choice = QMessageBox(self); choice.setWindowTitle("Аккаунт"); choice.setText("Войди или создай аккаунт покупателя.")
        login_btn = choice.addButton("Войти", QMessageBox.ButtonRole.AcceptRole); register_btn = choice.addButton("Регистрация", QMessageBox.ButtonRole.ActionRole); choice.addButton("Отмена", QMessageBox.ButtonRole.RejectRole); choice.exec()
        clicked = choice.clickedButton()
        if clicked == login_btn: self.open_account_dialog("login")
        elif clicked == register_btn: self.open_account_dialog("register")

    def open_account_dialog(self, mode):
        dialog = AccountDialog(self, mode)
        if dialog.exec() != QDialog.DialogCode.Accepted: return
        try:
            self.api("POST", f"/api/{'login' if mode == 'login' else 'register'}", dialog.result_data)
            self.refresh_session(); QMessageBox.information(self, "Аккаунт", "Вы вошли в VALERIA SHOES.")
            self.show_page(self.page_name)
        except Exception as exc: QMessageBox.warning(self, "Аккаунт", str(exc))


class CheckoutDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent); self.setWindowTitle("Оформление заказа"); self.setMinimumWidth(440)
        layout = QVBoxLayout(self); title = QLabel("Доставка и оплата"); title.setObjectName("PageTitle"); layout.addWidget(title)
        form = QFormLayout(); self.address = QLineEdit(); self.address.setPlaceholderText("Город, улица, дом, квартира")
        self.payment = QComboBox(); self.payment.addItems(["Оплата при получении", "Наличные курьеру"])
        form.addRow("Адрес доставки", self.address); form.addRow("Способ оплаты", self.payment); layout.addLayout(form)
        note = QLabel("Онлайн-списание с карты не подключено. Оплата производится при получении заказа."); note.setWordWrap(True); note.setObjectName("Muted"); layout.addWidget(note)
        row = QHBoxLayout(); ok = styled_button("Подтвердить заказ", True); cancel = styled_button("Отмена"); row.addWidget(ok); row.addWidget(cancel); layout.addLayout(row)
        ok.clicked.connect(self.accept); cancel.clicked.connect(self.reject)

    def values(self): return {"address": self.address.text(), "payment_method": self.payment.currentText()}


def main():
    bootstrap_password = initialize_backend()
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME); app.setStyle("Fusion"); app.setStyleSheet(APP_QSS)
    window = MainWindow(bootstrap_password)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
