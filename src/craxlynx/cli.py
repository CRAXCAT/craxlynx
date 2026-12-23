"""Interfaz de línea de comandos de CraxLynx (100 % Python)."""

from __future__ import annotations

import argparse
import asyncio
import importlib.metadata
import importlib.util
import inspect
import json
import os
import sys
import time
import traceback
import webbrowser
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Optional, Sequence
from urllib.parse import quote

from .config import APP_NAME, VERSION, dashboard_port, data_dir
from .find_browser import BrowserNotFoundError, find_browser
from .generator import LOCALES, OS_LIST, summarize_fingerprint
from .lab_check import run_lab_check
from .launcher import LaunchError, launch_profile
from .proxy import mask_proxy
from .server.dashboard import start_dashboard
from .store import (
    ProfileError,
    create_profile,
    delete_profile,
    get_profile,
    list_profiles,
    update_profile,
)

# ------------------------------------------------------------------ colores
_USE_COLOR = bool(getattr(sys.stdout, "isatty", lambda: False)()) and not os.environ.get("NO_COLOR")


def _paint(code: str, text: Any) -> str:
    return f"\x1b[{code}m{text}\x1b[0m" if _USE_COLOR else str(text)


def bold(t: Any) -> str: return _paint("1", t)
def dim(t: Any) -> str: return _paint("2", t)
def red(t: Any) -> str: return _paint("31", t)
def green(t: Any) -> str: return _paint("32", t)
def yellow(t: Any) -> str: return _paint("33", t)
def cyan(t: Any) -> str: return _paint("36", t)
def violet(t: Any) -> str: return _paint("35", t)


class UsageError(Exception):
    """Error de uso de la CLI."""


def _render_table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> None:
    widths = [max([len(str(h))] + [len(str(r[i] if i < len(r) else "")) for r in rows]) for i, h in enumerate(headers)]
    line = lambda cells: "  ".join(str(c if c is not None else "").ljust(widths[i]) for i, c in enumerate(cells))  # noqa: E731
    print(dim(line(headers)))
    for row in rows:
        print(line(row))


def _print_summary(profile: dict) -> None:
    s = summarize_fingerprint(profile["fingerprint"])
    proxy = profile.get("proxy")
    rows = [
        ("ID", profile["id"]),
        ("Nombre", profile["name"]),
        ("Sistema", f"{s['os']} · {s['browser']}"),
        ("User-Agent", s["userAgent"]),
        ("Plataforma", s["platform"]),
        ("UA-CH", s["uaCH"]),
        ("Locale", f"{s['locale']} · {s['languages']}"),
        ("Zona horaria", s["timezone"]),
        ("Hardware", s["hardware"]),
        ("Pantalla", s["screen"]),
        ("WebGL", s["webgl"]),
        ("Proxy", mask_proxy(proxy) if proxy else "sin proxy"),
        ("Semilla", profile["seed"]),
    ]
    for key, value in rows:
        print(f"  {dim(key.ljust(13))} {value}")


def _print_launch_info(run: Any) -> None:
    fp = run.fingerprint
    browser = run.browser
    ua_ch = fp["uaCH"]
    print(f"  {dim('Navegador   ')} {browser['path']} {dim('(' + browser['version']['full'] + ')')}")
    print(
        f"  {dim('Perfil      ')} {run.profile['name']} · {fp['os']}/{fp['locale']} · "
        f"{ua_ch['platform']} {ua_ch['platformVersion']} · {ua_ch['architecture']}"
    )
    proxy = run.profile.get("proxy")
    print(f"  {dim('Proxy       ')} {mask_proxy(proxy) if proxy else 'sin proxy'}")


def _print_report(report: dict) -> None:
    results = report["results"]
    checks = results["checks"]
    summary = results["summary"]
    print("")
    print(f"{violet('◈')} {bold('Informe de verificación')} · {report['profile']['name']} {dim('(' + report['profile']['id'] + ')')}")
    verdict = green("✓ huella coherente") if summary["fail"] == 0 else red(f"✗ {summary['fail']} incoherencia(s)")
    print(f"  {verdict} · {summary['ok']} OK · {summary['fail']} fallos · {summary['warn']} avisos · {summary['info']} datos")
    print("")

    current_section = None
    tags = {"ok": green("[OK]   "), "fail": red("[FALLO]"), "warn": yellow("[AVISO]"), "info": dim("[info] ")}
    for check in checks:
        if check["section"] != current_section:
            current_section = check["section"]
            print(f"  {bold(current_section)}")
        tag = tags.get(check["status"], "[?]")
        actual = f": {check['actual']}" if "actual" in check else ""
        print(f"    {tag} {check['name']}{actual}")
        if check["status"] == "fail" and "expected" in check:
            print(f"            {yellow('esperado:')} {check['expected']}")
        if check.get("hint"):
            print(f"            {dim(check['hint'])}")
    print("")


