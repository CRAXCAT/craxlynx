"""Almacén de perfiles: CRUD sobre ``<data>/profiles/<id>/profile.json`` y su user-data."""

from __future__ import annotations

import json
import os
import re
import shutil
from pathlib import Path
from typing import Any, Optional, Union

from .config import data_dir
from .find_browser import BrowserNotFoundError, find_browser
from .generator import OS_LIST, FingerprintError, generate_fingerprint, generate_seed
from .proxy import ProxyError, mask_proxy, parse_proxy
from .utils import iso_now, random_id

DataRoot = Optional[Union[str, os.PathLike]]


class ProfileError(ValueError):
    """Error de validación o de acceso relacionado con un perfil."""


def _profiles_dir(data_root: DataRoot = None) -> Path:
    return data_dir(data_root) / "profiles"


def _profile_dir(profile_id: str, data_root: DataRoot = None) -> Path:
    return _profiles_dir(data_root) / profile_id


def get_user_data_dir(profile: dict, data_root: DataRoot = None) -> str:
    return str(_profile_dir(profile["id"], data_root) / "user-data")


def _profile_file(profile_id: str, data_root: DataRoot = None) -> Path:
    return _profile_dir(profile_id, data_root) / "profile.json"


def _write_json_atomic(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def _normalize_name(name: Any) -> str:
    clean = re.sub(r"\s+", " ", str(name if name is not None else "").strip())
    if not clean:
        raise ProfileError("El nombre del perfil es obligatorio.")
    if len(clean) > 60:
        raise ProfileError("El nombre no puede superar 60 caracteres.")
    if re.search(r'[\\/:*?"<>|]', clean):
        raise ProfileError("El nombre contiene caracteres no permitidos.")
    return clean


def list_profiles(data_root: DataRoot = None) -> list[dict]:
    root = _profiles_dir(data_root)
    if not root.is_dir():
        return []
    profiles: list[dict] = []
    for entry in root.iterdir():
        if not entry.is_dir():
            continue
        file = entry / "profile.json"
        try:
            profile = json.loads(file.read_text(encoding="utf-8"))
            if isinstance(profile, dict) and profile.get("id") and profile.get("fingerprint"):
                profiles.append(profile)
        except Exception:  # noqa: BLE001
            # Perfil corrupto o en creación: se ignora.
            continue
    profiles.sort(key=lambda p: str(p.get("createdAt", "")))
    return profiles


def get_profile(ref: Any, data_root: DataRoot = None) -> dict:
    """Resuelve un perfil por id, nombre (sin distinguir mayúsculas) o prefijo de id."""
    query = str(ref if ref is not None else "").strip()
    if not query:
        raise ProfileError("Indica el id o nombre del perfil.")
    profiles = list_profiles(data_root)

    for profile in profiles:
        if profile.get("id") == query:
            return profile

    lower = query.lower()
    by_name = [p for p in profiles if str(p.get("name", "")).lower() == lower]
    if len(by_name) == 1:
        return by_name[0]

    by_prefix = [p for p in profiles if str(p.get("id", "")).startswith(query)]
    if len(by_prefix) == 1:
        return by_prefix[0]
    if len(by_prefix) > 1:
        raise ProfileError(
            f'El prefijo "{query}" coincide con varios perfiles: {", ".join(p["id"] for p in by_prefix)}'
        )
    raise ProfileError(f'No existe ningún perfil que coincida con "{query}".')


def save_profile(profile: dict, data_root: DataRoot = None) -> dict:
    profile["updatedAt"] = iso_now()
    _write_json_atomic(_profile_file(profile["id"], data_root), profile)
    return profile


def create_profile(
    name: Any,
    os: Optional[str] = None,
    locale: Optional[str] = None,
    timezone: Optional[str] = None,
    proxy: Any = None,
    seed: Optional[str] = None,
    notes: Optional[str] = None,
    browser_version: Any = None,
    data_root: DataRoot = None,
) -> dict:
    clean_name = _normalize_name(name)
    existing = list_profiles(data_root)
    if any(str(p.get("name", "")).lower() == clean_name.lower() for p in existing):
        raise ProfileError(f'Ya existe un perfil llamado "{clean_name}".')

    if os is not None and os not in OS_LIST:
        raise ProfileError(f'Sistema operativo no soportado: "{os}" (usa {", ".join(OS_LIST)}).')

    try:
        parsed_proxy = parse_proxy(proxy)
    except ProxyError as exc:
        raise ProfileError(str(exc)) from exc

    resolved_seed = str(seed).strip() if seed else generate_seed()
    if not resolved_seed or len(resolved_seed) > 128:
        raise ProfileError("La semilla debe tener entre 1 y 128 caracteres.")

    # Si no se indica versión, se usa la del navegador instalado para que UA y motor encajen.
    if not browser_version:
        try:
            browser_version = find_browser()["version"]["full"]
        except BrowserNotFoundError:
            browser_version = None

    try:
        fingerprint = generate_fingerprint(
            seed=resolved_seed,
            os=os,
            locale=locale or None,
            timezone=timezone or None,
            browser_version=browser_version,
        )
    except FingerprintError as exc:
        raise ProfileError(str(exc)) from exc

    profile_id = random_id("p", 4)
    while any(p.get("id") == profile_id for p in existing):
        profile_id = random_id("p", 4)

    now = iso_now()
    profile = {
        "schemaVersion": 1,
        "id": profile_id,
        "name": clean_name,
        "notes": str(notes if notes is not None else "")[:500],
        "createdAt": now,
        "updatedAt": now,
        "seed": resolved_seed,
        "proxy": parsed_proxy,
        "browser": dict(fingerprint["browser"]),
        "launch": {"extraArgs": []},
        "fingerprint": fingerprint,
    }

    Path(get_user_data_dir(profile, data_root)).mkdir(parents=True, exist_ok=True)
    save_profile(profile, data_root)
    return profile


def update_profile(ref: Any, patch: Optional[dict] = None, data_root: DataRoot = None) -> dict:
    """patch: name / notes / proxy (``None`` o ``""`` elimina el proxy; ausente no cambia)."""
    patch = patch or {}
    profile = get_profile(ref, data_root)

    if "name" in patch:
        name = _normalize_name(patch["name"])
        clash = any(
            p.get("id") != profile["id"] and str(p.get("name", "")).lower() == name.lower()
            for p in list_profiles(data_root)
        )
        if clash:
            raise ProfileError(f'Ya existe un perfil llamado "{name}".')
        profile["name"] = name

    if "notes" in patch:
        profile["notes"] = str(patch["notes"] if patch["notes"] is not None else "")[:500]

    if "proxy" in patch:
        try:
            profile["proxy"] = parse_proxy(patch["proxy"])
        except ProxyError as exc:
            raise ProfileError(str(exc)) from exc

    return save_profile(profile, data_root)


def delete_profile(ref: Any, data_root: DataRoot = None) -> dict:
    profile = get_profile(ref, data_root)
    try:
        shutil.rmtree(_profile_dir(profile["id"], data_root))
    except FileNotFoundError:
        pass
    except OSError as exc:
        raise ProfileError(f"No se pudo borrar el perfil (¿está el navegador abierto?): {exc}") from exc
    return profile


def public_profile(profile: dict) -> dict:
    """Datos del perfil sin la contraseña del proxy, para la API/UI."""
    fp = profile["fingerprint"]
    proxy = profile.get("proxy")
    return {
        "id": profile["id"],
        "name": profile["name"],
        "notes": profile.get("notes", "") or "",
        "createdAt": profile["createdAt"],
        "updatedAt": profile["updatedAt"],
        "seed": profile["seed"],
        "browser": profile["browser"],
        "proxy": (
            {"server": proxy["server"], "hasAuth": bool(proxy.get("username")), "masked": mask_proxy(proxy)}
            if proxy else None
        ),
        "fingerprint": fp,
    }
