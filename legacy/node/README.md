# Proteus · Navegador anti-detección para Playwright

> ⚠️ **Implementación antigua en Node.js (v0.1), solo como referencia.** El proyecto activo es ahora 100 % Python: consulta el [README principal](../../README.md). Esta carpeta no se mantiene ni se testea; se conserva para comparar el diseño original.

Proteus es un proyecto desde cero para tener tu propio navegador con perfiles aislados, huellas coherentes y proxies, controlable con Playwright. Está pensado para automatización y scraping legítimo (cuentas propias, pruebas de QA, investigación de mercado, verificación de tu propio anti-bot, etc.).

> **Estado:** MVP funcional y probado (13 tests automáticos + laboratorio de huella con 38 comprobaciones OK).
> Usa Google Chrome / Chromium / Edge instalado en el sistema como motor y le aplica la capa anti-detección. La hoja de ruta para compilar tu propio Chromium parcheado en C++ está en [docs/CHROMIUM.md](docs/CHROMIUM.md).
>
> **Web pública y docs:** https://craxcat.github.io/proteus-browser/ (fuente en `site/`; previsualiza con `npm run site`).
> **Repositorio:** https://github.com/CRAXCAT/proteus-browser · **Para publicar en npm y con dominio propio**, sigue [docs/PUBLICAR.md](docs/PUBLICAR.md).

---

## 1. Arranque rápido

Requisitos: Node.js 20+ (probado con 24) y Google Chrome instalado (o Chromium/Edge; también sirve `PROTEUS_BROWSER_PATH`).

```bash
npm install
npm run dashboard        # abre http://127.0.0.1:4310
```

O por línea de comandos:

```bash
# Crear un perfil (la huella se deriva de la semilla y es persistente)
node src/cli.js profile create tienda-es --os=windows --locale=es-ES --proxy=http://user:pass@1.2.3.4:8080

# Abrir el laboratorio de huella en una ventana real
node src/cli.js lab tienda-es

# Verificación automática en headless (sale con código 2 si hay incoherencias)
node src/cli.js check tienda-es

# Ejecutar un script de Playwright con ese perfil
node src/cli.js run tienda-es examples/scrape-demo.js --headless
```

El perfil `demo` ya está creado en `data/` como ejemplo.

---

## 2. Qué hace

| Capacidad | Detalle |
|---|---|
| **Perfiles aislados** | Cada perfil tiene su propio `user-data` (cookies, localStorage, IndexedDB, caché, historial) en `data/profiles/<id>/user-data`. |
| **Huella coherente y persistente** | Generada de forma determinista desde una semilla: UA, UA-CH / Client Hints, plataforma, idiomas, zona horaria, pantalla, hardware, GPU/WebGL, dispositivos multimedia y semillas de ruido. |
| **Sistemas operativos simulados** | `windows`, `macos` (Apple Silicon o Intel) y `linux`, incluso en un host distinto. |
| **Idiomas y zonas horarias** | 16 locales con zona horaria, `navigator.languages`, `Intl` y cabeceras `Accept-Language` coherentes. |
| **Proxy por perfil** | `http`, `https`, `socks5`, `socks4`; usuario/contraseña para proxies HTTP/HTTPS. Con proxy activo se añade `--force-webrtc-ip-handling-policy=disable_non_proxied_udp`. |
| **Capa stealth** | `navigator.webdriver`, UA-CH, WebGL, pantalla/ventana, plugins/MIME, `Intl`, canvas y audio con ruido determinista, dispositivos, permisos… (ver sección 4). |
| **Integración Playwright** | `launchProfile()` devuelve un `BrowserContext` persistente normal de Playwright: usa `page`, `context`, `locator`, `expect`, etc. como siempre. |
| **Verificación** | Laboratorio web (`/lab`) y `check` headless que comparan lo que expone el navegador con la huella esperada. |
| **Dashboard local** | Interfaz web en `127.0.0.1` (solo escucha en localhost) para crear, editar, lanzar, verificar y borrar perfiles. |

