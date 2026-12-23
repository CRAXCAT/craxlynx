"""Dashboard local de CraxLynx: API HTTP + UI estática + laboratorio (/lab). Solo escucha en localhost."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Optional
from urllib.parse import parse_qs, quote, unquote, urlsplit

from ..config import APP_NAME, DASHBOARD_HOST, ROOT_DIR, STATIC_DIR, dashboard_port, data_dir
from ..find_browser import BrowserNotFoundError, find_browser
from ..generator import LOCALES, OS_LIST
from ..store import (
    ProfileError,
    create_profile,
    delete_profile,
    get_profile,
    list_profiles,
    public_profile,
    update_profile,
)

MIME = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
}
_SAFE_STATIC = re.compile(r"^[\w.-]+$")
_MAX_BODY = 64 * 1024


class HttpError(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.message = message


def _safe_json_for_html(value: Any) -> str:
    return (
        json.dumps(value, ensure_ascii=False)
        .replace("<", "\\u003c")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def _render_lab(profile: Optional[dict], request_headers: dict) -> str:
    html = (STATIC_DIR / "lab.html").read_text(encoding="utf-8")
    payload = (
        {"id": profile["id"], "name": profile["name"], "fingerprint": profile["fingerprint"]}
        if profile else None
    )
    html = html.replace("/*__EXPECTED__*/null", _safe_json_for_html(payload))
    html = html.replace("/*__NAV_HEADERS__*/null", _safe_json_for_html(request_headers or {}))
    return html


def _browser_status() -> dict:
    try:
        browser = find_browser()
        return {"found": True, "path": browser["path"], "version": browser["version"], "source": browser["source"]}
    except BrowserNotFoundError as exc:
        return {"found": False, "error": str(exc)}


def _launch_detached(profile_id: str, url: str, headless: bool) -> None:
    """Lanza `python -m craxlynx launch <id> --url=...` en un proceso independiente."""
    command = [sys.executable, "-m", "craxlynx", "launch", profile_id, f"--url={url}"]
    if headless:
        command.append("--headless")

    env = dict(os.environ)
    src_dir = str(ROOT_DIR / "src")
    current = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = f"{src_dir}{os.pathsep}{current}" if current else src_dir

    kwargs: dict[str, Any] = {}
    if os.name == "nt":
        kwargs["creationflags"] = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        kwargs["close_fds"] = True
    else:
        kwargs["start_new_session"] = True
    subprocess.Popen(
        command,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        env=env,
        **kwargs,
    )


class _DashboardServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    dashboard: "Dashboard"

    def handle_error(self, request: Any, client_address: Any) -> None:
        # Los navegadores cierran conexiones keep-alive de golpe (ConnectionResetError,
        # BrokenPipeError…). No son errores del servidor: se silencian salvo CRAXLYNX_DEBUG.
        exc = sys.exc_info()[1]
        if isinstance(exc, (ConnectionError, TimeoutError)):
            return
        if os.environ.get("CRAXLYNX_DEBUG"):
            super().handle_error(request, client_address)


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "CraxLynx"

    # ------------------------------------------------------------------ salida
    def _send_json(self, status: int, payload: Any) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("content-type", "application/json; charset=utf-8")
        self.send_header("cache-control", "no-store")
        self.send_header("x-content-type-options", "nosniff")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_bytes(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("content-type", content_type)
        self.send_header("cache-control", "no-store")
        self.send_header("x-content-type-options", "nosniff")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_file(self, path: Path) -> None:
        if not path.is_file():
            raise HttpError(404, "No encontrado")
        content_type = MIME.get(path.suffix.lower(), "application/octet-stream")
        self._send_bytes(200, path.read_bytes(), content_type)

    def _read_json_body(self) -> dict:
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            raise HttpError(400, "Content-Length inválido.") from None
        if length < 0 or length > _MAX_BODY:
            raise HttpError(413, "Cuerpo de la petición demasiado grande.")
        if length == 0:
            return {}
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
        except Exception:
            raise HttpError(400, "JSON inválido.") from None
        if not isinstance(data, dict):
            raise HttpError(400, "JSON inválido.")
        return data

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        # Silencia el log por defecto (el servidor es local); actívalo con CRAXLYNX_DEBUG=1.
        if os.environ.get("CRAXLYNX_DEBUG"):
            super().log_message(format, *args)

    # ------------------------------------------------------------------ método
    def do_GET(self) -> None:  # noqa: N802
        self._handle("GET")

    def do_POST(self) -> None:  # noqa: N802
        self._handle("POST")

    def do_PATCH(self) -> None:  # noqa: N802
        self._handle("PATCH")

    def do_DELETE(self) -> None:  # noqa: N802
        self._handle("DELETE")

    def _handle(self, method: str) -> None:
        try:
            self._route(method)
        except HttpError as exc:
            self._send_json(exc.status, {"error": exc.message})
        except ProfileError as exc:
            self._send_json(400, {"error": str(exc)})
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as exc:  # noqa: BLE001
            try:
                self._send_json(500, {"error": str(exc) or "Error interno del servidor."})
            except Exception:  # noqa: BLE001
                pass

    # ------------------------------------------------------------------ rutas
    def _route(self, method: str) -> None:
        dashboard: "Dashboard" = self.server.dashboard  # type: ignore[attr-defined]
        parsed = urlsplit(self.path)
        pathname = unquote(parsed.path)
        query = parse_qs(parsed.query)
        headers_lower = {k.lower(): v for k, v in self.headers.items()}

        # ---------------------------------------------------------- estáticos
        if method == "GET" and pathname == "/":
            return self._send_file(STATIC_DIR / "index.html")

        if method == "GET" and pathname.startswith("/static/"):
            name = Path(pathname).name
            if not _SAFE_STATIC.match(name):
                raise HttpError(400, "Ruta inválida")
            return self._send_file(STATIC_DIR / name)

        if method == "GET" and pathname == "/lab":
            ref = (query.get("profile") or [None])[0]
            profile = None
            if ref:
                try:
                    profile = get_profile(ref)
                except ProfileError:
                    profile = None
            html = _render_lab(profile, headers_lower)
            return self._send_bytes(200, html.encode("utf-8"), "text/html; charset=utf-8")

        # -------------------------------------------------------------- API
        if method == "GET" and pathname == "/api/echo":
            return self._send_json(200, {"headers": headers_lower, "remoteAddress": self.client_address[0]})

        if method == "GET" and pathname == "/api/meta":
            return self._send_json(200, {
                "app": APP_NAME,
                "browser": _browser_status(),
                "dataDir": str(data_dir()),
                "port": dashboard.port,
                "osList": list(OS_LIST),
                "locales": [
                    {"code": code, "timezone": cfg["timezone"], "languages": cfg["languages"]}
                    for code, cfg in LOCALES.items()
                ],
            })

        if pathname == "/api/profiles" and method == "GET":
            return self._send_json(200, {"profiles": [public_profile(p) for p in list_profiles()]})

        if pathname == "/api/profiles" and method == "POST":
            body = self._read_json_body()
            profile = create_profile(
                body.get("name"),
                os=body.get("os") or None,
                locale=body.get("locale") or None,
                timezone=body.get("timezone") or None,
                proxy=body.get("proxy") or None,
                seed=body.get("seed") or None,
                notes=body.get("notes") if body.get("notes") is not None else None,
            )
            return self._send_json(201, {"profile": public_profile(profile)})

        match = re.match(r"^/api/profiles/([^/]+)(?:/(launch|verify))?$", pathname)
        if match:
            profile_id = match.group(1)
            action = match.group(2)

            if not action and method == "GET":
                return self._send_json(200, {"profile": public_profile(get_profile(profile_id))})

            if not action and method == "PATCH":
                body = self._read_json_body()
                patch: dict[str, Any] = {}
                for key in ("name", "notes", "proxy"):
                    if key in body:
                        patch[key] = body[key]
                return self._send_json(200, {"profile": public_profile(update_profile(profile_id, patch))})

            if not action and method == "DELETE":
                profile = delete_profile(profile_id)
                return self._send_json(200, {"ok": True, "id": profile["id"]})

            if action == "launch" and method == "POST":
                body = self._read_json_body()
                profile = get_profile(profile_id)
                host_header = self.headers.get("Host") or f"127.0.0.1:{dashboard.port}"
                target = body.get("url")
                if not isinstance(target, str) or not target.strip():
                    target = f"http://{host_header}/lab?profile={quote(profile['id'])}"
                target = target.strip()
                if not re.match(r"^(https?://|about:)", target, re.IGNORECASE):
                    target = f"https://{target}"
                headless = body.get("headless") is True
                _launch_detached(profile["id"], target, headless)
                return self._send_json(200, {"ok": True, "id": profile["id"], "url": target, "headless": headless})

            if action == "verify" and method == "POST":
                profile = get_profile(profile_id)
                from ..lab_check import run_lab_check  # import local para evitar ciclo

                return self._send_json(200, run_lab_check(profile["id"]))

        raise HttpError(404, "Ruta no encontrada.")


class Dashboard:
    """Servidor del dashboard en segundo plano (hilo daemon)."""

    def __init__(self, port: Optional[int] = None, host: str = DASHBOARD_HOST) -> None:
        requested = dashboard_port() if port is None else int(port)
        self.host = host
        self._server = _DashboardServer((host, requested), _Handler)
        self._server.dashboard = self
        self.port = self._server.server_address[1]
        self.url = f"http://{host}:{self.port}"
        self._thread = threading.Thread(
            target=self._server.serve_forever, kwargs={"poll_interval": 0.2}, daemon=True, name="craxlynx-dashboard"
        )
        self._thread.start()

    def close(self) -> None:
        try:
            self._server.shutdown()
        finally:
            self._server.server_close()
            self._thread.join(timeout=3)


def start_dashboard(port: Optional[int] = None, host: str = DASHBOARD_HOST) -> Dashboard:
    return Dashboard(port=port, host=host)
