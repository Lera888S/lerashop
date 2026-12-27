# -*- coding: utf-8 -*-
"""Build the VALERIA SHOES website launcher EXE and a clean source archive."""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
APP = ROOT / "site_launcher.py"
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
        "--noconfirm", "--clean", "--onedir", "--windowed",
        "--name", "VALERIA_SHOES",
        "--collect-all", "PySide6.QtWebEngineCore",
        "--collect-all", "PySide6.QtWebEngineWidgets",
        "--hidden-import", "PySide6.QtWebEngineCore",
        "--hidden-import", "PySide6.QtWebEngineWidgets",
        "--distpath", str(DIST),
        "--workpath", str(ROOT / "build" / "pyinstaller"),
        "--specpath", str(ROOT / "build"),
        str(APP),
    ]
    run(command)
    # Qt WebEngine uses Chromium helper processes and resources, so an onedir
    # release is intentionally used instead of a fragile onefile bundle.
    app_dist = DIST / "VALERIA_SHOES"
    app_dist.mkdir(parents=True, exist_ok=True)
    for runtime_name in (
        "start.bat", "start_app.bat", "start_desktop_legacy.bat", "x.txt",
        "README_RU.txt", "VALERIA_SHOES.py", "requirements.txt", "requirements-web.txt",
        "users.txt.example", "run_web.py", "web_app.py", "site_launcher.py", ".env.example",
    ):
        source = ROOT / runtime_name
        if source.is_file():
            shutil.copy2(source, app_dist / runtime_name)
    target_vie = app_dist / "vie"
    if target_vie.exists():
        shutil.rmtree(target_vie)
    shutil.copytree(
        ROOT / "vie", target_vie,
        ignore=shutil.ignore_patterns(".venv", "instance", ".env", "__pycache__", "*.pyc", "*.log"),
    )
    # Copy the storefront and separate /admin portal templates/static assets.
    target_web = app_dist / "web"
    if target_web.exists():
        shutil.rmtree(target_web)
    shutil.copytree(ROOT / "web", target_web)
    # Keep editable product photos beside the executable as well as bundled.
    target_public = app_dist / "public"
    if target_public.exists():
        shutil.rmtree(target_public)
    shutil.copytree(PUBLIC, target_public)
    # Keep user accounts external and editable; never bake credentials into the EXE.
    if (ROOT / "users.txt").exists():
        shutil.copy2(ROOT / "users.txt", app_dist / "users.txt")
    else:
        shutil.copy2(ROOT / "users.txt.example", app_dist / "users.txt")
    shutil.copy2(ROOT / "README_RU.txt", app_dist / "README_RU.txt")
    # Keep the editable public website URL beside the frozen desktop executable.
    if (ROOT / "x.txt").exists():
        shutil.copy2(ROOT / "x.txt", app_dist / "x.txt")
    print(f"\nГотово: {app_dist / 'VALERIA_SHOES.exe'}")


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
