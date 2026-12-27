# -*- coding: utf-8 -*-
"""Run the VALERIA SHOES public storefront and its separate /admin portal."""
from __future__ import annotations

import os
import secrets
from pathlib import Path

from dotenv import load_dotenv
from waitress import serve

ROOT = Path(__file__).resolve().parent
INSTANCE = ROOT / "instance"
INSTANCE.mkdir(parents=True, exist_ok=True)
load_dotenv(ROOT / ".env", override=False)


def persistent_secret() -> str:
    key_file = INSTANCE / "local_secret_key.txt"
    try:
        value = key_file.read_text(encoding="utf-8").strip()
        if value:
            return value
    except OSError:
        pass
    value = secrets.token_urlsafe(48)
    key_file.write_text(value, encoding="utf-8")
    try:
        key_file.chmod(0o600)
    except OSError:
        pass
    return value


# Local/tunnel mode uses a persistent SQLite database. A hosted deployment can
# still provide DATABASE_URL and SECRET_KEY through its environment variables.
os.environ.setdefault("SECRET_KEY", persistent_secret())
if not os.getenv("DATABASE_URL", "").strip():
    db_file = (INSTANCE / "valeria_shoes.sqlite3").resolve().as_posix()
    os.environ["DATABASE_URL"] = f"sqlite:///{db_file}"
os.environ.setdefault("COOKIE_SECURE", "false")

from web_app import create_app, read_site_url  # noqa: E402


def main() -> int:
    app = create_app()
    port_raw = os.getenv("APP_PORT", "5000")
    try:
        port = int(port_raw)
        if not 1 <= port <= 65535:
            raise ValueError
    except ValueError:
        raise RuntimeError("APP_PORT должен быть числом от 1 до 65535.")

    print("\n===============================================")
    print("       VALERIA SHOES — ИНТЕРНЕТ-МАГАЗИН")
    print("===============================================")
    print(f"Сайт для покупателей: http://127.0.0.1:{port}/")
    print(f"Вход администратора: http://127.0.0.1:{port}/admin")
    print(f"Цель туннеля:        127.0.0.1:{port}")
    public_url = read_site_url()
    if public_url:
        print(f"Публичный адрес:     {public_url}")
    else:
        print("Публичный адрес пока не указан. После включения туннеля запиши его в x.txt:")
        print("SITE_URL=https://твоя-ссылка")
    print(f"База данных:         {os.environ['DATABASE_URL']}")
    credentials = app.config.get("BOOTSTRAP_ADMIN_CREDENTIALS")
    if credentials:
        print("\nПЕРВЫЙ ВХОД АДМИНИСТРАТОРА (сохрани эти данные):")
        print(f"Email: {credentials[0]}")
        print(f"Пароль: {credentials[1]}")
        print(f"Копия: {INSTANCE / 'first_admin_login.txt'}")
    print("\nОставь это окно открытым, пока сайт используется через туннель.")
    print("Для остановки нажми Ctrl+C.\n")
    serve(app, host="0.0.0.0", port=port, threads=12, url_scheme="http")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
