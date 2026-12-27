# -*- coding: utf-8 -*-
"""Desktop shell: public storefront at / and the separate editor at /admin."""
from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import urlopen


def app_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


ROOT = app_root()
SERVER_SCRIPT = ROOT / "run_web.py"
REQUIREMENTS = ROOT / "requirements.txt"
X_FILE = ROOT / "x.txt"
INSTANCE = ROOT / "instance"


def valid_http_url(value: str) -> str:
    parsed = urlparse(value.strip())
    if parsed.scheme in {"http", "https"} and parsed.netloc and not parsed.username and not parsed.password:
        return value.strip().rstrip("/")
    return ""


def read_public_url() -> str:
    try:
        lines = X_FILE.read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        return ""
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.upper().startswith("SITE_URL="):
            line = line.split("=", 1)[1].strip().strip('"').strip("'")
        url = valid_http_url(line)
        if url:
            return url
    return ""


def read_port() -> int:
    value = os.getenv("APP_PORT", "5000")
    env_file = ROOT / ".env"
    try:
        for raw in env_file.read_text(encoding="utf-8-sig").splitlines():
            line = raw.strip()
            if line.startswith("APP_PORT="):
                value = line.split("=", 1)[1].strip().strip('"').strip("'")
                break
    except OSError:
        pass
    try:
        port = int(value)
        if 1 <= port <= 65535:
            return port
    except (TypeError, ValueError):
        pass
    return 5000


