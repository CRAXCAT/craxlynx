# CraxLynx · Navegador anti-detección para Playwright (Python)

CraxLynx es un navegador anti-detección open source (MIT) escrito **100 % en Python** para Playwright: perfiles aislados, huellas coherentes, proxies por perfil, laboratorio de verificación y dashboard local.

> **Web y docs:** https://craxcat.github.io/craxlynx/
> **Repositorio:** https://github.com/CRAXCAT/craxlynx
> **Estado:** v0.4.1 · 24 tests automáticos (16 unitarios + 8 de integración) · laboratorio con 38 comprobaciones OK · Python 3.9+ · Playwright Python.
> **Motor actual:** Chrome/Chromium/Edge instalado + capa stealth. El plan para compilar tu propio Chromium parcheado en C++ está en [docs/CHROMIUM.md](docs/CHROMIUM.md). La implementación anterior en Node.js se conserva en [`legacy/node/`](legacy/node/) solo como referencia.

---

## 1. Instalación

Requisitos: **Python 3.9+**, Google Chrome (recomendado) o Chromium/Edge, y Playwright para Python (se instala como dependencia). **No necesitas Node.js.**

```bash
# Desde PyPI (cuando publiques el paquete; ver docs/PUBLICAR.md)
pip install craxlynx

# O desde el repositorio
git clone https://github.com/CRAXCAT/craxlynx.git
cd craxlynx
pip install -e .
craxlynx info
```

> Si instalas como paquete, los perfiles se guardan en `~/.craxlynx`; ejecutando desde el repositorio se guardan en `./data`.

---

## 2. Uso en Python

### Síncrono

```python
from craxlynx.sync_api import CraxLynx

with CraxLynx(os="windows", locale="es-ES") as browser:
    page = browser.page          # pestaña inicial del navegador
    page.goto("https://example.com")
    print(page.title())
```

> **¿`browser.page` o `browser.new_page()`?** Al lanzar el navegador se abre una pestaña inicial (`about:blank`) que puedes usar directamente con `browser.page`. Si llamas a `browser.new_page()` se abre una pestaña adicional y la inicial queda al lado como `about:blank`. Usa `new_page()` solo cuando quieras una pestaña extra.

> **La ventana se abre visible por defecto** (`headless=False`), pero se cierra al salir del bloque `with`. Si quieres inspeccionarla, añade `page.wait_for_timeout(5000)` o `input("Pulsa Enter para cerrar…")` antes de salir. En servidores, CI o ejecución en segundo plano usa `headless=True`.

### Asíncrono

```python
import asyncio
from craxlynx.async_api import AsyncCraxLynx

async def main():
    async with AsyncCraxLynx(os="macos", locale="en-US") as browser:
        page = browser.page
        await page.goto("https://example.com")
        print(await page.title())

asyncio.run(main())
```

### Perfiles: efímeros o persistentes

- **Sin `profile`:** se crea un perfil efímero con los parámetros indicados (sistema operativo, locale, proxy, semilla…) en un directorio temporal que se borra al cerrar el bloque.
- **`persist=True`:** el perfil nuevo se guarda en tu directorio de datos y puedes reutilizarlo después con su id o nombre.
- **`profile="mi-perfil"`:** reutiliza un perfil existente (creado desde la CLI, el dashboard o Python) con sus cookies, almacenamiento y huella.

```python
# Crear un perfil persistente desde Python
with CraxLynx(os="windows", locale="es-ES", name="tienda-es", persist=True) as browser:
    profile_id = browser.profile["id"]
    page = browser.new_page()
    page.goto("https://example.com")

# Reutilizarlo más tarde (mismas cookies, misma huella)
with CraxLynx(profile=profile_id) as browser:
    page = browser.new_page()
    page.goto("https://example.com")
```

### Parámetros de `CraxLynx` / `AsyncCraxLynx`

