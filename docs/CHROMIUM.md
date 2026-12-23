# De CraxLynx (Playwright) a tu propio Chromium parcheado

Este documento explica cómo pasar del MVP actual (Chrome instalado + capa stealth de Playwright) a un **navegador propio compilado desde el código fuente de Chromium**, que es lo que hacen Multilogin, AdsPower, GoLogin, Dolphin Anty y compañía.

La diferencia clave: en lugar de parchear el navegador desde JavaScript/CDP (visible para la página y con huecos en workers, fuentes, popups…), los cambios viven **dentro del motor** (C++), leyendo la configuración del perfil.

> Los nombres de archivo y funciones de Chromium cambian entre versiones. Trátalos como puntos de partida: localiza los símbolos con `git grep` o en <https://source.chromium.org>.

---

## 1. Requisitos

| Recurso | Recomendado |
|---|---|
| SO | Windows 10/11 x64 (o Linux/macOS; se compila en el SO destino) |
| Visual Studio | 2022/2026 con la carga **Desktop development with C++** (MSVC, Windows SDK 10/11) |
| Herramientas | `depot_tools`, Git, Python 3 (el que trae depot_tools), `gn`, `autoninja` |
| Disco | **150–250 GB libres** en SSD (checkout ~35–50 GB + `out/` 40–70 GB + caché) |
| RAM | 16 GB mínimo, 32 GB cómodo (el enlazado consume bastante) |
| CPU | 8+ núcleos; la primera compilación tarda entre 1,5 y 6 horas |

En esta máquina hay Visual Studio, 16 hilos y ~24 GB de RAM, pero solo ~103 GB libres en `C:`. **No es espacio suficiente para compilar Chromium con comodidad**: libera espacio, usa otro disco (`G:`/`D:`) o una máquina/CI dedicada.

---

## 2. Preparar el checkout

```powershell
# 1) depot_tools: descarga https://storage.googleapis.com/chrome-infra/depot_tools.zip
#    Descomprime en C:\depot_tools y añádelo al PATH (antes que Python del sistema).
#    Añade también las variables DEPOT_TOOLS_WIN_TOOLCHAIN=0 y GYP_MSVS_VERSION si hace falta.

mkdir C:\chromium
cd C:\chromium

# 2) Checkout (sin historial para ahorrar espacio)
fetch --no-history chromium
cd src

# 3) Sincronizar dependencias y hooks (instala herramientas y descarga binarios)
gclient sync
```

Si el disco es el cuello de botella, `fetch --no-history chromium` y `gclient sync --no-history` reducen bastante el tamaño; también puedes usar `blink`/`content_shell` en lugar de `chrome` para pruebas, pero para integrarlo con Playwright necesitas el target `chrome`.

---

## 3. Generar y compilar

```powershell
cd C:\chromium\src
gn gen out\Release --args="is_debug=false is_component_build=false symbol_level=0 blink_symbol_level=0 v8_symbol_level=0 is_official_build=true target_cpu=`"x64`" enable_nacl=false"

