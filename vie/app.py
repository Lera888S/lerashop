# -*- coding: utf-8 -*-
"""HR employee registry website for VALERIA SHOES project bundle."""
from __future__ import annotations

import hmac
import os
import re
import secrets
from datetime import date, datetime, timedelta
from functools import wraps
from pathlib import Path
from urllib.parse import urlparse

from authlib.integrations.flask_client import OAuth
from dotenv import load_dotenv
from flask import (
    Flask, abort, flash, g, jsonify, redirect, render_template,
    request, session, url_for,
)
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import or_
from waitress import serve
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.middleware.proxy_fix import ProxyFix

BASE_DIR = Path(__file__).resolve().parent
PROJECT_DIR = BASE_DIR.parent
INSTANCE_DIR = BASE_DIR / "instance"
INSTANCE_DIR.mkdir(parents=True, exist_ok=True)
X_FILE = PROJECT_DIR / "x.txt"
load_dotenv(BASE_DIR / ".env")


db = SQLAlchemy()
oauth = OAuth()


class Employee(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(180), nullable=False, index=True)
    birth_date = db.Column(db.Date, nullable=False)
    passport_number = db.Column(db.String(16), nullable=False, unique=True)
    contact = db.Column(db.String(40), nullable=False)
    address = db.Column(db.String(300), nullable=False)
    department = db.Column(db.String(100), nullable=False, index=True)
    position = db.Column(db.String(100), nullable=False, index=True)
    salary = db.Column(db.Integer, nullable=False)
    hire_date = db.Column(db.Date, nullable=False)
    status = db.Column(db.String(20), nullable=False, default="Работает", index=True)
    dismissed_at = db.Column(db.Date, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)


class Admin(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(180), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False, default="")
    name = db.Column(db.String(100), nullable=False, default="HR-специалист")
    auth_type = db.Column(db.String(20), nullable=False, default="password")
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)


def _local_secret() -> str:
    path = INSTANCE_DIR / "local_secret_key.txt"
    if path.exists():
        saved = path.read_text(encoding="utf-8").strip()
        if saved:
            return saved
    value = secrets.token_urlsafe(48)
    path.write_text(value, encoding="utf-8")
    try:
        path.chmod(0o600)
    except OSError:
        pass
    return value


def _parse_date(value: str, label: str) -> date:
    try:
        parsed = date.fromisoformat(str(value).strip())
    except (TypeError, ValueError):
        raise ValueError(f"Укажи корректную дату: «{label}».")
    if parsed > date.today():
        raise ValueError(f"Дата «{label}» не может быть в будущем.")
    return parsed


def _normalize_employee_form(data) -> dict:
    full_name = " ".join(str(data.get("full_name", "")).split())
    passport = re.sub(r"\D", "", str(data.get("passport_number", "")))
    contact = re.sub(r"\D", "", str(data.get("contact", "")))
    address = str(data.get("address", "")).strip()
    department = str(data.get("department", "")).strip()
    position = str(data.get("position", "")).strip()
    try:
        salary = int(str(data.get("salary", "")).replace(" ", ""))
    except (TypeError, ValueError):
        raise ValueError("Зарплата должна быть целым числом в рублях.")
    if len(full_name) < 5 or len(full_name) > 180:
        raise ValueError("Укажи ФИО полностью (от 5 до 180 символов).")
    if len(passport) != 10:
        raise ValueError("Паспорт должен содержать ровно 10 цифр: серия и номер.")
    if len(contact) < 10 or len(contact) > 15:
        raise ValueError("Укажи корректный номер телефона.")
    if len(address) < 5 or len(address) > 300:
        raise ValueError("Укажи полный адрес проживания.")
    if not department or len(department) > 100:
        raise ValueError("Укажи отдел (до 100 символов).")
    if not position or len(position) > 100:
        raise ValueError("Укажи должность (до 100 символов).")
    if salary < 0 or salary > 2_000_000_000:
        raise ValueError("Проверь размер зарплаты.")
    birth_date = _parse_date(data.get("birth_date", ""), "дата рождения")
    hire_date = _parse_date(data.get("hire_date", ""), "дата принятия на работу")
    if birth_date >= date.today():
        raise ValueError("Дата рождения должна быть в прошлом.")
    if hire_date < birth_date:
        raise ValueError("Дата приёма не может быть раньше даты рождения.")
    return {
        "full_name": full_name,
        "birth_date": birth_date,
        "passport_number": f"{passport[:4]} {passport[4:]}",
        "contact": "+" + contact,
        "address": address,
        "department": department,
        "position": position,
        "salary": salary,
        "hire_date": hire_date,
    }