def _configure_stdio() -> None:
    """Evita UnicodeEncodeError en consolas Windows con codificación heredada (cp1252/cp850)."""
    for name in ("stdout", "stderr"):
        stream = getattr(sys, name, None)
        try:
            if stream is not None and hasattr(stream, "reconfigure"):
                stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            pass


def _wait_for_close(run: Any) -> None:
    """Espera a que se cierre el navegador lanzado (o Ctrl+C)."""
    try:
        run.context.wait_for_event("close", timeout=0)
    except KeyboardInterrupt:
        raise
    except Exception:  # noqa: BLE001 - el navegador ya se cerró / desconectó
        pass


# ------------------------------------------------------------------ parser
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="craxlynx",
        description=f"◈ {APP_NAME} · navegador anti-detección para Playwright (Python)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "EJEMPLOS\n"
            "  craxlynx profile create tienda-es --os=windows --locale=es-ES --proxy=http://user:pass@1.2.3.4:8080\n"
            "  craxlynx launch tienda-es --url=https://example.com\n"
            "  craxlynx lab tienda-es\n"
            "  craxlynx check tienda-es\n"
            "  craxlynx run tienda-es examples/scrape_demo.py --headless\n"
            "  craxlynx dashboard\n"
        ),
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {VERSION}")
    sub = parser.add_subparsers(dest="command", metavar="<comando>")

    # profile
    p_profile = sub.add_parser("profile", help="Gestiona perfiles (create, list, show, update, delete)")
    psub = p_profile.add_subparsers(dest="profile_command", metavar="<subcomando>")

    pc = psub.add_parser("create", help="Crea un perfil")
    pc.add_argument("name", help="Nombre del perfil")
    pc.add_argument("--os", choices=list(OS_LIST), help="Sistema operativo a simular")
    pc.add_argument("--locale", help="Locale, p. ej. es-ES")
    pc.add_argument("--timezone", help="Zona horaria IANA, p. ej. Europe/Madrid")
    pc.add_argument("--proxy", help="http://user:pass@host:port · socks5://host:1080")
    pc.add_argument("--seed", help="Semilla para reproducir la huella")
    pc.add_argument("--notes", help="Notas")

    psub.add_parser("list", help="Lista los perfiles")

    ps = psub.add_parser("show", help="Muestra un perfil y su huella")
    ps.add_argument("ref", help="ID, nombre o prefijo de ID")
    ps.add_argument("--json", action="store_true", help="Salida JSON completa")

    pu = psub.add_parser("update", help="Actualiza nombre, notas o proxy")
    pu.add_argument("ref")
    pu.add_argument("--name")
    pu.add_argument("--notes")
    pu.add_argument("--proxy", help="URL del proxy")
    pu.add_argument("--no-proxy", action="store_true", help="Quita el proxy")

    pd = psub.add_parser("delete", help="Elimina un perfil y sus datos")
    pd.add_argument("ref")

    # launch
    p_launch = sub.add_parser("launch", help="Abre el navegador con un perfil")
    p_launch.add_argument("ref")
    p_launch.add_argument("--headless", action="store_true")
    p_launch.add_argument("--url")

    # lab
    p_lab = sub.add_parser("lab", help="Abre el laboratorio de huella dentro del perfil")
    p_lab.add_argument("ref")
    p_lab.add_argument("--headless", action="store_true")

    # check
    p_check = sub.add_parser("check", help="Verificación automática en headless")
    p_check.add_argument("ref")
    p_check.add_argument("--json", action="store_true", help="Informe en JSON")

    # run
    p_run = sub.add_parser("run", help="Ejecuta un script de Playwright con un perfil")
    p_run.add_argument("ref")
    p_run.add_argument("script", help="Archivo .py que define run(ctx)")
    p_run.add_argument("--headless", action="store_true")
    p_run.add_argument("--url")

    # dashboard
    p_dash = sub.add_parser("dashboard", help="Levanta la interfaz web local")
    p_dash.add_argument("--port", type=int)
    p_dash.add_argument("--no-open", action="store_true", help="No abrir el navegador automáticamente")

    sub.add_parser("info", help="Muestra navegador detectado, rutas y versiones")
    return parser


