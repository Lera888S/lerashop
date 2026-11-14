VALERIA SHOES — НАСТОЛЬНОЕ ПРИЛОЖЕНИЕ
Версия 0.5.2

ВАЖНО
- Интерфейс — нативные виджеты Qt (PySide6 Essentials), а не HTML.
- Flask + Flask-SQLAlchemy работают внутри приложения как backend и ORM.
- HTTP-сервер не запускается, localhost и браузер не используются.
- Для свежей установки используется PySide6-Essentials без QtWebEngine/Chromium и дополнительных PDF-модулей.

СТРУКТУРА
VALERIA_SHOES.py       — приложение и встроенный Flask backend.
public/                — фотографии обуви и иконка.
public/images/products — фотографии карточек товаров.
users.txt              — аккаунты, хэши паролей и роли.
start.bat              — проверяет зависимости и запускает приложение.
sobrat.py              — собирает Windows EXE и безопасный GitHub ZIP.
requirements.txt       — минимальные зависимости.
instance/              — создаётся автоматически; локальная база SQLite.

ЗАПУСК
1. Установи Python 3.11 или новее.
2. Открой папку проекта в VS Code.
3. Запусти start.bat.
4. При первом запуске создаётся администратор, пароль показывается один раз.
5. Пароль хранится в users.txt в виде хэша.

СБОРКА
Запусти: py sobrat.py
Скрипт подготовит dist/VALERIA_SHOES.exe и release/VALERIA_SHOES_GITHUB.zip.
EXE собирается на Windows через PyInstaller. public копируется рядом с EXE.

GITHUB
Публикуй release/VALERIA_SHOES_GITHUB.zip. В архив не входят users.txt, база данных, .env и локальные секреты.
Не публикуй свой users.txt.

ОГРАНИЧЕНИЯ
Оформление заказа доступно с оплатой при получении. Реальное списание с карты не подключено.
Google OAuth не подключён к нативной версии; регистрация и вход работают локально через users.txt.
