# -*- coding: utf-8 -*-
"""VALERIA SHOES public web application (separate from the PySide6 desktop app)."""
from __future__ import annotations

import hmac
import os
import secrets
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlparse

import click
from authlib.integrations.flask_client import OAuth
from flask import (
    Flask, abort, current_app, flash, g, jsonify, redirect, render_template,
    request, session, url_for,
)
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import or_, select
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.security import check_password_hash, generate_password_hash

ROOT = Path(__file__).resolve().parent
X_FILE = ROOT / "x.txt"
PRODUCT_PHOTOS = {"classic-black.jpg", "court-white.jpg", "street-black.jpg", "velocity-grey.jpg"}


db = SQLAlchemy()
oauth = OAuth()


class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(180), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False, default="")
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
    user_id = db.Column(db.Integer, db.ForeignKey("user.id", ondelete="CASCADE"), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey("product.id", ondelete="CASCADE"), nullable=False)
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
    order_id = db.Column(db.Integer, db.ForeignKey("order.id", ondelete="CASCADE"), nullable=False)
    product_id = db.Column(db.Integer, nullable=True)
    product_name = db.Column(db.String(180), nullable=False)
    price = db.Column(db.Integer, nullable=False)
    quantity = db.Column(db.Integer, nullable=False)
    photo = db.Column(db.String(180), nullable=False, default="court-white.jpg")


def json_product(product: Product) -> dict:
    return {
        "id": product.id, "name": product.name, "brand": product.brand,
        "category": product.category, "price": product.price,
        "old_price": product.old_price, "stock": product.stock,
        "sizes": product.sizes, "color": product.color,
        "season": product.season, "description": product.description,
        "photo": product.photo, "rating": product.rating,
        "reviews": product.reviews, "active": product.active,
    }


def import_legacy_users_file() -> int:
    """Import accounts from the old VALERIA SHOES users.txt without losing roles."""
    users_file = ROOT / "users.txt"
    if not users_file.is_file():
        return 0
    records: dict[str, dict[str, str]] = {}
    try:
        lines = users_file.read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        return 0
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split("|")
        if len(parts) < 3:
            continue
        if len(parts) >= 4:
            name, email, stored_password, role = parts[0], parts[1], parts[2], parts[3]
        else:
            first, second, third = parts[0], parts[1], parts[2]
            if first.strip().lower() == "admin":
                if "@" in second:
                    name, email, stored_password, role = "Администратор", second, third, "admin"
                else:
                    name, email, stored_password, role = "Администратор", third, second, "admin"
            else:
                name, email, stored_password, role = first, second, third, "buyer"
        email = email.strip().lower()
        if "@" not in email:
            continue
        stored_password = stored_password.strip()
        if stored_password and not stored_password.startswith(("scrypt:", "pbkdf2:")):
            stored_password = generate_password_hash(stored_password)
        records[email] = {
            "name": name.strip()[:100] or email.split("@", 1)[0],
            "password_hash": stored_password,
            "role": "admin" if role.strip().lower() == "admin" else "buyer",
        }

    imported = 0
    normalized_lines = [
        "# VALERIA SHOES accounts (passwords are stored as hashes)",
        "# Format: name|email|password_hash|role",
    ]
    for email, record in records.items():
        account = User.query.filter_by(email=email).first()
        if not account:
            account = User(name=record["name"], email=email,
                           password_hash=record["password_hash"], role=record["role"])
            db.session.add(account)
            imported += 1
        else:
            # users.txt is the legacy desktop app's account source of truth.
            # Sync the same password and role so existing logins keep working.
            account.name = record["name"] or account.name
            if record["password_hash"]:
                account.password_hash = record["password_hash"]
            account.role = record["role"]
        normalized_lines.append("|".join((record["name"], email, record["password_hash"], record["role"])))
    db.session.commit()
    # Replace any legacy plaintext credentials with hashes after successful import.
    if records:
        try:
            users_file.write_text("\n".join(normalized_lines) + "\n", encoding="utf-8")
        except OSError:
            pass
    return imported