---

## 3. Comandos

```text
node src/cli.js help

PERFILES
  profile create <nombre> [--os=windows|macos|linux] [--locale=es-ES] [--timezone=Europe/Madrid]
                          [--proxy=http://user:pass@host:port] [--seed=texto] [--notes=texto]
  profile list
  profile show <perfil> [--json]
  profile update <perfil> [--name=...] [--notes=...] [--proxy=url | --no-proxy]
  profile delete <perfil>

NAVEGAR Y VERIFICAR
  launch <perfil> [--headless] [--url=https://...]
  lab <perfil> [--headless]
  check <perfil> [--json]
  run <perfil> <script.js> [--headless] [--url=https://...]
  dashboard [--port=4310] [--no-open]
  info
```

`<perfil>` acepta el id (`p_4e672f7d`), el nombre (sin distinguir mayúsculas) o un prefijo único del id.

Variables de entorno: `PROTEUS_DATA_DIR` (directorio de datos), `PROTEUS_BROWSER_PATH` (ejecutable Chromium), `PROTEUS_PORT` (puerto del dashboard), `PROTEUS_NO_SANDBOX=1` (desactiva el sandbox en contenedores/CI), `NO_COLOR`, `PROTEUS_DEBUG=1`.

> **Avisos de «marca de línea de comandos no admitida»:** Chrome/Edge de marca muestran un infobar cuando reciben flags de su lista negra (como `--no-sandbox` o `--disable-blink-features=AutomationControlled`). Proteus evita ambos: lanza con `chromiumSandbox: true` (sandbox nativo) y no usa flags `--disable-blink-features`; `navigator.webdriver` se parchea desde el init script. Si el sandbox no está disponible en tu entorno (Docker, CI, Linux sin user namespaces), puedes usar `PROTEUS_NO_SANDBOX=1` (a cambio reaparecerá el aviso de `--no-sandbox`).

---

## 4. Cómo funciona la capa anti-detección

Al lanzar un perfil (`src/browser/launcher.js`):

1. **Contexto persistente de Playwright** con `userAgent`, `locale`, `timezoneId`, `viewport`, `screen`, `deviceScaleFactor`, `proxy` y `geolocation` del perfil. El `user-data-dir` es exclusivo del perfil.
2. **Argumentos de Chromium**: `--lang`, `--window-size`, `--no-first-run`, política WebRTC sin UDP fuera del proxy… Sin flags de la lista negra de Chrome (nada de `--no-sandbox` ni `--disable-blink-features=…`), para que no aparezcan infobars de «marca no admitida». `navigator.webdriver` se neutraliza en el init script.
3. **CDP `Network.setUserAgentOverride`** en cada página antes de navegar: fija `Sec-CH-UA`, `Sec-CH-UA-Platform`, `Sec-CH-UA-Mobile`, `Accept-Language`, `navigator.platform` y `navigator.userAgentData` a nivel nativo.
4. **`context.addInitScript(stealthInit)`** (`src/browser/stealth-script.js`) en todos los frames antes de los scripts de la página:
   - `navigator.webdriver = false`, `userAgent`, `platform`, `languages`, `hardwareConcurrency`, `deviceMemory`, `maxTouchPoints`, `vendor`…
   - `navigator.userAgentData` con `getHighEntropyValues()` coherente.
   - `navigator.plugins` / `navigator.mimeTypes` (visor PDF realista).
   - WebGL: `getParameter` para vendor/renderer enmascarados y sin enmascarar (`WEBGL_debug_renderer_info`).
   - Pantalla: `screen.width/height/availWidth/availHeight/colorDepth`, `window.outerWidth/outerHeight`, `screenX/Y`, `devicePixelRatio`, orientación.
   - **Canvas**: ruido determinista de ±1 en 8–20 píxeles ligado al hash del contenido (misma imagen ⇒ mismo `toDataURL`/`getImageData`/`toBlob`). La imagen original del canvas no se modifica.
   - **Audio**: ruido determinista (1e-5) en `AudioBuffer.getChannelData` y `AnalyserNode`, estable entre renderizados y páginas.
   - `navigator.mediaDevices.enumerateDevices()` con dispositivos e IDs estables.
   - Permisos de notificaciones coherentes con `Notification.permission`.
