"""Rutas, puertos y variables de entorno de CraxLynx."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

APP_NAME = "CraxLynx"
VERSION = "0.4.0"
ROOT_DIR = Path(__file__).resolve().parents[2]
PACKAGE_DIR = Path(__file__).resolve().parent
STATIC_DIR = PACKAGE_DIR / "server" / "static"

DEFAULT_DASHBOARD_PORT = 4310
DASHBOARD_HOST = "127.0.0.1"


def _is_repo_checkout() -> bool:
    return (ROOT_DIR / "pyproject.toml").is_file() and (ROOT_DIR / "site").is_dir()


def data_dir(data_root: Optional[os.PathLike | str] = None) -> Path:
    """Directorio de datos (perfiles y user-data).

    - ``data_root`` explícito tiene prioridad (lo usa la API para perfiles efímeros).
    - Variable de entorno ``CRAXLYNX_DATA_DIR``.
    - Ejecutando desde el repositorio: ``<repo>/data``.
    - Instalado como paquete: ``~/.craxlynx``.
    """
    if data_root is not None:
        return Path(data_root).expanduser().resolve()
    env = os.environ.get("CRAXLYNX_DATA_DIR")
    if env:
        return Path(env).expanduser().resolve()
    if _is_repo_checkout():
        return ROOT_DIR / "data"
    return Path.home() / ".craxlynx"


def profiles_dir(data_root: Optional[os.PathLike | str] = None) -> Path:
    return data_dir(data_root) / "profiles"


def dashboard_port() -> int:
    raw = os.environ.get("CRAXLYNX_PORT")
    try:
        port = int(raw) if raw else DEFAULT_DASHBOARD_PORT
    except ValueError:
        return DEFAULT_DASHBOARD_PORT
    return port if 0 < port < 65536 else DEFAULT_DASHBOARD_PORT