def read_site_url() -> str:
    """Read x.txt first so the public URL can be changed without editing code."""
    value = ""
    if X_FILE.exists():
        for raw in X_FILE.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            if line.upper().startswith("SITE_URL="):
                value = line.split("=", 1)[1].strip()
            elif line.startswith(("https://", "http://")):
                value = line
            if value:
                break
    if not value:
        value = (os.getenv("SITE_URL") or "").strip()
    if value:
        parsed = urlparse(value)
        if parsed.scheme in {"https", "http"} and parsed.netloc:
            return value.rstrip("/")
    return ""


def current_user() -> User | None:
    user_id = session.get("user_id")
    return db.session.get(User, int(user_id)) if user_id else None


def require_login() -> User:
    user = current_user()
    if not user:
        abort(401, description="Войдите в аккаунт для этого действия.")
    return user


def admin_user() -> User | None:
    """Return an administrator authenticated through the separate /admin form."""
    raw_id = session.get("admin_user_id")
    if not raw_id:
        return None
    try:
        user = db.session.get(User, int(raw_id))
    except (TypeError, ValueError):
        user = None
    if not user or user.role != "admin":
        session.pop("admin_user_id", None)
        return None
    return user


def require_admin() -> User:
    user = admin_user()
    if not user:
        abort(401, description="Сначала войди через /admin.")
    return user


def parse_positive_int(value, label: str, maximum: int = 2_000_000_000) -> int:
    # bool is an int subclass in Python, and int(500.9) silently truncates.
    # Neither should be accepted as a user-supplied whole-number price.
    if isinstance(value, bool) or (isinstance(value, float) and not value.is_integer()):
        raise ValueError(f"Поле «{label}» должно быть целым числом.")
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        raise ValueError(f"Поле «{label}» должно быть целым числом.")
    if parsed < 1 or parsed > maximum:
        raise ValueError(f"Поле «{label}» должно быть от 1 до {maximum}.")
    return parsed


def products_below_minimum_price(minimum_price: int):
    """Return all products whose current price must be raised to the price floor."""
    return Product.query.filter(Product.price < minimum_price)


def cart_dict() -> dict[str, int]:
    raw = session.get("cart", {})
    result = {}
    if isinstance(raw, dict):
        for key, value in raw.items():
            try:
                pid, qty = int(key), int(value)
                if pid > 0 and qty > 0:
                    result[str(pid)] = min(qty, 20)
            except (TypeError, ValueError):
                continue
    return result