5. **Sincronización con la versión del navegador**: si Chrome se actualiza, al lanzar el perfil se regenera la huella con la nueva versión (misma semilla ⇒ resto de atributos idénticos) para que el UA y el motor no se contradigan.
6. **Aislamiento**: cookies, storage y caché quedan en el `user-data` del perfil. Las cookies con fecha de caducidad persisten entre lanzamientos; las de sesión sin `expires` las descarta Chrome al reiniciar (igual que Chrome normal).

### Semilla y reproducibilidad

```js
import { generateFingerprint } from './src/index.js';
const fp = generateFingerprint({ seed: 'mi-semilla', os: 'windows', locale: 'es-ES', browserVersion: '159.0.8154.108' });
// Misma semilla + mismos parámetros ⇒ exactamente la misma huella.
```

Cada sección (OS, pantalla, hardware, GPU, locale, ruido) usa un flujo PRNG independiente derivado de la semilla, así que cambiar una no altera las demás.

### Proxy

```bash
node src/cli.js profile update tienda-es --proxy=socks5://usuario:clave@host:1080
node src/cli.js profile update tienda-es --no-proxy
```

- Formatos: `http://user:pass@host:port`, `socks5://host:1080`, `host:port` (HTTP por defecto).
- Las credenciales (`usuario:clave`) están pensadas para proxies **HTTP/HTTPS**; Chrome no soporta autenticación SOCKS5, así que usa proxies SOCKS sin usuario/contraseña.
- La contraseña nunca se devuelve en la API del dashboard (se muestra enmascarada).
- **Coherencia geográfica**: el proxy no cambia automáticamente el locale ni la zona horaria. Crea el perfil con `--locale` y `--timezone` acordes al país de la IP del proxy (por ejemplo `--locale=es-MX --timezone=America/Mexico_City`).

---

## 5. Usarlo desde tus propios scripts / tests de Playwright

`src/index.js` exporta la API de librería:

```js
import { launchProfile, createProfile } from './src/index.js';

const profile = createProfile({ name: 'mi-cuenta', os: 'windows', locale: 'es-ES' });

const { context, page, fingerprint, close } = await launchProfile(profile.id, {
  headless: false,          // true para headless
  url: 'https://example.com',
  // executablePath: 'C:/ruta/a/tu/chrome.exe', // opcional
});

try {
  await page.click('#login');
  // Cualquier API de Playwright funciona con normalidad.
} finally {
  await close();
}
```

O directamente con Playwright si prefieres construir el contexto a mano:

```js
import { chromium } from 'playwright-core';
import { getProfile, buildLaunchOptions, applyCdpProfile } from './src/index.js';
import { stealthInit } from './src/browser/stealth-script.js';
import { findBrowser } from './src/index.js';
import { getUserDataDir } from './src/index.js';

const profile = getProfile('mi-cuenta');
const browser = findBrowser();
const context = await chromium.launchPersistentContext(
  getUserDataDir(profile),
  buildLaunchOptions(profile, browser, { headless: false }),
);
await context.addInitScript(stealthInit, profile.fingerprint);
const page = context.pages()[0] ?? await context.newPage();
await applyCdpProfile(context, page, profile.fingerprint);
await page.goto('https://example.com');
```

Scripts con `proteus run`: el archivo debe exportar una función por defecto; recibe `{ context, page, profile, fingerprint, browser, log }` y lo que devuelva se imprime como JSON. Ver [examples/scrape-demo.js](examples/scrape-demo.js).