| Parámetro | Descripción |
|---|---|
| `profile` | Id o nombre de un perfil existente. No se combina con `os`/`locale`/etc. |
| `os` | `"windows"`, `"macos"` o `"linux"` (también acepta `win`, `mac`, `darwin`). Si se omite, se elige desde la semilla. |
| `locale` | Locale BCP 47, p. ej. `"es-ES"`, `"en-US"`, `"pt-BR"`. |
| `timezone` | Zona horaria IANA; por defecto la del locale (`Europe/Madrid`, `America/New_York`…). |
| `proxy` | URL (`"http://user:pass@host:8080"`, `"socks5://host:1080"`) o dict estilo Playwright (`{"server", "username", "password"}`). |
| `seed` | Semilla para reproducir exactamente la misma huella. |
| `name` | Nombre del perfil nuevo (por defecto `py-<hex>`). |
| `headless` | `False` por defecto: se abre una ventana visible. Usa `headless=True` en servidores, CI o para automatizar en segundo plano. |
| `persist` | `True` guarda el perfil nuevo en tu directorio de datos en vez de borrarlo al cerrar. |
| `executable_path` | Ruta a un Chrome/Chromium concreto (por ejemplo tu build parcheado). |
| `extra_args` | Argumentos adicionales para Chromium (evita los de la lista negra de Chrome). |
| `timeout`, `slow_mo`, `record_video_dir` | Opciones de lanzamiento de Playwright. |

### Objeto `browser`

- `browser.page` → la pestaña inicial que ya está abierta al lanzar (about:blank). Úsala para la primera navegación y evita una pestaña en blanco extra.
- `browser.new_page()` → abre una pestaña nueva y devuelve una `Page` normal de Playwright (locators, `expect`, descargas, etc.).
- `browser.pages`, `browser.context`, `browser.browser`, `browser.close()`.
- `browser.profile`, `browser.fingerprint`, `browser.browser_info`, `browser.ephemeral`.
- Los métodos del contexto se delegan: `browser.add_cookies(...)`, `browser.add_init_script(...)`, `browser.set_extra_http_headers(...)`, `browser.cookies()`, etc.

### Lanzar sin el wrapper (API de librería)

```python
from craxlynx import launch_profile, get_profile

run = launch_profile("tienda-es", headless=False, url="https://example.com")
try:
    page = run.page               # Page de Playwright con la huella aplicada
    print(run.fingerprint["os"])
finally:
    run.close()
```

---

## 3. CLI

Cada comando funciona como `craxlynx …` o `python -m craxlynx …`. Un perfil se puede referenciar por id, nombre (sin distinguir mayúsculas) o prefijo único del id.

```text
craxlynx profile create <nombre> [--os=windows|macos|linux] [--locale=es-ES]
                                [--timezone=Europe/Madrid] [--proxy=url] [--seed=texto] [--notes=texto]
craxlynx profile list
craxlynx profile show <perfil> [--json]
craxlynx profile update <perfil> [--name=...] [--notes=...] [--proxy=url | --no-proxy]
craxlynx profile delete <perfil>

craxlynx launch <perfil> [--headless] [--url=https://...]
craxlynx lab <perfil> [--headless]
craxlynx check <perfil> [--json]
craxlynx run <perfil> examples/scrape_demo.py [--headless] [--url=https://...]
craxlynx dashboard [--port=4310] [--no-open]
craxlynx info
```

Ejemplos:

```bash
craxlynx profile create tienda-es --os=windows --locale=es-ES --proxy=http://user:pass@203.0.113.10:8080
craxlynx lab tienda-es
craxlynx check tienda-es
craxlynx run tienda-es examples/scrape_demo.py --headless
craxlynx dashboard
```

Scripts con `craxlynx run`: el archivo debe definir `run(ctx)` (normal o `async`). `ctx` incluye `page`, `context`, `profile`, `fingerprint`, `browser` y `log`; lo que devuelva se imprime como JSON. Ver [examples/scrape_demo.py](examples/scrape_demo.py).

```python
def run(ctx):
    ctx.page.goto("https://example.com")
    ctx.log(ctx.page.title())
    return {"url": ctx.page.url}
```

### Dashboard local

```bash
craxlynx dashboard        # http://127.0.0.1:4310 (solo escucha en localhost)
```

Desde el dashboard puedes crear, editar, eliminar, **Abrir lab** (lanza el perfil en una ventana real), **Navegar**, **Verificar** (check headless con informe) y ver la lista de perfiles. La API es la misma que usa la web del dashboard.