def find_python() -> str:
    if not getattr(sys, "frozen", False):
        return sys.executable
    candidates = []
    python_path = shutil.which("python")
    if python_path:
        candidates.append(python_path)
    py_launcher = shutil.which("py")
    if py_launcher:
        try:
            result = subprocess.run([py_launcher, "-3", "-c", "import sys; print(sys.executable)"],
                                    capture_output=True, text=True, timeout=10, check=True)
            resolved = result.stdout.strip().splitlines()[-1]
            if resolved:
                candidates.insert(0, resolved)
        except (OSError, subprocess.SubprocessError, IndexError):
            pass
    for candidate in candidates:
        try:
            check = subprocess.run([candidate, "-c", "import sys; raise SystemExit(0 if sys.version_info >= (3,11) else 1)"],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
            if check.returncode == 0:
                return candidate
        except (OSError, subprocess.SubprocessError):
            continue
    raise RuntimeError("Для запуска нужен Python 3.11 или новее. Установи Python и включи Add Python to PATH.")


def ensure_environment(python_exe: str) -> Path:
    if not SERVER_SCRIPT.is_file() or not REQUIREMENTS.is_file():
        raise RuntimeError(f"Не найдены файлы сайта: {SERVER_SCRIPT} или {REQUIREMENTS}")
    venv_dir = ROOT / ".venv"
    venv_python = venv_dir / "Scripts" / "python.exe" if os.name == "nt" else venv_dir / "bin" / "python"
    if not venv_python.is_file():
        print("Создаю Python-окружение VALERIA SHOES...")
        subprocess.run([python_exe, "-m", "venv", str(venv_dir)], cwd=ROOT, check=True)
    imports = (
        "import flask, flask_sqlalchemy, authlib, requests, dotenv, waitress; "
        "from PySide6.QtWidgets import QApplication; "
        "from PySide6.QtWebEngineWidgets import QWebEngineView"
    )
    probe = subprocess.run([str(venv_python), "-c", imports], cwd=ROOT,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if probe.returncode != 0:
        print("Устанавливаю компоненты сайта и встроенного Chromium. Это требуется только при первом запуске...")
        subprocess.run([str(venv_python), "-m", "pip", "install", "--disable-pip-version-check", "-r", str(REQUIREMENTS)],
                       cwd=ROOT, check=True)
        subprocess.run([str(venv_python), "-c", imports], cwd=ROOT, check=True)
    return venv_python


def port_is_open(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.5):
            return True
    except OSError:
        return False


def server_is_ready(port: int) -> bool:
    """Accept only the VALERIA store, never another service sharing port 5000."""
    try:
        with urlopen(f"http://127.0.0.1:{port}/health", timeout=2) as response:
            if response.status != 200:
                return False
            payload = json.loads(response.read().decode("utf-8"))
            return payload.get("app") == "VALERIA SHOES WEB"
    except (HTTPError, URLError, TimeoutError, OSError, ValueError, UnicodeDecodeError):
        return False


def start_server(python_exe: Path, port: int) -> subprocess.Popen | None:
    if server_is_ready(port):
        print(f"VALERIA SHOES уже запущен: http://127.0.0.1:{port}/")
        return None
    if port_is_open(port):
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            if server_is_ready(port):
                return None
            time.sleep(0.4)
        raise RuntimeError(
            f"Порт {port} занят другим приложением или старым сервером, а не VALERIA SHOES. "
            "Закрой старое окно сервера (например, HR-прототип) либо измени APP_PORT в .env."
        )
    env = os.environ.copy()
    env["APP_PORT"] = str(port)
    flags = getattr(subprocess, "CREATE_NEW_CONSOLE", 0) if os.name == "nt" else 0
    process = subprocess.Popen([str(python_exe), "-u", str(SERVER_SCRIPT)], cwd=ROOT,
                               env=env, creationflags=flags)
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        if server_is_ready(port):
            print(f"Сайт готов: http://127.0.0.1:{port}/")
            return process
        if process.poll() is not None:
            raise RuntimeError("Сервер завершился при запуске. Проверь окно сервера и сообщение об ошибке.")
        time.sleep(0.35)
    process.terminate()
    raise RuntimeError(f"Сайт не ответил за 60 секунд на http://127.0.0.1:{port}/")


def run_window(server_process: subprocess.Popen | None, port: int) -> int:
    try:
        from PySide6.QtCore import QTimer, QUrl, Qt
        from PySide6.QtGui import QAction, QIcon
        from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile
        from PySide6.QtWebEngineWidgets import QWebEngineView
        from PySide6.QtWidgets import QApplication, QLineEdit, QMainWindow, QMessageBox, QToolBar
    except ImportError as exc:
        raise RuntimeError("Не найден встроенный Chromium (Qt WebEngine). Запусти start.bat для установки компонентов.") from exc

    class InternalPage(QWebEnginePage):
        def createWindow(self, _window_type):
            return self

    class BrowserWindow(QMainWindow):
        def __init__(self):
            super().__init__()
            self.server_process = server_process
            self.setWindowTitle("VALERIA SHOES")
            self.resize(1360, 860)
            icon = ROOT / "public" / "valeria_shoes.ico"
            if icon.is_file():
                self.setWindowIcon(QIcon(str(icon)))
            toolbar = QToolBar("Навигация")
            toolbar.setMovable(False)
            toolbar.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
            self.addToolBar(toolbar)
            for label, callback in (("←", lambda: self.web.back()), ("→", lambda: self.web.forward()),
                                    ("Обновить", lambda: self.web.reload())):
                action = QAction(label, self)
                action.triggered.connect(callback)
                toolbar.addAction(action)
            home_action = QAction("Магазин", self)
            home_action.triggered.connect(lambda: self.navigate_path("/"))
            toolbar.addAction(home_action)
            admin_action = QAction("Админ-панель", self)
            admin_action.triggered.connect(lambda: self.navigate_path("/admin"))
            toolbar.addAction(admin_action)
            tunnel_action = QAction("Перечитать x.txt", self)
            tunnel_action.triggered.connect(self.open_configured_url)
            toolbar.addAction(tunnel_action)
            self.address = QLineEdit()
            self.address.setPlaceholderText("Адрес сайта, например /admin")
            self.address.setMinimumWidth(350)
            self.address.returnPressed.connect(self.go_to_address)
            toolbar.addWidget(self.address)

            INSTANCE.mkdir(parents=True, exist_ok=True)
            profile_dir = INSTANCE / "chromium_profile"
            cache_dir = INSTANCE / "chromium_cache"
            profile_dir.mkdir(parents=True, exist_ok=True)
            cache_dir.mkdir(parents=True, exist_ok=True)
            self.profile = QWebEngineProfile("VALERIA_SHOES", self)
            self.profile.setPersistentStoragePath(str(profile_dir))
            self.profile.setCachePath(str(cache_dir))
            self.profile.setPersistentCookiesPolicy(QWebEngineProfile.PersistentCookiesPolicy.ForcePersistentCookies)
            self.web = QWebEngineView(self)
            self.web.setPage(InternalPage(self.profile, self.web))
            self.setCentralWidget(self.web)
            self.web.urlChanged.connect(lambda url: self.address.setText(url.toString()))
            self.web.titleChanged.connect(self.update_title)
            self.web.loadStarted.connect(lambda: self.statusBar().showMessage("Загрузка VALERIA SHOES…"))
            self.web.loadFinished.connect(self.load_finished)
            self.last_public_url = read_public_url()
            self.navigate(self.last_public_url or f"http://127.0.0.1:{port}/")
            self.statusBar().showMessage(f"VALERIA SHOES · встроенный Chromium · localhost:{port}")
            self.watcher = QTimer(self)
            self.watcher.setInterval(2500)
            self.watcher.timeout.connect(self.watch_x_file)
            self.watcher.start()

        def navigate(self, value: str):
            value = valid_http_url(value)
            if value:
                self.web.setUrl(QUrl(value))
            else:
                QMessageBox.warning(self, "Неверный адрес", "Разрешены только адреса http:// и https://")

        def update_title(self, title: str):
            self.setWindowTitle(f"{title} — VALERIA SHOES" if title else "VALERIA SHOES")

        def load_finished(self, ok: bool):
            self.statusBar().showMessage("Сайт открыт во встроенном Chromium" if ok else "Не удалось загрузить сайт. Проверь сервер и туннель.", 7000)

        def navigate_path(self, path: str):
            current = QUrl(self.web.url())
            if current.scheme() not in {"http", "https"} or not current.host():
                current = QUrl(self.last_public_url or f"http://127.0.0.1:{port}/")
            current.setPath(path)
            current.setQuery("")
            current.setFragment("")
            self.web.setUrl(current)

        def go_to_address(self):
            value = self.address.text().strip()
            if value.startswith("/"):
                self.navigate_path(value)
                return
            if "://" not in value:
                value = "https://" + value
            self.navigate(value)

        def open_configured_url(self):
            value = read_public_url()
            if not value:
                QMessageBox.information(self, "Ссылка не указана", "Впиши публичный адрес туннеля в x.txt:\nSITE_URL=https://твоя-ссылка")
                return
            self.last_public_url = value
            self.navigate(value)

        def watch_x_file(self):
            value = read_public_url()
            if value and value != self.last_public_url:
                current_path = QUrl(self.web.url()).path() or "/"
                self.last_public_url = value
                target = QUrl(value)
                target.setPath(current_path)
                self.web.setUrl(target)
                self.statusBar().showMessage("Открыта новая ссылка из x.txt", 5000)

        def closeEvent(self, event):
            if self.server_process and self.server_process.poll() is None:
                self.server_process.terminate()
                try:
                    self.server_process.wait(timeout=4)
                except subprocess.TimeoutExpired:
                    self.server_process.kill()
            event.accept()

    QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    app = QApplication(sys.argv)
    app.setApplicationName("VALERIA SHOES")
    app.setOrganizationName("VALERIA SHOES")
    window = BrowserWindow()
    window.show()
    return app.exec()


def main() -> int:
    try:
        python_exe = find_python()
        venv_python = ensure_environment(python_exe)
        port = read_port()
        server_process = start_server(venv_python, port)
        print("\nVALERIA SHOES — встроенный Chromium")
        print(f"Пользовательский сайт: http://127.0.0.1:{port}/")
        print(f"Вход администратора:   http://127.0.0.1:{port}/admin")
        print(f"Цель туннеля:          127.0.0.1:{port}")
        print("Системный браузер не запускается. Оба раздела открываются внутри окна приложения.\n")
        return run_window(server_process, port)
    except subprocess.CalledProcessError as exc:
        print(f"Не удалось подготовить зависимости VALERIA SHOES (код {exc.returncode}).")
        input("Нажми Enter для выхода...")
        return exc.returncode or 1
    except Exception as exc:
        print(f"Ошибка запуска VALERIA SHOES: {exc}")
        input("Нажми Enter для выхода...")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
