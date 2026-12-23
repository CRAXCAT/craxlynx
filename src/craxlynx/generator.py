"""Generador determinista de huellas coherentes (identidad de dispositivo).

Misma semilla + mismos parámetros => exactamente la misma huella. Cada sección usa
un flujo PRNG independiente derivado de la semilla, así que cambiar una no altera
las demás.
"""

from __future__ import annotations

import re
from typing import Any, Optional, Union
from zoneinfo import ZoneInfo

from .utils import Rng, random_seed, sha256_hex, sub_rng

OS_LIST = ("windows", "macos", "linux")


class FingerprintError(ValueError):
    """Parámetros de huella inválidos."""


# Locales soportados con zona horaria e idiomas coherentes.
# El orden de ``languages`` también define el Accept-Language.
LOCALES: dict[str, dict[str, Any]] = {
    "es-ES": {"timezone": "Europe/Madrid", "languages": ["es-ES", "es", "en"], "weight": 16},
    "es-MX": {"timezone": "America/Mexico_City", "languages": ["es-MX", "es", "en"], "weight": 11},
    "es-AR": {"timezone": "America/Argentina/Buenos_Aires", "languages": ["es-AR", "es", "en"], "weight": 5},
    "es-CO": {"timezone": "America/Bogota", "languages": ["es-CO", "es", "en"], "weight": 4},
    "es-CL": {"timezone": "America/Santiago", "languages": ["es-CL", "es", "en"], "weight": 3},
    "es-PE": {"timezone": "America/Lima", "languages": ["es-PE", "es", "en"], "weight": 3},
    "en-US": {"timezone": "America/New_York", "languages": ["en-US", "en"], "weight": 15},
    "en-GB": {"timezone": "Europe/London", "languages": ["en-GB", "en"], "weight": 6},
    "en-CA": {"timezone": "America/Toronto", "languages": ["en-CA", "en"], "weight": 3},
    "en-AU": {"timezone": "Australia/Sydney", "languages": ["en-AU", "en"], "weight": 2},
    "pt-BR": {"timezone": "America/Sao_Paulo", "languages": ["pt-BR", "pt", "en"], "weight": 8},
    "fr-FR": {"timezone": "Europe/Paris", "languages": ["fr-FR", "fr", "en"], "weight": 5},
    "de-DE": {"timezone": "Europe/Berlin", "languages": ["de-DE", "de", "en"], "weight": 5},
    "it-IT": {"timezone": "Europe/Rome", "languages": ["it-IT", "it", "en"], "weight": 3},
    "nl-NL": {"timezone": "Europe/Amsterdam", "languages": ["nl-NL", "nl", "en"], "weight": 2},
    "ru-RU": {"timezone": "Europe/Moscow", "languages": ["ru-RU", "ru", "en"], "weight": 3},
}

# Zona horaria aproximada para locales que no están en la tabla.
FALLBACK_TIMEZONES = {
    "ES": "Europe/Madrid", "MX": "America/Mexico_City", "AR": "America/Argentina/Buenos_Aires",
    "CO": "America/Bogota", "CL": "America/Santiago", "PE": "America/Lima", "US": "America/New_York",
    "CA": "America/Toronto", "GB": "Europe/London", "AU": "Australia/Sydney", "BR": "America/Sao_Paulo",
    "FR": "Europe/Paris", "DE": "Europe/Berlin", "IT": "Europe/Rome", "NL": "Europe/Amsterdam",
    "RU": "Europe/Moscow", "JP": "Asia/Tokyo", "KR": "Asia/Seoul", "IN": "Asia/Kolkata",
    "CN": "Asia/Shanghai", "PT": "Europe/Lisbon", "PL": "Europe/Warsaw", "SE": "Europe/Stockholm",
}

