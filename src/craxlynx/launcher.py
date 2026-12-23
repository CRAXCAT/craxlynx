"""Lanzamiento de perfiles con Playwright (síncrono) y utilidades compartidas con la API asíncrona."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Optional, Sequence

from playwright.sync_api import sync_playwright

from .find_browser import BrowserNotFoundError, find_browser
from .generator import generate_fingerprint
from .proxy import to_playwright_proxy
from .stealth import build_stealth_source
from .store import DataRoot, ProfileError, get_profile, get_user_data_dir, save_profile


class LaunchError(RuntimeError):
    """El navegador no pudo iniciarse."""


def sync_fingerprint_version(profile: dict, browser_version: Optional[dict], data_root: DataRoot = None) -> dict:
    """Si Chrome se actualizó, regenera la huella con la nueva versión (misma semilla => resto igual)."""
    fp = profile["fingerprint"]
    if not browser_version or not browser_version.get("major"):
        return fp
    full_version = browser_version.get("fullVersion") or browser_version.get("full")
    if fp["browser"].get("major") == browser_version["major"] and fp["browser"].get("fullVersion") == full_version:
        return fp

    regenerated = generate_fingerprint(
        seed=profile.get("seed") or fp["seed"],
        os=fp["os"],
        locale=fp["locale"],
        timezone=fp["timezone"],
        browser_version={"major": browser_version["major"], "fullVersion": full_version},
    )
    if fp.get("geolocation") is not None:
        regenerated["geolocation"] = fp["geolocation"]
    if fp.get("doNotTrack") is not None:
        regenerated["doNotTrack"] = fp["doNotTrack"]

    profile["fingerprint"] = regenerated
    profile["browser"] = dict(regenerated["browser"])
    try:
        save_profile(profile, data_root)
    except Exception:  # noqa: BLE001
        pass
    return regenerated


def build_launch_args(profile: dict, fp: dict, extra_args: Optional[Sequence[str]] = None) -> list[str]:
    # NO se usa --disable-blink-features=AutomationControlled ni --no-sandbox: Chrome de marca
    # muestra un infobar de "marca no admitida". navigator.webdriver se neutraliza en el init script
    # y el sandbox nativo se mantiene con chromium_sandbox=True.
    args = [
        f"--lang={fp['locale']}",
        f"--window-size={fp['screen']['width']},{fp['screen']['height']}",
        "--no-first-run",
        "--no-default-browser-check",
        "--hide-crash-restore-bubble",
        "--disable-search-engine-choice-screen",
    ]
    if profile.get("proxy"):
        args.append("--force-webrtc-ip-handling-policy=disable_non_proxied_udp")

    custom = list((profile.get("launch") or {}).get("extraArgs") or []) + list(extra_args or [])
    for arg in custom:
        if isinstance(arg, str) and arg and arg not in args:
            args.append(arg)
    return args


def build_launch_options(
    profile: dict,
    browser: dict,
    *,
    headless: bool = False,
    extra_args: Optional[Sequence[str]] = None,
    timeout_ms: int = 45000,
    slow_mo: Optional[float] = None,
    record_video_dir: Optional[str] = None,
) -> dict[str, Any]:
    """Opciones para ``launch_persistent_context`` (sirven igual en la API sync y async)."""
    fp = profile["fingerprint"]
    options: dict[str, Any] = {
        "executable_path": browser["path"],
        "headless": bool(headless),
        "args": build_launch_args(profile, fp, extra_args),
        "user_agent": fp["userAgent"],
        "locale": fp["locale"],
        "timezone_id": fp["timezone"],
        "viewport": {"width": fp["screen"]["innerWidth"], "height": fp["screen"]["innerHeight"]},
        "screen": {"width": fp["screen"]["width"], "height": fp["screen"]["height"]},
        "device_scale_factor": fp["screen"]["deviceScaleFactor"],
        "is_mobile": False,
        "has_touch": False,
        "color_scheme": "light",
        "accept_downloads": True,
        # Playwright añade --no-sandbox por defecto; con Chrome de marca eso muestra un infobar.
        "chromium_sandbox": os.environ.get("CRAXLYNX_NO_SANDBOX") != "1",
        "timeout": timeout_ms,
    }
    if profile.get("proxy"):
        options["proxy"] = to_playwright_proxy(profile["proxy"])
    geo = fp.get("geolocation")
    if geo:
        options["geolocation"] = {
            "latitude": geo["latitude"],
            "longitude": geo["longitude"],
            "accuracy": geo.get("accuracy", 25),
        }
        options["permissions"] = ["geolocation"]
    if slow_mo:
        options["slow_mo"] = slow_mo
    if record_video_dir:
        options["record_video_dir"] = record_video_dir
    return options


def cdp_override_params(fp: dict) -> dict[str, Any]:
    """Parámetros de ``Network.setUserAgentOverride`` a partir de la huella del perfil."""
    ua_ch = fp.get("uaCH") or {}
    return {
        "userAgent": fp.get("userAgent", ""),
        "acceptLanguage": ",".join(fp.get("languages") or []),
        "platform": fp.get("platform", ""),
        "userAgentMetadata": {
            "brands": list(ua_ch.get("brands") or []),
            "fullVersionList": list(ua_ch.get("fullVersionList") or []),
            "platform": ua_ch.get("platform", ""),
            "platformVersion": ua_ch.get("platformVersion", ""),
            "architecture": ua_ch.get("architecture", ""),
            "model": ua_ch.get("model", ""),
            "mobile": bool(ua_ch.get("mobile", False)),
            "bitness": ua_ch.get("bitness", "64"),
            "wow64": bool(ua_ch.get("wow64", False)),
        },
    }


class LaunchedProfile:
    """Resultado de ``launch_profile``: contexto persistente de Playwright + metadatos."""

    def __init__(self, pw: Any, context: Any, page: Any, profile: dict, fingerprint: dict, browser: dict) -> None:
        self._pw = pw
        self.context = context
        self.page = page
        self.profile = profile
        self.fingerprint = fingerprint
        self.browser = browser
        self._cdp_sessions: dict[Any, Any] = {}
        self._closed = False

    def attach_page(self, page: Any) -> None:
        """Aplica el override CDP de UA/Client Hints a una página (idempotente)."""
        if page in self._cdp_sessions:
            return
        try:
            cdp = self.context.new_cdp_session(page)
            cdp.send("Network.setUserAgentOverride", cdp_override_params(self.fingerprint))
            self._cdp_sessions[page] = cdp
        except Exception:  # noqa: BLE001
            # La página pudo cerrarse antes de adjuntar CDP.
            pass

    @property
    def pages(self) -> list:
        return list(self.context.pages)

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            self.context.close()
        except Exception:  # noqa: BLE001
            pass
        try:
            self._pw.stop()
        except Exception:  # noqa: BLE001
            pass


def launch_profile(
    profile_ref: Any,
    *,
    headless: bool = False,
    executable_path: Optional[str] = None,
    extra_args: Optional[Sequence[str]] = None,
    url: Optional[str] = None,
    timeout: int = 45000,
    slow_mo: Optional[float] = None,
    record_video_dir: Optional[str] = None,
    data_root: DataRoot = None,
) -> LaunchedProfile:
    """Lanza un perfil con Playwright y le aplica la huella (CDP + init script).

    ``profile_ref`` puede ser un id/nombre de perfil o el propio dict del perfil.
    """
    if isinstance(profile_ref, dict):
        profile = profile_ref
    else:
        profile = get_profile(profile_ref, data_root)

    browser = find_browser(executable_path or (profile.get("browser") or {}).get("executablePath"))
    fp = sync_fingerprint_version(profile, browser["version"], data_root)

    user_data_dir = Path(get_user_data_dir(profile, data_root))
    user_data_dir.mkdir(parents=True, exist_ok=True)

    options = build_launch_options(
        profile,
        browser,
        headless=headless,
        extra_args=extra_args,
        timeout_ms=timeout,
        slow_mo=slow_mo,
        record_video_dir=record_video_dir,
    )

    pw = sync_playwright().start()
    try:
        context = pw.chromium.launch_persistent_context(str(user_data_dir), **options)
    except Exception as exc:  # noqa: BLE001
        try:
            pw.stop()
        except Exception:  # noqa: BLE001
            pass
        detail = str(exc).splitlines()[0] if str(exc) else str(exc)
        raise LaunchError(f"No se pudo lanzar el navegador: {detail}") from exc

    # Parches JS en cada frame, antes de cualquier script de la página.
    source = build_stealth_source(fp)
    context.add_init_script(script=source)

    pages = list(context.pages)
    first_page = pages[0] if pages else None
    handle = LaunchedProfile(pw, context, first_page, profile, fp, browser)

    # Páginas nuevas (pestañas, popups): aplicar CDP cuanto antes.
    context.on("page", handle.attach_page)

    for existing in pages:
        handle.attach_page(existing)
        # La página inicial (about:blank) ya está cargada: aplicar también los parches JS.
        try:
            existing.evaluate(source)
        except Exception:  # noqa: BLE001
            pass

    if first_page is None:
        first_page = context.new_page()
        handle.page = first_page
        handle.attach_page(first_page)

    if url:
        first_page.goto(url, wait_until="domcontentloaded", timeout=timeout)

    return handle
