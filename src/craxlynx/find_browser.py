"""Localiza Chrome / Chromium / Edge (o la caché de Playwright) y detecta su versión."""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Optional


class BrowserNotFoundError(RuntimeError):
    """No se encontró ningún navegador Chromium utilizable."""


_VERSION_CACHE: dict[str, Optional[dict[str, Any]]] = {}
_VERSION_RE = re.compile(r"(\d+)\.(\d+)\.(\d+)\.(\d+)")
_MAJOR_RE = re.compile(r"(\d+)")


def parse_version_string(raw: Any) -> Optional[dict[str, Any]]:
    text = str(raw or "")
    match = _VERSION_RE.search(text)
    if match:
        return {"full": match.group(0), "major": int(match.group(1))}
    major_only = _MAJOR_RE.search(text)
    if major_only:
        return {"full": f"{major_only.group(1)}.0.0.0", "major": int(major_only.group(1))}
    return None


def _playwright_cache_dirs() -> list[Path]:
    home = Path.home()
    if sys.platform == "win32":
        local = os.environ.get("LOCALAPPDATA")
        return [Path(local) / "ms-playwright"] if local else []
    if sys.platform == "darwin":
        return [home / "Library" / "Caches" / "ms-playwright"]
    return [home / ".cache" / "ms-playwright"]


def _find_in_playwright_cache() -> list[str]:
    layouts = {
        "win32": [("chrome-win64", "chrome.exe"), ("chrome-win", "chrome.exe")],
        "darwin": [
            ("chrome-mac-arm64", "Chromium.app/Contents/MacOS/Chromium"),
            ("chrome-mac", "Chromium.app/Contents/MacOS/Chromium"),
            ("chrome-mac-arm64", "Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing"),
            ("chrome-mac", "Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing"),
        ],
        "linux": [("chrome-linux64", "chrome"), ("chrome-linux", "chrome"), ("headless_shell", "headless_shell")],
    }.get(sys.platform, [])

    results: list[str] = []
    for root in _playwright_cache_dirs():
        if not root.is_dir():
            continue
        try:
            entries = sorted((e.name for e in root.iterdir() if e.is_dir()), reverse=True)
        except OSError:
            continue
        for entry in entries:
            for sub, exe in layouts:
                candidate = root / entry / sub / exe
                if candidate.is_file():
                    results.append(str(candidate))
    return results


def _candidate_paths() -> list[str]:
    home = Path.home()
    candidates: list[str] = []
    if sys.platform == "win32":
        pf = Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
        pf86 = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))
        local = Path(os.environ.get("LOCALAPPDATA", str(home / "AppData" / "Local")))
        candidates += [
            str(pf / "Google" / "Chrome" / "Application" / "chrome.exe"),
            str(pf86 / "Google" / "Chrome" / "Application" / "chrome.exe"),
            str(local / "Google" / "Chrome" / "Application" / "chrome.exe"),
            str(local / "Chromium" / "Application" / "chrome.exe"),
            str(pf / "Microsoft" / "Edge" / "Application" / "msedge.exe"),
            str(pf86 / "Microsoft" / "Edge" / "Application" / "msedge.exe"),
        ]
    elif sys.platform == "darwin":
        candidates += [
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            str(home / "Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
            "/Applications/Chromium.app/Contents/MacOS/Chromium",
            "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
        ]
    else:
        candidates += [
            "/usr/bin/google-chrome",
            "/usr/bin/google-chrome-stable",
            "/usr/bin/chromium",
            "/usr/bin/chromium-browser",
            "/snap/bin/chromium",
            "/usr/bin/microsoft-edge",
            "/usr/bin/microsoft-edge-stable",
        ]
    candidates += _find_in_playwright_cache()
    seen: set[str] = set()
    unique: list[str] = []
    for item in candidates:
        if item not in seen:
            seen.add(item)
            unique.append(item)
    return unique


def detect_browser_version(executable_path: str) -> Optional[dict[str, Any]]:
    """Detecta la versión (rápido por carpeta y, si no, por PowerShell / --version)."""
    if executable_path in _VERSION_CACHE:
        return _VERSION_CACHE[executable_path]

    result: Optional[dict[str, Any]] = None
    # Layout típico de Chrome/Edge: ...\Application\<version>\chrome.exe
    dir_name = Path(executable_path).parent.name
    result = parse_version_string(dir_name)

    if not result:
        try:
            if sys.platform == "win32":
                ps = f"(Get-Item -LiteralPath '{executable_path.replace(chr(39), chr(39) * 2)}').VersionInfo.ProductVersion"
                flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
                completed = subprocess.run(
                    ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", ps],
                    capture_output=True, text=True, timeout=8, creationflags=flags,
                )
                result = parse_version_string(completed.stdout.strip())
            else:
                completed = subprocess.run(
                    [executable_path, "--version"],
                    capture_output=True, text=True, timeout=8,
                )
                result = parse_version_string(completed.stdout.strip())
        except Exception:  # noqa: BLE001
            result = None

    _VERSION_CACHE[executable_path] = result
    return result


def find_browser(preferred_path: Optional[str] = None) -> dict[str, Any]:
    """Localiza un Chromium utilizable.

    Prioridad: ``CRAXLYNX_BROWSER_PATH`` > ``preferred_path`` > Chrome > Chromium > Edge > caché de Playwright.
    """
    explicit = os.environ.get("CRAXLYNX_BROWSER_PATH") or preferred_path
    if explicit:
        if not Path(explicit).is_file():
            raise BrowserNotFoundError(f"No se encontró el navegador indicado: {explicit}")
        version = detect_browser_version(explicit) or {"full": "131.0.0.0", "major": 131}
        return {"path": str(explicit), "version": version, "source": "explicit"}

    for candidate in _candidate_paths():
        if not Path(candidate).is_file():
            continue
        version = detect_browser_version(candidate) or {"full": "131.0.0.0", "major": 131}
        return {"path": candidate, "version": version, "source": "auto"}

    raise BrowserNotFoundError(
        "No se encontró ningún navegador Chromium (Chrome, Chromium, Edge o caché de Playwright). "
        "Instala Google Chrome o define CRAXLYNX_BROWSER_PATH con la ruta del ejecutable."
    )