_GPU = {
    "win": [
        {"vendor": "Google Inc. (Intel)", "renderer": "ANGLE (Intel, Intel(R) UHD Graphics 620 Direct3D11 vs_5_0 ps_5_0, D3D11)"},
        {"vendor": "Google Inc. (Intel)", "renderer": "ANGLE (Intel, Intel(R) Iris(R) Xe Graphics (0x0000A7A0) Direct3D11 vs_5_0 ps_5_0, D3D11)"},
        {"vendor": "Google Inc. (NVIDIA)", "renderer": "ANGLE (NVIDIA, NVIDIA GeForce RTX 3060 Direct3D11 vs_5_0 ps_5_0, D3D11)"},
        {"vendor": "Google Inc. (NVIDIA)", "renderer": "ANGLE (NVIDIA, NVIDIA GeForce GTX 1650 Direct3D11 vs_5_0 ps_5_0, D3D11)"},
        {"vendor": "Google Inc. (AMD)", "renderer": "ANGLE (AMD, AMD Radeon RX 580 Direct3D11 vs_5_0 ps_5_0, D3D11)"},
        {"vendor": "Google Inc. (AMD)", "renderer": "ANGLE (AMD, AMD Radeon(TM) Graphics Direct3D11 vs_5_0 ps_5_0, D3D11)"},
    ],
    "macArm": [
        {"vendor": "Google Inc. (Apple)", "renderer": "ANGLE (Apple, ANGLE Metal Renderer: Apple M1, Unspecified Version)"},
        {"vendor": "Google Inc. (Apple)", "renderer": "ANGLE (Apple, ANGLE Metal Renderer: Apple M2, Unspecified Version)"},
        {"vendor": "Google Inc. (Apple)", "renderer": "ANGLE (Apple, ANGLE Metal Renderer: Apple M3, Unspecified Version)"},
        {"vendor": "Google Inc. (Apple)", "renderer": "ANGLE (Apple, ANGLE Metal Renderer: Apple M4, Unspecified Version)"},
    ],
    "macIntel": [
        {"vendor": "Google Inc. (Intel Inc.)", "renderer": "ANGLE (Intel Inc., Intel(R) Iris(TM) Plus Graphics 640, OpenGL 4.1)"},
        {"vendor": "Google Inc. (Intel Inc.)", "renderer": "ANGLE (Intel Inc., Intel(R) Iris(TM) Plus Graphics 655, OpenGL 4.1)"},
    ],
    "linux": [
        {"vendor": "Google Inc. (Intel)", "renderer": "ANGLE (Intel, Mesa Intel(R) UHD Graphics 620 (KBL GT2), OpenGL 4.6)"},
        {"vendor": "Google Inc. (Intel)", "renderer": "ANGLE (Intel, Mesa Intel(R) Iris(R) Xe Graphics (TGL GT2), OpenGL 4.6)"},
        {"vendor": "Google Inc. (AMD)", "renderer": "ANGLE (AMD, AMD Radeon RX 580 (POLARIS10), OpenGL 4.6)"},
        {"vendor": "Google Inc. (NVIDIA Corporation)", "renderer": "ANGLE (NVIDIA Corporation, NVIDIA GeForce GTX 1650/PCIe/SSE2, OpenGL 4.6.0)"},
    ],
}

_SCREENS = {
    "windows": [
        {"width": 1920, "height": 1080, "availHeight": 1040, "innerHeight": 949, "dpr": 1, "weight": 22},
        {"width": 1366, "height": 768, "availHeight": 728, "innerHeight": 641, "dpr": 1, "weight": 18},
        {"width": 1536, "height": 864, "availHeight": 824, "innerHeight": 737, "dpr": 1, "weight": 14},
        {"width": 1600, "height": 900, "availHeight": 860, "innerHeight": 773, "dpr": 1, "weight": 10},
        {"width": 2560, "height": 1440, "availHeight": 1400, "innerHeight": 1313, "dpr": 1, "weight": 8},
        {"width": 1280, "height": 720, "availHeight": 680, "innerHeight": 593, "dpr": 1, "weight": 6},
    ],
    "macos": [
        {"width": 1512, "height": 982, "availHeight": 945, "innerHeight": 826, "dpr": 2, "weight": 25},
        {"width": 1440, "height": 900, "availHeight": 875, "innerHeight": 789, "dpr": 2, "weight": 18},
        {"width": 1728, "height": 1117, "availHeight": 1080, "innerHeight": 994, "dpr": 2, "weight": 15},
        {"width": 1920, "height": 1080, "availHeight": 1055, "innerHeight": 957, "dpr": 1, "weight": 12},
        {"width": 2560, "height": 1440, "availHeight": 1415, "innerHeight": 1317, "dpr": 1, "weight": 8},
    ],
    "linux": [
        {"width": 1920, "height": 1080, "availHeight": 1040, "innerHeight": 953, "dpr": 1, "weight": 25},
        {"width": 1366, "height": 768, "availHeight": 728, "innerHeight": 657, "dpr": 1, "weight": 20},
        {"width": 2560, "height": 1440, "availHeight": 1400, "innerHeight": 1313, "dpr": 1, "weight": 12},
        {"width": 1600, "height": 900, "availHeight": 860, "innerHeight": 773, "dpr": 1, "weight": 12},
    ],
}