def create_app(test_config: dict | None = None) -> Flask:
    app = Flask(__name__, template_folder="web/templates", static_folder="web/static", static_url_path="/static")
    testing = bool((test_config or {}).get("TESTING"))
    debug_mode = os.getenv("FLASK_DEBUG", "").lower() in {"1", "true", "yes"}
    secret_key = os.getenv("SECRET_KEY") or os.getenv("VALERIA_SECRET_KEY")
    if not secret_key and not (testing or debug_mode):
        raise RuntimeError("Задай SECRET_KEY в настройках хостинга. Не публикуй его в GitHub.")

    database_url = os.getenv("DATABASE_URL", "")
    if database_url.startswith("postgres://"):
        database_url = "postgresql+psycopg://" + database_url[len("postgres://"):]
    elif database_url.startswith("postgresql://"):
        database_url = "postgresql+psycopg://" + database_url[len("postgresql://"):]
    if not database_url:
        if not (testing or debug_mode):
            raise RuntimeError("Задай DATABASE_URL с PostgreSQL в настройках хостинга.")
        database_url = "sqlite:///valeria_shoes_dev.db"

    app.config.update(
        SECRET_KEY=secret_key or "test-only-secret-key",
        SQLALCHEMY_DATABASE_URI=database_url,
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SECURE=(os.getenv("COOKIE_SECURE", "true").lower() != "false" and not debug_mode),
        SESSION_COOKIE_SAMESITE="Lax",
        PERMANENT_SESSION_LIFETIME=timedelta(days=14),
        MAX_CONTENT_LENGTH=2 * 1024 * 1024,
    )
    if test_config:
        app.config.update(test_config)
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
    db.init_app(app)
    oauth.init_app(app)

    google_id = os.getenv("GOOGLE_CLIENT_ID", "").strip()
    google_secret = os.getenv("GOOGLE_CLIENT_SECRET", "").strip()
    app.config["GOOGLE_LOGIN_ENABLED"] = bool(google_id and google_secret)
    if app.config["GOOGLE_LOGIN_ENABLED"]:
        oauth.register(
            name="google",
            client_id=google_id,
            client_secret=google_secret,
            server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
            client_kwargs={"scope": "openid email profile"},
        )

    @app.before_request
    def security_and_csrf():
        if "_csrf_token" not in session:
            session["_csrf_token"] = secrets.token_urlsafe(32)
        g.user = current_user()
        if request.method in {"POST", "PATCH", "PUT", "DELETE"} and not request.path.startswith("/auth/google"):
            supplied = request.headers.get("X-CSRF-Token", "") or request.form.get("csrf_token", "")
            expected = session.get("_csrf_token", "")
            if not supplied or not expected or not hmac.compare_digest(supplied, expected):
                if request.path.startswith("/api/"):
                    return jsonify(ok=False, error="Защита запроса не пройдена. Обнови страницу."), 400
                abort(400)

    @app.context_processor
    def inject_template_values():
        return {
            "csrf_token": session.get("_csrf_token", ""),
            "google_login_enabled": app.config["GOOGLE_LOGIN_ENABLED"],
            "site_url": read_site_url(),
            "viewer": g.get("user"),
            "admin_viewer": admin_user(),
        }

    @app.after_request
    def add_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        return response

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.route("/admin/", methods=["GET", "POST"])
    @app.route("/admin", methods=["GET", "POST"])
    def admin_entry():
        """Separate administrator sign-in and editor; storefront remains at /."""
        signed_admin = admin_user()
        if request.method == "POST":
            email = str(request.form.get("email", "")).strip().lower()
            password = str(request.form.get("password", ""))
            candidate = User.query.filter_by(email=email).first()
            if not candidate or candidate.role != "admin" or not candidate.password_hash or not check_password_hash(candidate.password_hash, password):
                flash("Неверный логин или пароль администратора.", "error")
                return render_template("admin_login.html"), 401
            # Keep a buyer's storefront session separate. Admin authentication has
            # its own session key and is required by every /api/admin endpoint.
            session.pop("admin_user_id", None)
            session["admin_user_id"] = candidate.id
            session.permanent = True
            session["_csrf_token"] = secrets.token_urlsafe(32)
            return redirect(url_for("admin_entry"))

        if signed_admin:
            products = Product.query.order_by(Product.id.desc()).all()
            return render_template("admin_dashboard.html", products=products, admin=signed_admin)
        return render_template("admin_login.html")

    @app.post("/admin/logout")
    def admin_logout():
        if not admin_user():
            return redirect(url_for("admin_entry"))
        session.pop("admin_user_id", None)
        session["_csrf_token"] = secrets.token_urlsafe(32)
        flash("Вы вышли из панели администратора.", "success")
        return redirect(url_for("admin_entry"))

    @app.get("/health")
    def health():
        return jsonify(status="ok", app="VALERIA SHOES WEB")

    @app.get("/api/products")
    def api_products():
        query = Product.query.filter_by(active=True)
        search = request.args.get("q", "").strip()
        brand = request.args.get("brand", "Все бренды")
        category = request.args.get("category", "Все категории")
        sort = request.args.get("sort", "popular")
        if search:
            like = f"%{search}%"
            query = query.filter(or_(Product.name.ilike(like), Product.brand.ilike(like), Product.description.ilike(like)))
        if brand != "Все бренды":
            query = query.filter_by(brand=brand)
        if category != "Все категории":
            query = query.filter_by(category=category)
        if sort == "price_asc":
            query = query.order_by(Product.price.asc())
        elif sort == "price_desc":
            query = query.order_by(Product.price.desc())
        else:
            query = query.order_by(Product.rating.desc(), Product.created_at.desc())
        return jsonify([json_product(p) for p in query.all()])

    @app.get("/api/session")
    def api_session():
        user = current_user()
        if not user:
            return jsonify(user=None)
        return jsonify(user={"id": user.id, "name": user.name, "email": user.email, "role": user.role})

    @app.post("/api/register")
    def api_register():
        data = request.get_json(silent=True) or {}
        name = str(data.get("name", "")).strip()
        email = str(data.get("email", "")).strip().lower()
        password = str(data.get("password", ""))
        if len(name) < 2 or "@" not in email or len(password) < 8:
            return jsonify(ok=False, error="Укажи имя, корректный email и пароль минимум из 8 символов."), 400
        if User.query.filter_by(email=email).first():
            return jsonify(ok=False, error="Аккаунт с таким email уже существует."), 409
        user = User(name=name[:100], email=email[:180], password_hash=generate_password_hash(password), role="buyer")
        db.session.add(user)
        db.session.commit()
        session["user_id"] = user.id
        session.permanent = True
        return jsonify(ok=True, user={"name": user.name, "email": user.email, "role": user.role})

    @app.post("/api/login")
    def api_login():
        data = request.get_json(silent=True) or {}
        email = str(data.get("email", "")).strip().lower()
        password = str(data.get("password", ""))
        user = User.query.filter_by(email=email).first()
        if not user or user.role != "buyer" or not user.password_hash or not check_password_hash(user.password_hash, password):
            return jsonify(ok=False, error="Неверный email или пароль. Для входа администратора открой /admin."), 401
        session["user_id"] = user.id
        session.permanent = True
        return jsonify(ok=True, user={"name": user.name, "email": user.email, "role": user.role})

    @app.post("/api/logout")
    def api_logout():
        # Customer logout must not end an independently authenticated /admin session.
        session.pop("user_id", None)
        return jsonify(ok=True)

    @app.get("/auth/google")
    def google_login():
        if not app.config["GOOGLE_LOGIN_ENABLED"]:
            flash("Google-вход пока не настроен. Добавь GOOGLE_CLIENT_ID и GOOGLE_CLIENT_SECRET в переменные хостинга.", "error")
            return redirect(url_for("index"))
        base = read_site_url().rstrip("/")
        redirect_uri = f"{base}/auth/google/callback" if base else url_for("google_callback", _external=True)
        return oauth.google.authorize_redirect(redirect_uri)

    @app.get("/auth/google/callback")
    def google_callback():
        if not app.config["GOOGLE_LOGIN_ENABLED"]:
            abort(503)
        try:
            token = oauth.google.authorize_access_token()
            info = token.get("userinfo") or oauth.google.userinfo()
        except Exception:
            current_app.logger.exception("Google OAuth callback failed")
            flash("Не удалось выполнить вход через Google. Проверь OAuth-настройки.", "error")
            return redirect(url_for("index"))
        email = str(info.get("email", "")).strip().lower()
        if not email or info.get("email_verified") is not True:
            flash("Google не подтвердил адрес электронной почты.", "error")
            return redirect(url_for("index"))
        user = User.query.filter_by(email=email).first()
        if not user:
            display_name = str(info.get("name") or email.split("@", 1)[0])[:100]
            user = User(name=display_name, email=email, password_hash="", role="buyer")
            db.session.add(user)
            db.session.commit()
        session["user_id"] = user.id
        session.permanent = True
        return redirect(url_for("index"))

    @app.get("/api/cart")
    def api_cart():
        items, total = [], 0
        for pid, quantity in cart_dict().items():
            product = db.session.get(Product, int(pid))
            if not product or not product.active:
                continue
            line_total = product.price * quantity
            total += line_total
            items.append({"product": json_product(product), "quantity": quantity, "line_total": line_total})
        return jsonify(items=items, total=total, count=sum(row["quantity"] for row in items))

    @app.post("/api/cart/add")
    def api_cart_add():
        data = request.get_json(silent=True) or {}
        try:
            pid = parse_positive_int(data.get("product_id"), "ID товара")
            quantity = parse_positive_int(data.get("quantity", 1), "Количество", 20)
        except ValueError as exc:
            return jsonify(ok=False, error=str(exc)), 400
        product = db.session.get(Product, pid)
        if not product or not product.active:
            return jsonify(ok=False, error="Товар не найден."), 404
        cart = cart_dict()
        new_quantity = cart.get(str(pid), 0) + quantity
        if new_quantity > product.stock or new_quantity > 20:
            return jsonify(ok=False, error="Недостаточно товара на складе или превышен лимит корзины."), 409
        cart[str(pid)] = new_quantity
        session["cart"] = cart
        return jsonify(ok=True)

    @app.post("/api/cart/remove")
    def api_cart_remove():
        data = request.get_json(silent=True) or {}
        cart = cart_dict()
        cart.pop(str(data.get("product_id", "")), None)
        session["cart"] = cart
        return jsonify(ok=True)

    @app.get("/api/favorites")
    def api_favorites():
        user = require_login()
        ids = [row.product_id for row in Favorite.query.filter_by(user_id=user.id).all()]
        products = Product.query.filter(Product.id.in_(ids), Product.active.is_(True)).all() if ids else []
        return jsonify([json_product(p) for p in products])

    @app.post("/api/favorites/toggle")
    def api_favorite_toggle():
        user = require_login()
        data = request.get_json(silent=True) or {}
        try:
            pid = parse_positive_int(data.get("product_id"), "ID товара")
        except ValueError as exc:
            return jsonify(ok=False, error=str(exc)), 400
        product = db.session.get(Product, pid)
        if not product or not product.active:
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

    @app.get("/api/orders")
    def api_orders():
        user = require_login()
        orders = Order.query.filter_by(user_id=user.id).order_by(Order.created_at.desc()).all()
        result = []
        for order in orders:
            rows = OrderItem.query.filter_by(order_id=order.id).all()
            result.append({"id": order.id, "total": order.total, "address": order.address,
                "payment_method": order.payment_method, "status": order.status,
                "created_at": order.created_at.strftime("%d.%m.%Y %H:%M"),
                "items": [{"name": row.product_name, "price": row.price, "quantity": row.quantity} for row in rows]})
        return jsonify(result)

    @app.post("/api/checkout")
    def api_checkout():
        user = require_login()
        data = request.get_json(silent=True) or {}
        address = str(data.get("address", "")).strip()
        payment_method = str(data.get("payment_method", "Оплата при получении"))
        if len(address) < 8 or len(address) > 300:
            return jsonify(ok=False, error="Укажи полный адрес доставки (не менее 8 символов)."), 400
        if payment_method not in {"Оплата при получении", "Наличные курьеру"}:
            payment_method = "Оплата при получении"
        cart = cart_dict()
        if not cart:
            return jsonify(ok=False, error="Корзина пуста."), 400
        products, total = [], 0
        for pid, quantity in cart.items():
            product = db.session.execute(select(Product).where(Product.id == int(pid)).with_for_update()).scalar_one_or_none()
            if not product or not product.active or product.stock < quantity:
                return jsonify(ok=False, error="Один из товаров закончился. Обнови корзину."), 409
            total += product.price * quantity
            products.append((product, quantity))
        order = Order(user_id=user.id, total=total, address=address,
                      payment_method=payment_method, status="Новый")
        db.session.add(order)
        db.session.flush()
        for product, quantity in products:
            db.session.add(OrderItem(order_id=order.id, product_id=product.id,
                product_name=product.name, price=product.price, quantity=quantity, photo=product.photo))
            product.stock -= quantity
        db.session.commit()
        session["cart"] = {}
        return jsonify(ok=True, order_id=order.id, total=total)

    @app.get("/api/admin/products")
    def api_admin_products():
        require_admin()
        return jsonify([json_product(p) for p in Product.query.order_by(Product.id.desc()).all()])

    @app.post("/api/admin/products")
    def api_admin_product_create():
        require_admin()
        data = request.get_json(silent=True) or {}
        try:
            name = str(data.get("name", "")).strip()
            price = parse_positive_int(data.get("price"), "Цена")
            stock = int(data.get("stock", 0))
            old_price = int(data.get("old_price", 0))
            if len(name) < 2 or len(name) > 180 or stock < 0 or old_price < 0:
                raise ValueError("Проверь название, цену и остаток.")
            photo = Path(str(data.get("photo", "court-white.jpg"))).name
            if photo not in PRODUCT_PHOTOS:
                photo = "court-white.jpg"
            product = Product(
                name=name, brand=str(data.get("brand", "Другое")).strip()[:80] or "Другое",
                category=str(data.get("category", "Кроссовки")).strip()[:80] or "Кроссовки",
                price=price, old_price=old_price, stock=stock,
                sizes=str(data.get("sizes", "36,37,38,39,40,41,42"))[:160],
                color=str(data.get("color", "Белый"))[:60], season=str(data.get("season", "Демисезон"))[:60],
                description=str(data.get("description", ""))[:3000], photo=photo, rating=5.0, reviews=0,
            )
            db.session.add(product)
            db.session.commit()
            return jsonify(ok=True, product=json_product(product))
        except (TypeError, ValueError) as exc:
            return jsonify(ok=False, error=str(exc) or "Проверь цену и количество."), 400

    @app.patch("/api/admin/products/<int:product_id>")
    def api_admin_product_update(product_id: int):
        require_admin()
        product = db.session.get(Product, product_id)
        if not product:
            return jsonify(ok=False, error="Товар не найден."), 404
        data = request.get_json(silent=True) or {}
        for field, limit in (("name", 180), ("brand", 80), ("category", 80), ("sizes", 160),
                             ("color", 60), ("season", 60), ("description", 3000)):
            if field in data:
                setattr(product, field, str(data[field])[:limit])
        if "photo" in data:
            candidate = Path(str(data["photo"])).name
            product.photo = candidate if candidate in PRODUCT_PHOTOS else "court-white.jpg"
        for field in ("price", "old_price", "stock"):
            if field in data:
                try:
                    parsed = int(data[field])
                    if parsed < (1 if field == "price" else 0):
                        raise ValueError
                    setattr(product, field, parsed)
                except (TypeError, ValueError):
                    return jsonify(ok=False, error="Проверь числовые поля."), 400
        db.session.commit()
        return jsonify(ok=True, product=json_product(product))

    @app.delete("/api/admin/products/<int:product_id>")
    def api_admin_product_delete(product_id: int):
        require_admin()
        product = db.session.get(Product, product_id)
        if not product:
            return jsonify(ok=False, error="Товар не найден."), 404
        product.active = False
        db.session.commit()
        return jsonify(ok=True)

    @app.post("/api/admin/products/price-floor-preview")
    def api_price_floor_preview():
        require_admin()
        data = request.get_json(silent=True) or {}
        try:
            floor = parse_positive_int(data.get("minimum_price"), "Минимальная цена")
        except ValueError as exc:
            return jsonify(ok=False, error=str(exc)), 400
        query = products_below_minimum_price(floor)
        sample = query.order_by(Product.price.asc(), Product.id.asc()).limit(8).all()
        return jsonify(ok=True, count=query.count(), minimum_price=floor,
                       examples=[{"name": p.name, "price": p.price} for p in sample])

    @app.post("/api/admin/products/prices-floor")
    def api_prices_floor():
        """Recalculate prices: raise every product below the floor to that floor."""
        require_admin()
        data = request.get_json(silent=True) or {}
        try:
            floor = parse_positive_int(data.get("minimum_price"), "Минимальная цена")
        except ValueError as exc:
            return jsonify(ok=False, error=str(exc)), 400

        # One SQL UPDATE keeps the recalculation atomic: all matching products
        # receive the same floor, while prices at/above it remain untouched.
        try:
            changed = products_below_minimum_price(floor).update(
                {Product.price: floor}, synchronize_session=False
            )
            db.session.commit()
        except Exception:
            db.session.rollback()
            current_app.logger.exception("Не удалось выполнить перерасчёт цен")
            return jsonify(ok=False, error="Не удалось выполнить перерасчёт. Изменения отменены."), 500

        return jsonify(ok=True, changed=changed, minimum_price=floor,
                       message=f"Перерасчёт завершён. Обновлено товаров: {changed}. Минимальная цена: {floor} ₽.")

    @app.post("/api/admin/products/randomize-prices")
    def api_randomize_product_prices():
        """Apply one random multiplier in the 0.50x–5.00x range to all products."""
        require_admin()
        import random
        from decimal import Decimal, ROUND_HALF_UP
        multiplier = round(random.uniform(0.5, 5.0), 2)
        products = Product.query.all()
        try:
            for product in products:
                product.price = max(1, int((Decimal(product.price) * Decimal(str(multiplier))).quantize(Decimal('1'), rounding=ROUND_HALF_UP)))
            db.session.commit()
        except Exception:
            db.session.rollback()
            current_app.logger.exception("Не удалось применить случайный множитель цен")
            return jsonify(ok=False, error="Не удалось изменить цены. Изменения отменены."), 500
        return jsonify(ok=True, changed=len(products), multiplier=f"{multiplier:.2f}")

    @app.get("/api/admin/users")
    def api_admin_users():
        require_admin()
        users = User.query.order_by(User.created_at.desc()).all()
        return jsonify([{"name": u.name, "email": u.email, "role": u.role} for u in users])

    @app.cli.command("create-admin")
    @click.option("--email", prompt=True)
    @click.option("--name", default="Администратор", show_default=True)
    @click.password_option()
    def create_admin(email: str, name: str, password: str):
        """Create or promote a web administrator account."""
        normalized = email.strip().lower()
        if "@" not in normalized or len(password) < 12:
            raise click.ClickException("Нужен корректный email и пароль не короче 12 символов.")
        user = User.query.filter_by(email=normalized).first()
        if not user:
            user = User(name=name[:100], email=normalized, role="admin")
            db.session.add(user)
        user.role = "admin"
        user.password_hash = generate_password_hash(password)
        db.session.commit()
        click.echo(f"Администратор {normalized} создан/обновлён.")

    with app.app_context():
        db.create_all()
        import_legacy_users_file()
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

        admin_email = os.getenv("ADMIN_EMAIL", "").strip().lower()
        admin_password = os.getenv("ADMIN_PASSWORD", "")
        if admin_email and admin_password:
            if "@" not in admin_email or len(admin_password) < 12:
                raise RuntimeError("ADMIN_EMAIL должен быть email, ADMIN_PASSWORD — не короче 12 символов.")
            admin = User.query.filter_by(email=admin_email).first()
            if not admin:
                admin = User(name="Администратор", email=admin_email, role="admin")
                db.session.add(admin)
            admin.role = "admin"
            admin.password_hash = generate_password_hash(admin_password)
            db.session.commit()
        elif not User.query.filter_by(role="admin").first():
            # First local run: generate a private administrator credential once.
            bootstrap_email = "admin@valeria.local"
            bootstrap_password = secrets.token_urlsafe(16)
            admin = User.query.filter_by(email=bootstrap_email).first()
            if not admin:
                admin = User(name="Администратор", email=bootstrap_email, role="admin")
                db.session.add(admin)
            admin.role = "admin"
            admin.password_hash = generate_password_hash(bootstrap_password)
            db.session.commit()
            instance_dir = ROOT / "instance"
            instance_dir.mkdir(parents=True, exist_ok=True)
            credential_file = instance_dir / "first_admin_login.txt"
            credential_file.write_text(
                "Первый вход в VALERIA SHOES — панель администратора\n"
                f"Адрес: http://127.0.0.1:5000/admin\nEmail: {bootstrap_email}\n"
                f"Пароль: {bootstrap_password}\n\n"
                "Сохрани пароль. Для смены задай ADMIN_EMAIL и ADMIN_PASSWORD в .env.\n",
                encoding="utf-8",
            )
            try:
                credential_file.chmod(0o600)
            except OSError:
                pass
            app.config["BOOTSTRAP_ADMIN_CREDENTIALS"] = (bootstrap_email, bootstrap_password)

    return app


if __name__ == "__main__":
    raise SystemExit("Для публикации используй Gunicorn: см. README_RU.txt. Не запускай production через app.run().")