```js
export default async function ({ page, log }) {
  await page.goto('https://example.com');
  log(await page.title());
  return { url: page.url() };
}
```

---

## 6. Laboratorio y verificación

- `node src/cli.js lab <perfil>` sirve el laboratorio en un puerto local y lo abre dentro del navegador lanzado. En el dashboard, **Abrir lab** hace lo mismo.
- `node src/cli.js check <perfil>` lanza el perfil en headless, ejecuta el laboratorio y devuelve un informe en consola (`--json` para máquina). El botón **Verificar** del dashboard muestra el mismo informe en un diálogo.
- `/lab` sin `?profile=` solo muestra datos informativos; si lo abres en un Chrome normal verás en rojo todo lo que un navegador sin modificar expone (UA `HeadlessChrome`, `webdriver: true`, etc.). Es la mejor forma de comprobar que el laboratorio realmente detecta incoherencias.

Comprueba, entre otras cosas: `navigator.webdriver`, UA y plataforma, idiomas, timezone/locale de `Intl`, cabeceras reales de navegación y de `fetch` (`User-Agent`, `Accept-Language`, `Sec-CH-UA*`), Client Hints de alta entropía, pantalla/ventana/DPR, WebGL, plugins/MIME, dispositivos, permisos, estabilidad y ruido de canvas y audio.

---

## 7. Estructura del proyecto

```text
BROWSER/
├─ package.json                Paquete npm (bin `proteus`, files, license MIT)
├─ LICENSE                     MIT
├─ README.md
├─ CONTRIBUTING.md
├─ .github/workflows/ci.yml    Tests en Windows y Linux
├─ docs/
│  ├─ CHROMIUM.md              Guía para compilar tu propio Chromium parcheado
│  └─ PUBLICAR.md              Guía para publicar en GitHub, npm, web y dominio
├─ site/                       Web pública y documentación (estática, en inglés)
│  ├─ index.html               Landing
│  ├─ docs/                    Introduction, Installation, Usage, Fingerprint, Roadmap
│  └─ assets/                  style.css, site.js, logo.svg
├─ scripts/
│  └─ serve-site.js            Servidor local para previsualizar site/
├─ examples/
│  └─ scrape-demo.js           Script de ejemplo para `proteus run`
├─ src/
│  ├─ cli.js                   CLI (profile, launch, lab, check, run, dashboard, info)
│  ├─ index.js                 API pública de librería
│  ├─ config.js                Rutas, puertos, variables de entorno
│  ├─ lab-check.js             Verificación automática headless
│  ├─ browser/
│  │  ├─ find-browser.js       Localiza Chrome/Chromium/Edge y su versión
│  │  ├─ launcher.js           Lanzamiento Playwright + CDP + args
│  │  └─ stealth-script.js     Parches JS inyectados en cada frame
│  ├─ profiles/
│  │  ├─ generator.js          Generador determinista de huellas
│  │  └─ store.js              CRUD de perfiles en data/profiles
│  ├─ server/
│  │  ├─ dashboard.js          Servidor HTTP local + API + /lab
│  │  └─ static/               index.html, app.js, style.css, lab.html, lab.js
│  └─ utils/
│     ├─ random.js             PRNG determinista y hashes
│     └─ proxy.js              Parseo y enmascarado de proxies
├─ tests/
│  ├─ unit.test.js
│  └─ integration.test.js      Lanza Chrome real (headless) y verifica la huella
└─ data/                       (gitignored) perfiles y user-data
```

---

## 8. Tests

```bash
npm test
```

- **Unitarios**: determinismo de huellas, coherencia UA/UA-CH/plataforma por SO, locales/zonas horarias, Grease brands, proxies, sincronización de versión y almacén de perfiles.
- **Integración** (requieren Chrome/Chromium; se saltan si no hay): perfil Windows en headless verificando JS + cabeceras + canvas/audio; perfil macOS sobre host Windows verificando spoofing cruzado y persistencia de cookies/localStorage; laboratorio completo sin fallos.

