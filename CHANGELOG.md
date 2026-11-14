# Changelog

## 0.5.2
- Fixed startup crash: add the sidebar QWidget to the root layout instead of passing its QVBoxLayout to addWidget().
- Switched the dependency from the full PySide6 bundle to PySide6-Essentials. A fresh install no longer downloads QtWebEngine/Chromium or the optional PDF/Addons packages.
- Updated the Windows dependency check to validate QtWidgets directly.
- Excluded WebEngine and Qt PDF modules from PyInstaller builds.

## 0.5.1
- Fixed Windows start.bat: robust Python discovery (py launcher, PATH, common install paths).
- Added optional Python 3.13 installation through winget when Python is missing.
- Replaced non-ASCII batch output with ASCII messages to avoid CMD code-page corruption.
- Quoted all virtual-environment and executable paths; verify .venv creation before continuing.
- Skip pip when Flask, Flask-SQLAlchemy and Qt widgets are already importable.

## 0.5.0
- Native PySide6 desktop UI with embedded Flask backend and SQLAlchemy.
- No HTML/Chromium/browser window or localhost server.
- Local product photos in public/images/products.
- users.txt based account roles, SQLite catalog and orders.
- Catalog, search, filters, cart, favorites, login/registration, orders and admin stock management.