# ------------------------------------------------------------------ comandos
def _cmd_profile(args: argparse.Namespace) -> int:
    sub = args.profile_command
    if not sub:
        print("Uso: craxlynx profile {create|list|show|update|delete} …")
        print("  create <nombre> [--os=windows|macos|linux] [--locale=es-ES] [--timezone=Europe/Madrid]")
        print("                  [--proxy=http://user:pass@host:port] [--seed=texto] [--notes=texto]")
        return 0

    if sub == "create":
        profile = create_profile(
            args.name,
            os=args.os,
            locale=args.locale,
            timezone=args.timezone,
            proxy=args.proxy,
            seed=args.seed,
            notes=args.notes,
        )
        print(f"{green('✓')} Perfil creado: {bold(profile['name'])}")
        _print_summary(profile)
        print("")
        pid = profile["id"]
        print("  Laboratorio:  " + cyan(f"craxlynx lab {pid}"))
        print("  Automatizar:  " + cyan(f"craxlynx run {pid} examples/scrape_demo.py --headless"))
        return 0

    if sub == "list":
        profiles = list_profiles()
        if not profiles:
            print("No hay perfiles todavía. Crea uno con: craxlynx profile create <nombre>")
            return 0
        rows = []
        for p in profiles:
            fp = p["fingerprint"]
            rows.append([
                p["id"],
                p["name"],
                fp["os"],
                f"{fp['locale']} · {fp['timezone']}",
                f"{fp['screen']['width']}×{fp['screen']['height']}",
                mask_proxy(p.get("proxy")) if p.get("proxy") else "—",
                str(p["createdAt"])[:10],
            ])
        _render_table(["ID", "NOMBRE", "OS", "IDIOMA", "PANTALLA", "PROXY", "CREADO"], rows)
        return 0

    if sub == "show":
        profile = get_profile(args.ref)
        if args.json:
            print(json.dumps(profile, ensure_ascii=False, indent=2))
            return 0
        _print_summary(profile)
        if profile.get("notes"):
            print(f"  {dim('Notas'.ljust(13))} {profile['notes']}")
        print("")
        print(dim(json.dumps(profile["fingerprint"], ensure_ascii=False, indent=2)))
        return 0

    if sub == "update":
        patch: dict[str, Any] = {}
        if args.name is not None:
            patch["name"] = args.name
        if args.notes is not None:
            patch["notes"] = args.notes
        if args.no_proxy:
            patch["proxy"] = None
        elif args.proxy is not None:
            patch["proxy"] = args.proxy
        if not patch:
            raise UsageError("No indicaste ningún cambio (--name, --notes, --proxy o --no-proxy).")
        profile = update_profile(args.ref, patch)
        proxy = profile.get("proxy")
        print(f"{green('✓')} Perfil actualizado: {bold(profile['name'])} ({profile['id']})")
        print(f"  {dim('Proxy:')} {mask_proxy(proxy) if proxy else 'sin proxy'}")
        return 0

    if sub == "delete":
        profile = delete_profile(args.ref)
        print(f"{green('✓')} Perfil eliminado: {profile['name']} ({profile['id']})")
        return 0

    raise UsageError(f'Subcomando desconocido: "{sub}". Usa: create, list, show, update o delete.')


def _cmd_launch(args: argparse.Namespace) -> int:
    profile = get_profile(args.ref)
    run = launch_profile(profile, headless=args.headless, url=args.url)
    print(f"{violet('◈')} Lanzando {bold(profile['name'])} {dim('(' + profile['id'] + ')')}{' · headless' if args.headless else ''}")
    _print_launch_info(run)
    if args.url:
        print(f"  {dim('URL         ')} {args.url}")
    print(dim("\nCierra la ventana del navegador (o pulsa Ctrl+C) para terminar."))
    try:
        _wait_for_close(run)
    finally:
        run.close()
    return 0


def _cmd_lab(args: argparse.Namespace) -> int:
    profile = get_profile(args.ref)
    try:
        dashboard = start_dashboard(port=dashboard_port())
    except OSError:
        dashboard = start_dashboard(port=0)

    url = f"{dashboard.url}/lab?profile={quote(profile['id'])}"
    try:
        print(f"{violet('◈')} Laboratorio: {cyan(url)}")
        run = launch_profile(profile, headless=args.headless, url=url)
        _print_launch_info(run)
        print(dim("\nEl informe se muestra en el navegador. Cierra la ventana (o pulsa Ctrl+C) para terminar."))
        try:
            _wait_for_close(run)
        finally:
            run.close()
    finally:
        dashboard.close()
    return 0


def _cmd_check(args: argparse.Namespace) -> int:
    report = run_lab_check(args.ref)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        _print_report(report)
    return 2 if report["results"]["summary"]["fail"] > 0 else 0