---

## 4. Laboratorio y verificación

- `craxlynx lab <perfil>` sirve el laboratorio en un puerto local y lo abre dentro del navegador lanzado.
- `craxlynx check <perfil>` lanza el perfil en headless, ejecuta el laboratorio y devuelve un informe en consola (`--json` para máquina). Sale con código `2` si hay incoherencias.
- En el dashboard, **Verificar** muestra el mismo informe en un diálogo.
- `/lab` sin `?profile=` solo muestra datos informativos; si lo abres en un Chrome normal verás en rojo todo lo que un navegador sin modificar expone (`HeadlessChrome`, `webdriver: true`…). Es la mejor forma de comprobar que el laboratorio detecta incoherencias.

Comprueba 41 señales agrupadas en: identidad (webdriver, UA, plataforma, idiomas, hardware, plugins/MIME), idioma y red (timezone/locale de `Intl`, cabeceras reales de navegación y `fetch`), Client Hints de alta entropía, pantalla/ventana/DPR, WebGL, dispositivos y permisos, y estabilidad/ruido de canvas y audio.

---

## 5. Cómo funciona la capa anti-detección

Al lanzar un perfil (`src/craxlynx/launcher.py`):

1. **Contexto persistente de Playwright Python** (`launch_persistent_context`) con `user_agent`, `locale`, `timezone_id`, `viewport`, `screen`, `device_scale_factor`, `proxy`, `geolocation` y `chromium_sandbox=True`. El `user-data-dir` es exclusivo del perfil.
2. **Argumentos de Chromium**: `--lang`, `--window-size`, `--no-first-run`, política WebRTC sin UDP fuera del proxy… Sin flags de la lista negra de Chrome (nada de `--no-sandbox` ni `--disable-blink-features=…`), para que no aparezcan infobars de «marca no admitida».
3. **CDP `Network.setUserAgentOverride`** en cada página antes de navegar: fija `Sec-CH-UA`, `Sec-CH-UA-Platform`, `Sec-CH-UA-Mobile`, `Accept-Language`, `navigator.platform` y `navigator.userAgentData` a nivel nativo.
4. **Init script** (`src/craxlynx/stealth.py` → `context.add_init_script`) en todos los frames antes de los scripts de la página:
   - `navigator.webdriver = false`, `userAgent`, `platform`, `languages`, `hardwareConcurrency`, `deviceMemory`, `maxTouchPoints`, `vendor`…
   - `navigator.userAgentData` con `getHighEntropyValues()` coherente.
   - `navigator.plugins` / `navigator.mimeTypes` (visor PDF realista).
   - WebGL: `getParameter` para vendor/renderer enmascarados y sin enmascarar.
   - Pantalla: `screen.*`, `outerWidth/outerHeight`, `screenX/Y`, `devicePixelRatio`, orientación.
   - **Canvas**: ruido determinista de ±1 en 8–20 píxeles ligado al hash del contenido (misma imagen ⇒ mismo `toDataURL`/`getImageData`/`toBlob`). La imagen original no se modifica.
   - **Audio**: ruido determinista (1e-5) en `AudioBuffer.getChannelData` y `AnalyserNode`, estable entre renderizados y páginas.
   - `navigator.mediaDevices.enumerateDevices()` con dispositivos e IDs estables.
5. **Sincronización con la versión del navegador**: si Chrome se actualiza, al lanzar el perfil se regenera la huella con la nueva versión (misma semilla ⇒ resto de atributos idénticos).
6. **Aislamiento**: cookies, storage y caché quedan en el `user-data` del perfil. Las cookies con caducidad persisten entre lanzamientos; las de sesión sin `expires` las descarta Chrome al reiniciar (igual que Chrome normal).

### Semilla y reproducibilidad

```python
from craxlynx import generate_fingerprint

fp = generate_fingerprint(seed="mi-semilla", os="windows", locale="es-ES", browser_version="159.0.8154.108")
# Misma semilla + mismos parámetros ⇒ exactamente la misma huella.
```

