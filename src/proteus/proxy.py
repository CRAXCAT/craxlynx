"""Parseo, validación y enmascarado de proxies."""

from __future__ import annotations

import re
from typing import Any, Optional
from urllib.parse import quote, unquote, urlsplit

SUPPORTED_PROTOCOLS = ("http", "https", "socks5", "socks4")
_SCHEME_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*://")


class ProxyError(ValueError):
    """Proxy mal formado o con protocolo no soportado."""


def proxy_to_url(value: Any) -> Optional[str]:
    """Convierte un proxy URL o un dict estilo Playwright en una URL con credenciales."""
    if value is None:
        return None
    if isinstance(value, str):
        text = value.strip()
        return text or None
    if isinstance(value, dict):
        server = str(value.get("server") or "").strip()
        if not server:
            raise ProxyError("El proxy debe incluir 'server'.")
        if not _SCHEME_RE.match(server):
            server = f"http://{server}"
        username = value.get("username")
        password = value.get("password")
        if username:
            scheme, rest = server.split("://", 1)
            auth = quote(str(username), safe="-_.!~*'()")
            if password:
                auth += ":" + quote(str(password), safe="-_.!~*'()")
            server = f"{scheme}://{auth}@{rest}"
        return server
    raise ProxyError("proxy debe ser una cadena URL o un dict con 'server', 'username' y 'password'.")


def parse_proxy(value: Any) -> Optional[dict]:
    """Acepta 'http://user:pass@host:port', 'socks5://host:1080', 'host:port' o un dict estilo Playwright.

    Devuelve ``{"server": "esquema://host:puerto", "username"?: ..., "password"?: ...}`` o ``None``.
    """
    url = proxy_to_url(value)
    if not url:
        return None

    candidate = url if _SCHEME_RE.match(url) else f"http://{url}"
    try:
        parts = urlsplit(candidate)
    except ValueError as exc:
        raise ProxyError(f'Proxy inválido: "{value}"') from exc

    scheme = parts.scheme.lower()
    if scheme not in SUPPORTED_PROTOCOLS:
        raise ProxyError(
            f"Protocolo de proxy no soportado: {scheme} (usa http, https, socks5 o socks4)"
        )
    host = parts.hostname
    if not host:
        raise ProxyError(f'Proxy inválido (falta el host): "{value}"')
    try:
        port = parts.port
    except ValueError as exc:
        raise ProxyError(f'Proxy inválido (puerto no válido): "{value}"') from exc
    if not port:
        raise ProxyError(f'Proxy inválido (falta el puerto): "{value}"')

    host_part = f"[{host}]" if ":" in host else host
    proxy: dict = {"server": f"{scheme}://{host_part}:{port}"}
    if parts.username:
        proxy["username"] = unquote(parts.username)
    if parts.password:
        proxy["password"] = unquote(parts.password)
    return proxy


def mask_proxy(proxy: Optional[dict]) -> Optional[str]:
    """Versión apta para mostrar (oculta la contraseña)."""
    if not proxy:
        return None
    protocol, rest = proxy["server"].split("://", 1)
    auth = ""
    if proxy.get("username"):
        auth = quote(str(proxy["username"]), safe="-_.!~*'()")
        if proxy.get("password"):
            auth += ":••••"
        auth += "@"
    return f"{protocol}://{auth}{rest}"


def to_playwright_proxy(proxy: Optional[dict]) -> Optional[dict]:
    if not proxy:
        return None
    out = {"server": proxy["server"]}
    if proxy.get("username"):
        out["username"] = proxy["username"]
    if proxy.get("password"):
        out["password"] = proxy["password"]
    return out
