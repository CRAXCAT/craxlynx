"""Lógica común de las APIs Python (síncrona y asíncrona)."""

from __future__ import annotations

import secrets
import shutil
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from .find_browser import find_browser
from .launcher import sync_fingerprint_version
from .store import create_profile, get_profile

_OS_ALIASES = {
    "win": "windows",
    "windows": "windows",
    "mac": "macos",
    "macos": "macos",
    "darwin": "macos",
    "osx": "macos",
    "linux": "linux",
}


def normalize_os(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    key = str(value).strip().lower()
    if key in ("", "random", "any"):
        return None
    if key not in _OS_ALIASES:
        raise ValueError(f"Sistema operativo no soportado: {value!r} (usa 'windows', 'macos' o 'linux').")
    return _OS_ALIASES[key]


@dataclass
class SessionPrep:
    profile: dict
    fingerprint: dict
    browser: dict
    data_root: Optional[str]
    cleanup_dir: Optional[str]
    ephemeral: bool


def prepare_session(
    profile: Optional[str] = None,
    *,
    os: Optional[str] = None,
    locale: Optional[str] = None,
    timezone: Optional[str] = None,
    proxy: Any = None,
    seed: Optional[str] = None,
    name: Optional[str] = None,
    persist: bool = False,
    executable_path: Optional[str] = None,
) -> SessionPrep:
    """Resuelve el perfil a usar: uno existente (``profile``) o uno nuevo (efímero o persistente)."""
    if profile:
        existing = get_profile(profile)
        browser = find_browser(executable_path or (existing.get("browser") or {}).get("executablePath"))
        fingerprint = sync_fingerprint_version(existing, browser["version"])
        return SessionPrep(existing, fingerprint, browser, None, None, False)

    cleanup_dir: Optional[str] = None
    data_root: Optional[str] = None
    if not persist:
        # Antes de crear el perfil efímero, limpia restos de ejecuciones anteriores
        # que murieron sin cerrar (p. ej. terminal cerrada a la fuerza).
        cleanup_stale_ephemeral()
        cleanup_dir = tempfile.mkdtemp(prefix="craxlynx-py-")
        data_root = cleanup_dir

    try:
        browser = find_browser(executable_path)
        created = create_profile(
            name or f"py-{secrets.token_hex(3)}",
            os=os,
            locale=locale,
            timezone=timezone,
            proxy=proxy,
            seed=seed,
            browser_version=browser["version"]["full"],
            data_root=data_root,
        )
    except Exception:
        if cleanup_dir:
            shutil.rmtree(cleanup_dir, ignore_errors=True)
        raise

    return SessionPrep(created, created["fingerprint"], browser, data_root, cleanup_dir, cleanup_dir is not None)


def cleanup_stale_ephemeral(temp_root: Optional[str] = None, max_age_hours: float = 24.0) -> None:
    """Borra directorios temporales de perfiles efímeros abandonados hace más de ``max_age_hours``.

    Los perfiles efímeros viven en ``<temp>/craxlynx-py-*`` y se borran al cerrar el bloque
    ``with``. Si el proceso muere de golpe (matar terminal, apagar el equipo…) pueden quedar
    restos; esta limpieza oportunista los elimina en la siguiente ejecución.
    """
    root = Path(temp_root) if temp_root else Path(tempfile.gettempdir())
    cutoff = time.time() - max_age_hours * 3600
    try:
        entries = list(root.glob("craxlynx-py-*"))
    except OSError:
        return
    for entry in entries:
        try:
            if entry.is_dir() and entry.stat().st_mtime < cutoff:
                shutil.rmtree(entry, ignore_errors=True)
        except OSError:
            pass


def cleanup_dir(path: Optional[str], attempts: int = 10, delay: float = 0.3) -> None:
    """Borra un directorio temporal (con reintentos: en Windows Chrome tarda en soltar archivos)."""
    if not path:
        return
    for _ in range(attempts):
        try:
            shutil.rmtree(path)
            return
        except FileNotFoundError:
            return
        except OSError:
            time.sleep(delay)
    shutil.rmtree(path, ignore_errors=True)