El generador es una portabilidad exacta del original: mismos seeds producen la misma huella (los perfiles creados con la versión Node anterior siguen funcionando).

### Proxy

```bash
craxlynx profile update tienda-es --proxy=socks5://usuario:clave@host:1080
craxlynx profile update tienda-es --no-proxy
```

- Formatos: `http://user:pass@host:port`, `socks5://host:1080`, `host:port` (HTTP por defecto); en Python también `proxy={"server": ..., "username": ..., "password": ...}`.
- Las credenciales están pensadas para proxies **HTTP/HTTPS**; Chrome no soporta autenticación SOCKS5.
- Con proxy activo se añade `--force-webrtc-ip-handling-policy=disable_non_proxied_udp` para que WebRTC no revele tu IP real.
- La contraseña nunca se devuelve en la API del dashboard (se muestra enmascarada).
- Requiere **Playwright Python >= 1.66.1** (lo instala `pip install -e .`). Con versiones antiguas (p. ej. 1.62) y Chrome 159 la navegación a través del proxy puede fallar con `ERR_BLOCKED_BY_CLIENT`; solución: `pip install -U "playwright>=1.66.1"`.
- **Coherencia geográfica**: el proxy no cambia automáticamente locale ni zona horaria. Crea el perfil con `--locale` y `--timezone` acordes al país de la IP (p. ej. `--locale=es-MX --timezone=America/Mexico_City`).

---

## 6. Estructura del proyecto

```text
BROWSER/
├─ pyproject.toml              Paquete PyPI `craxlynx` (bin `craxlynx`, MIT)
├─ LICENSE
├─ README.md
├─ CONTRIBUTING.md
├─ .github/workflows/
│  ├─ ci.yml                   Tests Windows/Linux (Python 3.10–3.13) + build
│  ├─ pages.yml                Despliegue de site/ en GitHub Pages
│  └─ publish-python.yml       Publicación en PyPI (Trusted Publishing) al crear una Release
├─ docs/
│  ├─ CHROMIUM.md              Guía para compilar tu propio Chromium parcheado
│  └─ PUBLICAR.md              Guía para publicar en PyPI, web y dominio
├─ site/                       Web pública y documentación (estática, en inglés)
├─ examples/
│  └─ scrape_demo.py           Script de ejemplo para `craxlynx run`
├─ src/craxlynx/
│  ├─ sync_api.py              CraxLynx (API síncrona)
│  ├─ async_api.py             AsyncCraxLynx (API asíncrona)
│  ├─ api_common.py            Sesión: perfil existente / efímero / persistente
│  ├─ launcher.py              Lanzamiento Playwright, CDP, args, opciones
│  ├─ stealth.py               Init script JS inyectado en cada frame
│  ├─ generator.py             Generador determinista de huellas
│  ├─ find_browser.py          Localiza Chrome/Chromium/Edge y su versión
│  ├─ store.py                 CRUD de perfiles en data/profiles
│  ├─ proxy.py                 Parseo y enmascarado de proxies
│  ├─ cli.py                   CLI (profile, launch, lab, check, run, dashboard, info)
│  ├─ lab_check.py             Verificación automática headless
│  ├─ server/
│  │  ├─ dashboard.py          Servidor HTTP local + API + /lab
│  │  └─ static/               index.html, app.js, style.css, lab.html, lab.js
│  ├─ config.py                Rutas, puertos, variables de entorno
│  └─ utils.py                 PRNG determinista, hashes, fechas
├─ tests/
│  ├─ test_unit.py             16 tests unitarios
│  └─ test_integration.py      8 tests con Chrome real (headless)
├─ legacy/node/                Implementación anterior en Node.js (referencia, no mantenida)
└─ data/                       (gitignored) perfiles y user-data
```

---

## 7. Tests

```bash
python -m unittest discover -s tests -v
```

- **Unitarios** (16): determinismo de huellas y regresión de valores conocidos, coherencia UA/UA-CH/plataforma por SO, locales/zonas horarias, Grease brands, proxies, sincronización de versión y almacén de perfiles.
- **Integración** (8, se saltan si no hay Chrome/Chromium): perfil Windows verificando JS + cabeceras + canvas/audio + dispositivos; perfil macOS sobre host Windows con persistencia de cookies/localStorage; laboratorio completo sin fallos; API Python síncrona (perfil efímero que se limpia y perfil persistente que conserva cookies/huella); API asíncrona; proxy HTTP con autenticación; validaciones.