_OS_CONFIG: dict[str, dict[str, Any]] = {
    "windows": {
        "platform": "Win32",
        "uaPlatform": "Windows",
        "architecture": "x86",
        "bitness": "64",
        "platformVersions": [("15.0.0", 6), ("10.0.0", 4)],
        "buildUserAgent": lambda major: (
            f"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
            f"Chrome/{major}.0.0.0 Safari/537.36"
        ),
        "screens": _SCREENS["windows"],
        "gpus": {"x86": _GPU["win"]},
        "archOptions": [("x86", 1)],
    },
    "macos": {
        "platform": "MacIntel",
        "uaPlatform": "macOS",
        "architecture": "arm",
        "bitness": "64",
        "platformVersions": [("15.5.0", 5), ("14.7.0", 3), ("13.6.0", 2)],
        "buildUserAgent": lambda major: (
            f"Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) "
            f"Chrome/{major}.0.0.0 Safari/537.36"
        ),
        "screens": _SCREENS["macos"],
        "gpus": {"arm": _GPU["macArm"], "x86": _GPU["macIntel"]},
        "archOptions": [("arm", 7), ("x86", 3)],
    },
    "linux": {
        "platform": "Linux x86_64",
        "uaPlatform": "Linux",
        "architecture": "x86",
        "bitness": "64",
        "platformVersions": [("", 1)],
        "buildUserAgent": lambda major: (
            f"Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
            f"Chrome/{major}.0.0.0 Safari/537.36"
        ),
        "screens": _SCREENS["linux"],
        "gpus": {"x86": _GPU["linux"]},
        "archOptions": [("x86", 1)],
    },
}

_GREASE_BRANDS = (("Not/A)Brand", "8"), ("Not_A Brand", "24"), ("Not)A;Brand", "99"))
_LOCALE_RE = re.compile(r"^[A-Za-z]{2,3}(?:[-_][A-Za-z0-9]{2,8})*$")


def generate_seed() -> str:
    return random_seed(16)


def build_brands(major: int, full_version: str) -> dict[str, list[dict[str, str]]]:
    """Marcas UA-CH (Grease + Chrome + Chromium) coherentes con la versión mayor."""
    grease_brand, grease_version = _GREASE_BRANDS[major % len(_GREASE_BRANDS)]
    position = (major + 1) % 3

    brand_list = [
        {"brand": "Google Chrome", "version": str(major)},
        {"brand": "Chromium", "version": str(major)},
    ]
    brand_list.insert(position, {"brand": grease_brand, "version": grease_version})

    full_list = [
        {"brand": "Google Chrome", "version": full_version},
        {"brand": "Chromium", "version": full_version},
    ]
    full_list.insert(position, {"brand": grease_brand, "version": f"{grease_version}.0.0.0"})
    return {"brands": brand_list, "fullVersionList": full_list}


def parse_browser_version(value: Any) -> dict[str, Any]:
    if not value:
        return {"major": 131, "fullVersion": "131.0.0.0"}
    if isinstance(value, dict):
        raw = value.get("fullVersion") or value.get("full") or value.get("version") or value.get("major") or ""
    else:
        raw = str(value)
    match = re.search(r"(\d+)(?:\.(\d+))?(?:\.(\d+))?(?:\.(\d+))?", str(raw))
    if not match:
        return {"major": 131, "fullVersion": "131.0.0.0"}
    major = int(match.group(1))
    if match.group(2) is not None:
        full = f"{match.group(1)}.{match.group(2)}.{match.group(3) or '0'}.{match.group(4) or '0'}"
    else:
        full = f"{major}.0.0.0"
    return {"major": major, "fullVersion": full}