---

## 9. Limitaciones honestas (importante)

Un navegador anti-detección real es un producto enorme. Este MVP cubre la capa JavaScript/red basada en Playwright, pero **no** es indetectable al 100 %:

- **Fuentes**: no se falsean las fuentes instaladas del host. Un fingerprint por fuentes puede delatar que un perfil "macOS" corre en Windows.
- **Web Workers**: los init scripts de Playwright no se ejecutan dentro de workers; `navigator.platform`/`hardwareConcurrency` en un `Worker` pueden reflejar el host. Las cabeceras de red del worker sí usan el UA override.
- **Popups**: la petición inicial de una ventana abierta con `window.open` puede salir antes de que se adjunte CDP; el init script sí aplica a su DOM.
- **IP y geografía**: sin proxy, la IP es la real; con proxy, el locale/timezone deben elegirse manualmente acordes. WebRTC se bloquea fuera del proxy, pero no se oculta la IP en todos los escenarios (STUN/TURN, etc.).
- **Detección de automatización**: Playwright sigue usando CDP (`Runtime.enable`, timing, bindings). Sitios con anti-bot avanzado (DataDome, Cloudflare Turnstile, Akamai, PerimeterX/HUMAN) pueden detectarlo. Este proyecto no incluye resolver CAPTCHAs ni evadir sistemas de seguridad.
- **Cookies de sesión**: las cookies sin `expires` pueden no sobrevivir al reinicio, como en Chrome normal.
- **Rendimiento/timing, TLS/JA3, HTTP/2**: el motor es Chrome real, así que TLS/HTTP2 son auténticos, pero corren sobre el SO del host; no hay perfiles móviles.
- **Pantalla en headful**: el viewport real puede variar ±1–2 px por el redondeo de ventana del sistema (el laboratorio lo tolera).
- **Depende de la versión de Chrome instalada**: si se actualiza, la huella se regenera con la nueva versión al lanzar.

Para eliminar las limitaciones de fuentes, workers, popups y parches visibles desde JS, el siguiente paso es compilar tu propio Chromium con los cambios dentro del motor. Lo tienes detallado en [docs/CHROMIUM.md](docs/CHROMIUM.md).

---

## 10. Web pública y publicación

El proyecto incluye la capa "producto" para que puedas enseñarlo y distribuirlo como un proyecto open source al estilo CamouBrowser:

- **`site/`** — landing + docs estáticas en inglés (Inicio, Introducción, Instalación, Uso, Huella y verificación, Roadmap). Sin build: `npm run site` las sirve en `http://127.0.0.1:4320` y se despliegan tal cual en Cloudflare Pages, Netlify, Vercel o GitHub Pages.
- **Paquete npm** — `package.json` ya tiene `bin` (`proteus`), `files`, `license` y metadatos. Cuando se instala globalmente, los perfiles se guardan en `~/.proteus`.
- **Open source** — `LICENSE` (MIT), `CONTRIBUTING.md` y CI en `.github/workflows/ci.yml`.
- **Guía paso a paso** — [docs/PUBLICAR.md](docs/PUBLICAR.md): GitHub, web y dominio, `npm publish`, interfaz Python, builds de Chromium en GitHub Releases, benchmark y monetización open-core.

El repositorio público ya está configurado en **https://github.com/CRAXCAT/proteus-browser** (todas las URLs de `site/` y `package.json` apuntan ahí).

---

## 11. Uso responsable

Usa Proteus solo con cuentas y sitios para los que tengas autorización, respetando sus términos de servicio y la legislación aplicable (protección de datos, propiedad intelectual, acceso no autorizado). Un navegador con huellas configurables no debe usarse para fraude, evasión de controles de seguridad, spam ni manipulación de plataformas.