---

## 8. Variables de entorno

| Variable | Uso |
|---|---|
| `CRAXLYNX_DATA_DIR` | Directorio de datos (perfiles y user-data). |
| `CRAXLYNX_BROWSER_PATH` | Ejecutable Chromium a usar (p. ej. tu build propio). |
| `CRAXLYNX_PORT` | Puerto del dashboard. Por defecto `4310`. |
| `CRAXLYNX_NO_SANDBOX=1` | Lanza sin sandbox (contenedores/CI). Reaparece el infobar de `--no-sandbox`. |
| `NO_COLOR` | Desactiva colores ANSI en la CLI. |
| `CRAXLYNX_DEBUG=1` | Trazas de error y logs del servidor. |

---

## 9. Limitaciones honestas (importante)

CraxLynx cubre la capa JavaScript/red basada en Playwright Python, pero **no** es indetectable al 100 %:

- **Fuentes**: no se falsean las fuentes instaladas del host. Un fingerprint por fuentes puede delatar que un perfil "macOS" corre en Windows.
- **Web Workers**: los init scripts de Playwright no se ejecutan dentro de workers; `navigator.platform`/`hardwareConcurrency` en un `Worker` pueden reflejar el host. Las cabeceras de red del worker sí usan el UA override.
- **Popups**: la petición inicial de una ventana abierta con `window.open` puede salir antes de que se adjunte CDP; el init script sí aplica a su DOM.
- **IP y geografía**: sin proxy, la IP es la real; con proxy, el locale/timezone deben elegirse manualmente acordes. WebRTC se bloquea fuera del proxy, pero no se oculta la IP en todos los escenarios.
- **Detección de automatización**: Playwright sigue usando CDP (`Runtime.enable`, timing, bindings). Sitios con anti-bot avanzado pueden detectarlo. Este proyecto no incluye resolver CAPTCHAs ni evadir sistemas de seguridad.
- **Cookies de sesión**: las cookies sin `expires` pueden no sobrevivir al reinicio, como en Chrome normal.
- **Rendimiento/timing, TLS/JA3, HTTP/2**: el motor es Chrome real, así que TLS/HTTP2 son auténticos, pero corren sobre el SO del host; no hay perfiles móviles.
- **Pantalla en headful**: el viewport real puede variar ±1–2 px por el redondeo de ventana del sistema (el laboratorio lo tolera).
- **Depende de la versión de Chrome instalada**: si se actualiza, la huella se regenera con la nueva versión al lanzar.

Para eliminar las limitaciones de fuentes, workers, popups y parches visibles desde JS, el siguiente paso es compilar tu propio Chromium con los cambios dentro del motor. Lo tienes detallado en [docs/CHROMIUM.md](docs/CHROMIUM.md).

---

## 10. Publicar el proyecto

- **Web y docs:** `site/` ya está desplegada en GitHub Pages (workflow `pages.yml`). Para previsualizarla: `python -m http.server 4320 --directory site`.
- **PyPI:** el workflow `publish-python.yml` publica en PyPI con Trusted Publishing al crear una Release. Solo falta configurar el Trusted Publisher en PyPI (gratis, sin tokens) — pasos en [docs/PUBLICAR.md](docs/PUBLICAR.md).
- **Motor propio:** compila Chromium con tus parches ([docs/CHROMIUM.md](docs/CHROMIUM.md)), publícalo en GitHub Releases y úsalo con `executable_path` / `CRAXLYNX_BROWSER_PATH`.

---

## 11. Uso responsable

Usa CraxLynx solo con cuentas y sitios para los que tengas autorización, respetando sus términos de servicio y la legislación aplicable (protección de datos, propiedad intelectual, acceso no autorizado). Un navegador con huellas configurables no debe usarse para fraude, evasión de controles de seguridad, spam ni manipulación de plataformas.