def canonical_locale(locale: Any) -> str:
    raw = str(locale).strip()
    if not _LOCALE_RE.match(raw):
        raise FingerprintError(f'Locale inválido: "{locale}"')
    parts = re.split(r"[-_]", raw)
    out = [parts[0].lower()]
    for part in parts[1:]:
        if len(part) == 4 and part.isalpha():
            out.append(part.title())
        elif len(part) == 2 and part.isalpha():
            out.append(part.upper())
        else:
            out.append(part.lower())
    return "-".join(out)


def normalize_timezone(timezone: Optional[str]) -> Optional[str]:
    if not timezone:
        return None
    try:
        ZoneInfo(str(timezone))
    except Exception as exc:  # noqa: BLE001
        raise FingerprintError(f'Zona horaria inválida: "{timezone}"') from exc
    return str(timezone)


def languages_for_locale(locale: str) -> list[str]:
    if locale in LOCALES:
        return list(LOCALES[locale]["languages"])
    base = locale.split("-")[0]
    return [locale, "en"] if base == "en" else [locale, base, "en"]


def _default_timezone_for(locale: str) -> str:
    if locale in LOCALES:
        return LOCALES[locale]["timezone"]
    parts = locale.split("-")
    region = parts[1].upper() if len(parts) > 1 else ""
    return FALLBACK_TIMEZONES.get(region, "UTC")


