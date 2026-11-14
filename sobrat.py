# -*- coding: utf-8 -*-
"""Build VALERIA SHOES.exe (Windows) and a clean GitHub source archive."""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
APP = ROOT / "VALERIA_SHOES.py"
PUBLIC = ROOT / "public"
DIST = ROOT / "dist"
RELEASE = ROOT / "release"

EXCLUDE_DIRS = {
    ".git", ".venv", "venv", "__pycache__", "instance", "build", "dist",
    "release", ".pytest_cache", ".mypy_cache",
}
EXCLUDE_FILES = {
    "users.txt", ".env", "VALERIA_SHOES.spec",
}


def run(command: list[str]) -> None:
    print("\n>", subprocess.list2cmdline(command))
    subprocess.run(command, cwd=ROOT, check=True)


def ensure_pyinstaller() -> None:
    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        print("PyInstaller не найден. Устанавливаю его один раз...")
        run([sys.executable, "-m", "pip", "install", "PyInstaller>=6.10,<7"])


def build_exe() -> None:
    if os.name != "nt":
        raise RuntimeError("Сборка Windows .exe выполняется на Windows. Запусти sobrat.py на своём ПК.")
    ensure_pyinstaller()
    DIST.mkdir(parents=True, exist_ok=True)
    command = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm", "--clean", "--onefile", "--windowed",
        "--name", "VALERIA_SHOES",
        "--distpath", str(DIST),
        "--workpath", str(ROOT / "build" / "pyinstaller"),
        "--specpath", str(ROOT / "build"),
        "--collect-all", "PySide6",
        "--collect-all", "shiboken6",
        "--exclude-module", "PySide6.QtWebEngineCore",
        "--exclude-module", "PySide6.QtWebEngineWidgets",
        "--exclude-module", "PySide6.QtWebEngineQuick",
        "--exclude-module", "PySide6.QtPdf",
        "--exclude-module", "PySide6.QtPdfWidgets",
        "--hidden-import", "flask_sqlalchemy",
        "--hidden-import", "sqlalchemy.dialects.sqlite",
        "--add-data", f"{PUBLIC};public",
        str(APP),
    ]
    run(command)
    # Keep editable product photos beside the executable as well as bundled.
    target_public = DIST / "public"
    if target_public.exists():
        shutil.rmtree(target_public)
    shutil.copytree(PUBLIC, target_public)
    # Keep user accounts external and editable; never bake credentials into the EXE.
    if (ROOT / "users.txt").exists():
        shutil.copy2(ROOT / "users.txt", DIST / "users.txt")
    else:
        shutil.copy2(ROOT / "users.txt.example", DIST / "users.txt")
    shutil.copy2(ROOT / "README_RU.txt", DIST / "README_RU.txt")
    print(f"\nГотово: {DIST / 'VALERIA_SHOES.exe'}")


def build_github_zip() -> Path:
    RELEASE.mkdir(parents=True, exist_ok=True)
    output = RELEASE / "VALERIA_SHOES_GITHUB.zip"
    if output.exists():
        output.unlink()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path in sorted(ROOT.rglob("*")):
            if not path.is_file():
                continue
            relative = path.relative_to(ROOT)
            if any(part in EXCLUDE_DIRS for part in relative.parts):
                continue
            if path.name in EXCLUDE_FILES:
                continue
            if path.name.startswith("client_secret") and path.suffix.lower() == ".json":
                continue
            if path.suffix.lower() in {".db", ".sqlite", ".sqlite3", ".pyc", ".pyo", ".log"}:
                continue
            archive.write(path, Path("VALERIA_SHOES") / relative)
    print(f"\nGitHub-архив готов: {output}")
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description="Сборка VALERIA SHOES")
    parser.add_argument("--exe", action="store_true", help="собрать только Windows EXE")
    parser.add_argument("--github", action="store_true", help="собрать только безопасный ZIP для GitHub")
    args = parser.parse_args()

    if args.exe and args.github:
        parser.error("Используй --exe, --github или вообще без параметров для обеих сборок.")
    try:
        if args.github:
            build_github_zip()
        elif args.exe:
            build_exe()
        else:
            build_github_zip()
            build_exe()
        return 0
    except subprocess.CalledProcessError as exc:
        print(f"Ошибка команды сборки (код {exc.returncode}).")
        return exc.returncode or 1
    except Exception as exc:
        print(f"Ошибка сборки: {exc}")
        if os.name != "nt" and not args.github:
            print("Для создания Windows EXE запусти этот файл на Windows.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
