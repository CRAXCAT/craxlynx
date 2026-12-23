# Contribuir a CraxLynx

¡Gracias por querer ayudar! El proyecto es 100 % Python (3.9+), sin frameworks de UI ni paso de build.

## Entorno

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate   ·   Linux/macOS: source .venv/bin/activate
pip install -e ".[dev]"

python -m unittest discover -s tests -v   # 16 unitarios + 8 de integración con Chrome real
craxlynx dashboard                         # http://127.0.0.1:4310
python -m http.server 4320 --directory site   # previsualizar la web pública
```

Requisitos: Python 3.9+ y Google Chrome (o Chromium/Edge). Los tests de integración se saltan solos si no encuentran navegador.

## Estructura

- `src/craxlynx/` — motor: `sync_api.py`, `async_api.py`, `launcher.py`, `stealth.py`, `generator.py`, `store.py`, `find_browser.py`, `proxy.py`.
- `src/craxlynx/server/` — dashboard local, API, laboratorio y estáticos.
- `src/craxlynx/cli.py` — interfaz de línea de comandos (`craxlynx`).
- `site/` — landing y documentación estáticas (se despliegan tal cual en GitHub Pages).
- `docs/` — guías internas (`CHROMIUM.md`, `PUBLICAR.md`).
- `tests/` — `unittest` (unitarios + integración).
- `legacy/node/` — implementación anterior en Node.js; **no** se mantiene ni se testea.

## Buenas prácticas

- Mantén el estilo existente: código y claves de datos en inglés (los JSON de perfil usan camelCase por compatibilidad), textos de UI/documentación en español (la web pública está en inglés).
- Cualquier señal nueva de huella debe ir acompañada de:
  1. su campo en `generate_fingerprint()` (determinista desde la semilla),
  2. su parche en `STEALTH_FUNCTION` (`src/craxlynx/stealth.py`) o en el lanzador,
  3. una comprobación en el laboratorio (`src/craxlynx/server/static/lab.js`),
  4. idealmente, un test en `tests/`.
- No añadas flags de la lista negra de Chrome (`--no-sandbox`, `--disable-blink-features`, `--disable-web-security`, `--ignore-certificate-errors`…): provocan infobars de «marca no admitida» o reducen la seguridad.
- No incluyas datos personales, perfiles (`data/`) ni cookies en commits.
- Nada de resolver CAPTCHAs ni evadir sistemas anti-bot concretos: el proyecto es una herramienta de privacidad, QA y automatización legítima.

## Cómo contribuir

1. Abre un issue describiendo qué falta o qué falla (incluye versión de Chrome, SO y salida de `craxlynx check <perfil>` si aplica).
2. Haz un fork, crea una rama (`feat/nuevo-locale`, `fix/canvas-audio`…) y envía un pull request.
3. Asegúrate de que `python -m unittest discover -s tests -v` pasa en tu máquina.

## Ideas fáciles para empezar

- Añadir locales, plantillas de GPU/pantalla o perfiles de hardware en `src/craxlynx/generator.py`.
- Traducir la web pública a otro idioma.
- Mejorar el laboratorio con nuevas comprobaciones (por ejemplo, WebRTC o fonts).
- Documentar recetas de scraping con `CraxLynx` y `craxlynx run`.