autoninja -C out\Release chrome
```

- El resultado está en `out\Release\chrome.exe` (con sus DLL y recursos asociados: no muevas solo el `.exe`, copia toda la carpeta necesaria o usa el paquete que genera `mini_installer`/`chrome_sandbox`).
- Las compilaciones incrementales tras tocar un `.cc` tardan minutos, no horas.
- Para depurar: `is_debug=false symbol_level=1` y `--enable-logging=stderr` al lanzar.
- Alternativa más ligera para iterar parches: `autoninja -C out\Release content_shell` (no sirve para Playwright como navegador completo, pero acelera pruebas).

---

## 4. Dónde tocar Chromium

### 4.1. Configuración del perfil (la base)

Necesitas que el motor lea la configuración del perfil. Dos opciones:

- **Rápida (prototipo):** pasar parámetros por línea de comandos, por ejemplo `--craxlynx-profile=C:\...\profile.json` o flags sueltos (`--craxlynx-platform=MacIntel`, `--craxlynx-seed=...`). En el renderer se leen con `base::CommandLine::ForCurrentProcess()->GetSwitchValueASCII(...)`. Es fácil de implementar y no lo expone JavaScript, aunque la línea de comandos es inspeccionable por el usuario local (no por la web).
- **Limpia (producto):** un `KeyedService` en el proceso browser que carga el JSON y lo envía a renderers/GPU/network por **Mojo**. Más trabajo, pero permite cambiarlo en caliente y separar bien los procesos.

El launcher ya permite añadir argumentos por perfil: edita `data/profiles/<id>/profile.json` →

```json
"launch": { "extraArgs": ["--craxlynx-profile=C:/ruta/profile.json"] }
```

o amplía `build_launch_args()` en `src/craxlynx/launcher.py` (en Python también puedes pasar `CraxLynx(extra_args=[...])`).

### 4.2. Mapa de parches por característica

| Señal | Archivos/zona aproximada en Chromium | Nota |
|---|---|---|
| `navigator.webdriver` | `third_party/blink/renderer/core/frame/navigator.cc` (`webdriver()`), feature `AutomationControlled` | Devuelve siempre `false` si el perfil lo pide. |
| UA y `navigator.userAgent` | `components/embedder_support/user_agent_utils.cc`, `third_party/blink/renderer/core/frame/navigator.cc` | Reduce UA + versión. |
| Client Hints / `navigator.userAgentData` | `components/embedder_support/user_agent_utils.cc` (`GetUserAgentMetadata`), `third_party/blink/renderer/core/frame/navigator_ua.cc`, `navigator_ua_data.cc` | Debe coincidir con UA, plataforma y arquitectura. |
| `navigator.platform` | `third_party/blink/renderer/core/frame/navigator_id.cc` | Windows `Win32`, Mac `MacIntel`, Linux `Linux x86_64`. |
| `navigator.languages`, `language` | `third_party/blink/renderer/core/frame/navigator_language.cc` | Leer del perfil. |
| `Accept-Language` | `net/http/http_util.cc` (generación de cabecera), preferencia `intl.accept_languages` | Que encaje con `navigator.languages`. |
| Zona horaria (`Date`, `Intl`) | `third_party/blink/renderer/core/timezone/timezone_controller.cc` | Fijar la zona del perfil al arrancar cada renderer. |
| `hardwareConcurrency`, `deviceMemory` | `third_party/blink/renderer/core/frame/navigator.cc` / `navigator_device_memory.cc` (busca `deviceMemory`) | Valores del perfil. |
| Pantalla y ventana | `third_party/blink/renderer/core/frame/screen.cc`, `local_dom_window.cc` (`outerWidth`, `screenX`…), `core/frame/dom_window.cc` | Alternativa: usar `Emulation` internamente, pero mejor nativo. |
| WebGL vendor/renderer | `third_party/blink/renderer/modules/webgl/webgl_rendering_context_base.cc` (`getParameter`, `WEBGL_debug_renderer_info`) | También `getExtension`; en WebGL2 es la misma clase base. |
| Canvas | `third_party/blink/renderer/core/html/canvas/html_canvas_element.cc`, `modules/canvas/canvas2d/canvas_rendering_context_2d.cc`, `base_rendering_context_2d.cc`, `offscreen_canvas.cc` | Mejor aplicar el ruido en el punto común de lectura (por ejemplo al convertir a `SkImage`/`SkPixmap`), con semilla por perfil y hash del contenido para que sea estable. |
| Audio | `third_party/blink/renderer/modules/webaudio/audio_buffer.cc`, `analyser_node.cc`, `platform/audio/` | Ruido determinista de baja amplitud. Referencia libre: el *farbling* de Brave. |
| Plugins / MIME | `third_party/blink/renderer/modules/plugins/dom_plugin_array.cc`, `navigator_plugins.cc` | Lista PDF realista. |
| `enumerateDevices` | `third_party/blink/renderer/modules/mediastream/media_devices.cc`, `content/browser/media/media_device_service_impl.cc` | Dispositivos e IDs estables por perfil. |
| Fuentes | `third_party/blink/renderer/platform/fonts/`, `SkFontMgr`/`font_accessor` del SO, `content/browser/font_access/` (Local Font Access API) | Lo más complejo: filtrar familias del host y simular las del SO del perfil, o inyectar un paquete de fuentes por SO. |
| WebRTC | `content/browser/renderer_host/p2p/`, `services/network/p2p/`, política `webrtc.ip_handling_policy` | Forzar `disable_non_proxied_udp` con proxy y filtrar candidatos. |
| `window.chrome`, detalles varios | Blink / `chrome/renderer/` | Lo que ya simula `STEALTH_FUNCTION` (`src/craxlynx/stealth.py`) deja de ser necesario cuando está en C++. |

Consejo: crea una carpeta `craxlynx/` dentro de `src/` con la lógica propia (carga de perfil, generador de ruido, helpers) y deja en los archivos de Chromium solo *hooks* pequeños. Así puedes rebasar tus parches a cada nueva versión de Chromium con menos dolor. Guarda los cambios como serie de commits o `git format-patch` por milestone.

### 4.3. Lo que se gana al pasar a C++

- Los parches aplican también en **Web Workers, Worklets y iframes** sin arrancar init scripts.
- Las cabeceras y `navigator.*` salen del mismo sitio (sin desincronizaciones entre CDP y JS).
- Puedes simular **fuentes** y detalles de plataforma que desde JS son inviables.
- No dependes de init scripts (parches en JavaScript) ni de overrides por CDP.
- Tus perfiles pueden apuntar a `executable_path` = tu build.

---

## 5. Empaquetado y versiones

1. Compila una vez por versión de Chromium (por ejemplo `159.0.8154.x`).
2. Comprime la carpeta de salida (`chrome.exe`, DLLs, `locales/`, recursos) y publícala en tu servidor/almacenamiento interno.
3. El launcher descarga/actualiza el build y lo pasa como `executable_path` (o `CRAXLYNX_BROWSER_PATH`).
4. **Compatibilidad con Playwright:** Playwright habla CDP con el navegador. No elimines ni rompas el soporte de DevTools. Lo más seguro es partir de una revisión de Chromium cercana a la que soporta tu versión de Playwright Python (o usar builds basados en Chrome estable) y validar con `craxlynx check <perfil>` tras cada compilación.
5. Firma el ejecutable y distribúyelo por HTTPS; un navegador sin firmar levanta sospechas en Windows SmartScreen.

---

## 6. Integración con CraxLynx

El código actual ya está preparado para cambiar de motor:

- `craxlynx profile show <perfil> --json` → añade `browser.executablePath` apuntando a tu `chrome.exe` (o exporta `CRAXLYNX_BROWSER_PATH`).
- `CraxLynx(executable_path="C:/ruta/chrome.exe")` (o `launch_profile(ref, executable_path=...)`) usa ese binario y el resto (perfil, proxy, args, CDP, init scripts) sigue funcionando.
- Cuando lleves los parches a C++, puedes desactivar la capa JS por perfil (por ejemplo con un flag `fingerprint.nativePatches: true` en el perfil) para no parchear dos veces.
- `lab`/`check` miden exactamente las mismas señales, así que te sirven de test de regresión al actualizar tu build.

---

## 7. Orden de ataque recomendado

1. **Checkout + build limpio** de `chrome` sin cambios y lanzarlo con `CRAXLYNX_BROWSER_PATH`.
2. **Flags del perfil + `navigator.webdriver` + UA/UA-CH + plataforma + idiomas + timezone** en C++ (es lo que más se comprueba).
3. **Pantalla, hardware y WebGL**.
4. **Canvas y audio** deterministas con semilla por perfil.
5. **Workers e iframes**: verifica que todo lo anterior aplica sin init scripts.
6. **Fuentes y `enumerateDevices`**.
7. **Pipeline de builds por versión + firma + actualizador**, y por último la capa de UI propia si quieres un producto tipo escritorio (hoy la UI es el dashboard web local).

---

## 8. Alternativas intermedias si compilar no es viable aún

- **CEF (Chromium Embedded Framework)**: más ligero de compilar que Chromium completo, pero no es compatible con Playwright como navegador estándar (haría falta adaptar el control por CDP).
- **Electron**: fácil de personalizar en JS, pero su huella (UA `Electron`, features, ausencia de plugins, etc.) es más difícil de camuflar y tampoco es un Chrome completo para Playwright.
- **Patches en un fork de Playwright/Chromium ya compilado**: existen proyectos comunitarios de builds parcheados; revísalos con cuidado (procedencia, licencias, seguridad) antes de basar tu producto en ellos.

El camino recomendado para un producto real es Chromium propio + este launcher como capa de gestión de perfiles.