def _csrf_token() -> str:
    token = session.get("_csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session["_csrf_token"] = token
    return token


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("admin_id"):
            return redirect(url_for("login", next=request.full_path))
        g.admin = db.session.get(Admin, int(session["admin_id"]))
        if not g.admin:
            session.clear()
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


def create_app() -> Flask:
    app = Flask(__name__, template_folder="templates", static_folder="static")
    secret = os.getenv("SECRET_KEY", "").strip() or _local_secret()
    database_url = os.getenv("HR_DATABASE_URL", "").strip()
    if database_url.startswith("postgres://"):
        database_url = "postgresql+psycopg://" + database_url[len("postgres://"):]
    elif database_url.startswith("postgresql://"):
        database_url = "postgresql+psycopg://" + database_url[len("postgresql://"):]
    if not database_url:
        db_path = (INSTANCE_DIR / "hr_employees.sqlite3").resolve().as_posix()
        database_url = f"sqlite:///{db_path}"

    app.config.update(
        SECRET_KEY=secret,
        SQLALCHEMY_DATABASE_URI=database_url,
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SECURE=False,  # local HTTP + HTTPS tunnel (TLS terminates at tunnel provider)
        SESSION_COOKIE_SAMESITE="Lax",
        PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
        MAX_CONTENT_LENGTH=1024 * 1024,
    )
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
    def protect_requests():
        _csrf_token()
        if request.method == "POST" and request.endpoint not in {"google_callback"}:
            received = request.form.get("csrf_token", "")
            expected = session.get("_csrf_token", "")
            if not received or not expected or not hmac.compare_digest(received, expected):
                abort(400, description="Защита формы не пройдена. Обнови страницу.")

    @app.context_processor
    def template_globals():
        return {"csrf_token": _csrf_token(), "google_login_enabled": app.config["GOOGLE_LOGIN_ENABLED"],
                "admin": getattr(g, "admin", None)}

    @app.after_request
    def security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Cache-Control", "no-store")
        response.headers.setdefault("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self'; img-src 'self' data:")
        return response

    @app.get("/health")
    def health():
        return jsonify(status="ok", application="HR employee registry")

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            email = str(request.form.get("email", "")).strip().lower()
            password = str(request.form.get("password", ""))
            admin = Admin.query.filter_by(email=email).first()
            if admin and admin.password_hash and check_password_hash(admin.password_hash, password):
                session.clear()
                session["admin_id"] = admin.id
                session.permanent = True
                session["_csrf_token"] = secrets.token_urlsafe(32)
                next_url = request.args.get("next", "")
                if next_url.startswith("/") and not next_url.startswith("//"):
                    return redirect(next_url)
                return redirect(url_for("employees"))
            flash("Неверный логин или пароль.", "error")
        return render_template("login.html")

    @app.get("/auth/google")
    def google_login():
        if not app.config["GOOGLE_LOGIN_ENABLED"]:
            flash("Google OAuth не настроен. Заполни GOOGLE_CLIENT_ID и GOOGLE_CLIENT_SECRET в vie/.env.", "error")
            return redirect(url_for("login"))
        return oauth.google.authorize_redirect(url_for("google_callback", _external=True))

    @app.get("/auth/google/callback")
    def google_callback():
        if not app.config["GOOGLE_LOGIN_ENABLED"]:
            abort(503)
        try:
            token = oauth.google.authorize_access_token()
            info = token.get("userinfo") or oauth.google.userinfo()
        except Exception:
            app.logger.exception("Google OAuth callback failed")
            flash("Не удалось войти через Google. Проверь OAuth-настройки.", "error")
            return redirect(url_for("login"))
        email = str(info.get("email", "")).strip().lower()
        allowed = {item.strip().lower() for item in os.getenv("HR_ALLOWED_EMAILS", "").split(",") if item.strip()}
        if info.get("email_verified") is not True or not email or email not in allowed:
            flash("Этот Google-аккаунт не добавлен в HR_ALLOWED_EMAILS.", "error")
            return redirect(url_for("login"))
        admin = Admin.query.filter_by(email=email).first()
        if not admin:
            admin = Admin(email=email, name=str(info.get("name") or "HR-специалист")[:100], auth_type="google")
            db.session.add(admin)
            db.session.commit()
        session.clear()
        session["admin_id"] = admin.id
        session.permanent = True
        session["_csrf_token"] = secrets.token_urlsafe(32)
        return redirect(url_for("employees"))

    @app.post("/logout")
    @login_required
    def logout():
        session.clear()
        flash("Ты вышел из системы.", "success")
        return redirect(url_for("login"))

    @app.get("/")
    @login_required
    def employees():
        query = Employee.query
        search = request.args.get("q", "").strip()
        department = request.args.get("department", "").strip()
        position = request.args.get("position", "").strip()
        status = request.args.get("status", "").strip()
        if search:
            query = query.filter(Employee.full_name.ilike(f"%{search}%"))
        if department:
            query = query.filter_by(department=department)
        if position:
            query = query.filter_by(position=position)
        if status in {"Работает", "Уволен"}:
            query = query.filter_by(status=status)
        rows = query.order_by(Employee.status.asc(), Employee.full_name.asc()).all()
        departments = [r[0] for r in db.session.query(Employee.department).distinct().order_by(Employee.department).all()]
        positions = [r[0] for r in db.session.query(Employee.position).distinct().order_by(Employee.position).all()]
        total = Employee.query.count()
        active = Employee.query.filter_by(status="Работает").count()
        dismissed = Employee.query.filter_by(status="Уволен").count()
        return render_template("employees.html", employees=rows, search=search,
            selected_department=department, selected_position=position, selected_status=status,
            departments=departments, positions=positions, total=total, active=active, dismissed=dismissed)

    @app.route("/employees/new", methods=["GET", "POST"])
    @login_required
    def employee_new():
        if request.method == "POST":
            try:
                values = _normalize_employee_form(request.form)
                existing = Employee.query.filter_by(passport_number=values["passport_number"]).first()
                if existing:
                    raise ValueError("Сотрудник с таким паспортом уже существует.")
                employee = Employee(**values)
                db.session.add(employee)
                db.session.commit()
                flash("Сотрудник добавлен.", "success")
                return redirect(url_for("employees"))
            except ValueError as exc:
                db.session.rollback()
                flash(str(exc), "error")
        return render_template("employee_form.html", employee=None, page_title="Новый сотрудник")

    @app.route("/employees/<int:employee_id>/edit", methods=["GET", "POST"])
    @login_required
    def employee_edit(employee_id):
        employee = db.get_or_404(Employee, employee_id)
        if employee.status == "Уволен":
            flash("Редактирование заблокировано: сотрудник уволен.", "error")
            return redirect(url_for("employees"))
        if request.method == "POST":
            try:
                values = _normalize_employee_form(request.form)
                duplicate = Employee.query.filter(Employee.passport_number == values["passport_number"], Employee.id != employee.id).first()
                if duplicate:
                    raise ValueError("Этот паспорт уже привязан к другому сотруднику.")
                for key, value in values.items():
                    setattr(employee, key, value)
                db.session.commit()
                flash("Данные сотрудника обновлены.", "success")
                return redirect(url_for("employees"))
            except ValueError as exc:
                db.session.rollback()
                flash(str(exc), "error")
        return render_template("employee_form.html", employee=employee, page_title="Редактирование сотрудника")

    @app.post("/employees/<int:employee_id>/dismiss")
    @login_required
    def employee_dismiss(employee_id):
        employee = db.get_or_404(Employee, employee_id)
        if employee.status != "Уволен":
            employee.status = "Уволен"
            employee.dismissed_at = date.today()
            db.session.commit()
            flash(f"{employee.full_name}: установлен статус «Уволен». Запись сохранена.", "success")
        return redirect(url_for("employees"))

    @app.errorhandler(400)
    def bad_request(error):
        return render_template("error.html", code=400, message=getattr(error, "description", "Некорректный запрос.")), 400

    with app.app_context():
        db.create_all()
        admin_email = os.getenv("HR_ADMIN_EMAIL", "admin@localhost").strip().lower() or "admin@localhost"
        admin_password = os.getenv("HR_ADMIN_PASSWORD", "")
        bootstrap_password = ""
        existing_admin = Admin.query.filter_by(email=admin_email).first()
        if not Admin.query.first():
            if not admin_password:
                bootstrap_password = secrets.token_urlsafe(12)
                admin_password = bootstrap_password
            if len(admin_password) < 12:
                raise RuntimeError("HR_ADMIN_PASSWORD должен содержать не менее 12 символов.")
            new_admin = Admin(email=admin_email, name="HR-специалист", password_hash=generate_password_hash(admin_password))
            db.session.add(new_admin)
            db.session.commit()
            if bootstrap_password:
                credential_file = INSTANCE_DIR / "first_admin_login.txt"
                credential_file.write_text(
                    f"Первый вход в HR-сайт\nEmail: {admin_email}\nПароль: {bootstrap_password}\n\nДля смены пароля задай HR_ADMIN_PASSWORD в vie/.env и перезапусти start.bat.\n",
                    encoding="utf-8",
                )
                try:
                    credential_file.chmod(0o600)
                except OSError:
                    pass
                app.config["BOOTSTRAP_CREDENTIALS"] = (admin_email, bootstrap_password)
        elif admin_password:
            if len(admin_password) < 12:
                raise RuntimeError("HR_ADMIN_PASSWORD должен содержать не менее 12 символов.")
            if existing_admin:
                existing_admin.password_hash = generate_password_hash(admin_password)
                existing_admin.auth_type = "password"
                db.session.commit()
    return app


def read_public_site_url() -> str:
    """Return the exact current public URL written in the project-root x.txt."""
    candidates = [X_FILE, BASE_DIR / "x.txt"]
    for path in candidates:
        if not path.is_file():
            continue
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except OSError:
            continue
        for raw in lines:
            value = raw.strip()
            if not value or value.startswith("#"):
                continue
            if value.upper().startswith("SITE_URL="):
                value = value.split("=", 1)[1].strip()
            if not value:
                continue
            parsed = urlparse(value)
            if parsed.scheme in {"http", "https"} and parsed.netloc and not parsed.username and not parsed.password:
                return value.rstrip("/")
    value = os.getenv("SITE_URL", "").strip()
    parsed = urlparse(value)
    if parsed.scheme in {"http", "https"} and parsed.netloc and not parsed.username and not parsed.password:
        return value.rstrip("/")
    return ""


def main() -> int:
    app = create_app()
    port = int(os.getenv("HR_PORT", "5000"))
    local_url = f"http://127.0.0.1:{port}"
    public_url = read_public_site_url()
    print("\n====================================================")
    print("        HR — УЧЁТ СОТРУДНИКОВ")
    print("====================================================")
    print(f"Локальный адрес:       {local_url}")
    print(f"Цель для туннеля:      http://127.0.0.1:{port}")
    if public_url:
        print(f"Ссылка из x.txt:       {public_url}")
        print("Встроенный Chromium приложения откроет именно ссылку из x.txt.")
    else:
        print("Публичная ссылка пока не указана; встроенный Chromium откроет localhost.")
        print("После запуска туннеля впиши ссылку в корневой x.txt:")
        print("SITE_URL=https://твоя-ссылка-туннеля")
        print("После записи ссылки в x.txt приложение автоматически переключится на неё.")
    print("Оставь это окно запущенным: оно держит сайт доступным через туннель.")
    credentials = app.config.get("BOOTSTRAP_CREDENTIALS")
    if credentials:
        print("\nПЕРВЫЙ ВХОД (сохрани эти данные):")
        print(f"Email: {credentials[0]}")
        print(f"Пароль: {credentials[1]}")
        print(f"Копия данных также записана в: {INSTANCE_DIR / 'first_admin_login.txt'}")
    print("\nДля остановки нажми Ctrl+C.\n")
    print("Окно приложения откроет эту страницу во встроенном Chromium; системный браузер не запускается.")
    try:
        serve(app, host="0.0.0.0", port=port, threads=8, url_scheme="http")
    except OSError as exc:
        print(f"Не удалось открыть порт {port}: {exc}")
        print("Закрой программу, которая использует этот порт, или измени HR_PORT в vie/.env.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