def _cmd_run(args: argparse.Namespace) -> int:
    script_path = Path(args.script).resolve()
    if not script_path.is_file():
        raise UsageError(f"No existe el script: {script_path}")

    profile = get_profile(args.ref)
    session = launch_profile(profile, headless=args.headless, url=args.url)
    fp = session.fingerprint
    print(
        f"{violet('◈')} {bold(session.profile['name'])} {dim('(' + session.profile['id'] + ')')} · Chrome {fp['browser']['major']} · "
        f"{fp['uaCH']['platform']} · {fp['locale']}{' · headless' if args.headless else ''}"
    )
    _print_launch_info(session)
    print("")

    try:
        module_name = f"craxlynx_user_script_{os.getpid()}_{int(time.time() * 1000)}"
        spec = importlib.util.spec_from_file_location(module_name, str(script_path))
        if spec is None or spec.loader is None:
            raise UsageError(f"No se pudo cargar el script: {script_path}")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)

        entry = getattr(module, "run", None)
        if not callable(entry):
            raise UsageError(
                "El script debe definir una función run(ctx). "
                "ctx incluye page, context, profile, fingerprint, browser y log."
            )
        ctx = SimpleNamespace(
            context=session.context,
            page=session.page,
            profile=session.profile,
            fingerprint=fp,
            browser=session.browser,
            log=lambda *values: print(*values),
        )
        if inspect.iscoroutinefunction(entry):
            result = asyncio.run(entry(ctx))
        else:
            result = entry(ctx)
        if result is not None:
            print(result if isinstance(result, str) else json.dumps(result, ensure_ascii=False, indent=2))
    finally:
        session.close()
    return 0


def _cmd_dashboard(args: argparse.Namespace) -> int:
    port = args.port if args.port is not None else dashboard_port()
    if not (1 <= port <= 65535):
        raise UsageError("Puerto inválido.")
    try:
        dashboard = start_dashboard(port=port)
    except OSError as exc:
        raise UsageError(f"El puerto {port} está ocupado. Prueba con otro: craxlynx dashboard --port={port + 1}") from exc
    print(f"{violet('◈')} {APP_NAME} dashboard: {cyan(dashboard.url)}")
    print(dim("Pulsa Ctrl+C para detener el servidor."))
    if not args.no_open:
        try:
            webbrowser.open(dashboard.url)
        except Exception:  # noqa: BLE001
            pass
    try:
        while True:
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("")
    finally:
        dashboard.close()
    return 0


def _cmd_info() -> int:
    print(f"{violet('◈')} {bold(APP_NAME)} · información del entorno")
    print(f"  {dim('Datos        ')} {data_dir()}")
    print(f"  {dim('Perfiles     ')} {len(list_profiles())}")
    print(f"  {dim('Dashboard    ')} http://127.0.0.1:{dashboard_port()}")
    print(f"  {dim('Python       ')} {sys.version.split()[0]} ({sys.executable})")
    try:
        print(f"  {dim('Playwright   ')} {importlib.metadata.version('playwright')}")
    except Exception:  # noqa: BLE001
        print(f"  {dim('Playwright   ')} {red('no instalado')}")
    try:
        browser = find_browser()
        print(f"  {dim('Navegador    ')} {browser['path']}")
        print(f"  {dim('Versión      ')} {browser['version']['full']}")
    except BrowserNotFoundError as exc:
        print(f"  {dim('Navegador    ')} {red('no encontrado')} · {exc}")
        return 1
    print(f"  {dim('Locales      ')} {', '.join(LOCALES.keys())}")
    return 0


def _main(argv: Optional[Sequence[str]]) -> int:
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    command = args.command
    if not command:
        parser.print_help()
        return 0
    if command == "profile":
        return _cmd_profile(args)
    if command == "launch":
        return _cmd_launch(args)
    if command == "lab":
        return _cmd_lab(args)
    if command == "check":
        return _cmd_check(args)
    if command == "run":
        return _cmd_run(args)
    if command == "dashboard":
        return _cmd_dashboard(args)
    if command == "info":
        return _cmd_info()
    raise UsageError(f'Comando desconocido: "{command}". Ejecuta "craxlynx --help".')


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Punto de entrada de la CLI (console script ``craxlynx``)."""
    _configure_stdio()
    try:
        return _main(argv)
    except UsageError as exc:
        print(f"{red('✗')} {exc}", file=sys.stderr)
        return 1
    except (ProfileError, LaunchError, BrowserNotFoundError) as exc:
        print(f"{red('✗')} {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("")
        return 130
    except Exception as exc:  # noqa: BLE001
        print(f"{red('✗ Error:')} {exc}", file=sys.stderr)
        if os.environ.get("CRAXLYNX_DEBUG"):
            traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