def generate_fingerprint(
    seed: Optional[str] = None,
    os: Optional[str] = None,
    locale: Optional[str] = None,
    timezone: Optional[str] = None,
    browser_version: Any = None,
) -> dict[str, Any]:
    """Genera una huella coherente y determinista a partir de una semilla."""
    resolved_seed = str(seed) if seed else generate_seed()

    # 1) Sistema operativo
    os_rng = sub_rng(resolved_seed, "os")
    resolved_os = os or os_rng.weighted([("windows", 65), ("macos", 22), ("linux", 13)])
    if resolved_os not in _OS_CONFIG:
        raise FingerprintError(f'Sistema operativo no soportado: "{resolved_os}" (usa {", ".join(OS_LIST)})')
    os_cfg = _OS_CONFIG[resolved_os]

    # 2) Navegador
    browser_ver = parse_browser_version(browser_version)
    major = browser_ver["major"]
    full_version = browser_ver["fullVersion"]
    user_agent = os_cfg["buildUserAgent"](major)
    brands = build_brands(major, full_version)

    # 3) Arquitectura + plataforma UA-CH
    arch_rng = sub_rng(resolved_seed, "arch")
    resolved_arch = arch_rng.weighted(os_cfg["archOptions"])
    architecture = resolved_arch if resolved_os == "macos" else os_cfg["architecture"]
    platform_version = arch_rng.weighted(os_cfg["platformVersions"])

    # 4) Pantalla
    screen_rng = sub_rng(resolved_seed, "screen")
    scr = screen_rng.weighted([(s, s["weight"]) for s in os_cfg["screens"]])
    screen = {
        "width": scr["width"],
        "height": scr["height"],
        "availWidth": scr["width"],
        "availHeight": scr["availHeight"],
        "availTop": 0,
        "availLeft": 0,
        "colorDepth": 24,
        "pixelDepth": 24,
        "deviceScaleFactor": scr["dpr"],
        "innerWidth": scr["width"],
        "innerHeight": scr["innerHeight"],
        "outerWidth": scr["width"],
        "outerHeight": scr["availHeight"],
    }

    # 5) Locale, idiomas y zona horaria
    locale_rng = sub_rng(resolved_seed, "locale")
    resolved_locale = str(locale) if locale else locale_rng.weighted(
        [(code, cfg["weight"]) for code, cfg in LOCALES.items()]
    )
    resolved_locale = canonical_locale(resolved_locale)
    languages = languages_for_locale(resolved_locale)
    resolved_timezone = normalize_timezone(timezone) or _default_timezone_for(resolved_locale)

    # 6) Hardware
    hw_rng = sub_rng(resolved_seed, "hardware")
    hardware_concurrency = hw_rng.weighted([(4, 1), (6, 2), (8, 5), (12, 3), (16, 2)])
    device_memory = hw_rng.weighted([(8, 8), (4, 2)])
    media_counts = hw_rng.weighted([
        ({"audioinput": 1, "audiooutput": 1, "videoinput": 1}, 6),
        ({"audioinput": 1, "audiooutput": 1, "videoinput": 0}, 3),
        ({"audioinput": 0, "audiooutput": 1, "videoinput": 0}, 1),
    ])
    media_devices = []
    group_id = sha256_hex(resolved_seed, "device-group")[:32]
    for kind in ("audioinput", "audiooutput", "videoinput"):
        for index in range(media_counts[kind]):
            media_devices.append({
                "kind": kind,
                "deviceId": sha256_hex(resolved_seed, "device", kind, index)[:48],
                "groupId": group_id,
                "label": "",
            })

    # 7) GPU / WebGL
    gpu_rng = sub_rng(resolved_seed, "gpu")
    gpu = gpu_rng.pick(os_cfg["gpus"][architecture])

    # 8) Ruido determinista de canvas y audio
    noise_rng = sub_rng(resolved_seed, "noise")
    canvas_seed = int(noise_rng.next() * 0xFFFFFFFF) & 0xFFFFFFFF
    audio_seed = int(noise_rng.next() * 0xFFFFFFFF) & 0xFFFFFFFF

    return {
        "version": 1,
        "seed": resolved_seed,
        "os": resolved_os,
        "browser": {"name": "Google Chrome", "major": major, "fullVersion": full_version},
        "userAgent": user_agent,
        "platform": os_cfg["platform"],
        "uaCH": {
            "brands": brands["brands"],
            "fullVersionList": brands["fullVersionList"],
            "platform": os_cfg["uaPlatform"],
            "platformVersion": platform_version,
            "architecture": architecture,
            "bitness": os_cfg["bitness"],
            "model": "",
            "mobile": False,
            "wow64": False,
        },
        "locale": resolved_locale,
        "languages": languages,
        "timezone": resolved_timezone,
        "hardwareConcurrency": hardware_concurrency,
        "deviceMemory": device_memory,
        "screen": screen,
        "webgl": {"vendor": gpu["vendor"], "renderer": gpu["renderer"]},
        "canvas": {"enabled": True, "seed": canvas_seed},
        "audio": {"enabled": True, "seed": audio_seed, "amplitude": 0.00001},
        "media": {"devices": media_devices},
        "doNotTrack": None,
        "geolocation": None,
    }


def summarize_fingerprint(fp: dict[str, Any]) -> dict[str, str]:
    """Resumen legible de una huella (para consola y UI)."""
    sc = fp["screen"]
    ua_ch = fp["uaCH"]
    ua_ch_text = f"{ua_ch['platform']} {ua_ch['platformVersion']}".strip() + f" · {ua_ch['architecture']}/{ua_ch['bitness']}"
    return {
        "os": fp["os"],
        "browser": f"Chrome {fp['browser']['major']} ({fp['browser']['fullVersion']})",
        "userAgent": fp["userAgent"],
        "platform": fp["platform"],
        "uaCH": ua_ch_text,
        "locale": fp["locale"],
        "languages": ", ".join(fp["languages"]),
        "timezone": fp["timezone"],
        "hardware": f"{fp['hardwareConcurrency']} hilos · {fp['deviceMemory']} GB RAM",
        "screen": f"{sc['width']}x{sc['height']} @{sc['deviceScaleFactor']}x · viewport {sc['innerWidth']}x{sc['innerHeight']}",
        "webgl": fp["webgl"]["renderer"],
        "canvasSeed": str(fp["canvas"]["seed"]),
        "audioSeed": str(fp["audio"]["seed"]),
    }
