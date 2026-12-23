# Contribuir a Proteus

¡Gracias por querer ayudar! Este proyecto es pequeño y directo: Node.js ESM, sin framework de UI ni paso de build.

## Entorno

```bash
npm install
npm test            # 10 tests unitarios + 3 de integración con Chrome real
npm run dashboard   # http://127.0.0.1:4310
npm run site        # http://127.0.0.1:4320 (web pública y docs)
```

Requisitos: Node.js 20+ y Google Chrome (o Chromium/Edge) instalado. Los tests de integración se saltan solos si no encuentran navegador.

## Estructura

- `src/browser/` — lanzamiento con Playwright, CDP y script de sigilo.
- `src/profiles/` — generador determinista de huellas y almacén de perfiles.
- `src/server/` — dashboard local, API y laboratorio (`static/`).
- `src/cli.js` — interfaz de línea de comandos.
- `site/` — landing y documentación estáticas (se despliegan tal cual).
- `docs/` — guías internas (`CHROMIUM.md`, `PUBLICAR.md`).
- `tests/` — pruebas con `node:test`.

## Buenas prácticas

- Mantén el estilo existente: ESM, comillas simples, punto y coma, nombres en inglés en el código y textos de UI/documentación en español (la web pública está en inglés).
- Cualquier señal nueva de huella debe ir acompañada de:
  1. su campo en `generateFingerprint()` (determinista desde la semilla),
  2. su parche en `stealthInit()` o en el lanzador,
  3. una comprobación en el laboratorio (`src/server/static/lab.js`),
  4. idealmente, un test en `tests/`.
- No añadas flags de la lista negra de Chrome (`--no-sandbox`, `--disable-blink-features`, `--disable-web-security`, `--ignore-certificate-errors`…): provocan infobars de «marca no admitida» o reducen la seguridad.
- No incluyas datos personales, perfiles (`data/`) ni cookies en commits.
- Nada de resolver CAPTCHAs ni evadir sistemas anti-bot concretos: el proyecto es una herramienta de privacidad, QA y automatización legítima.

## Cómo contribuir

1. Abre un issue describiendo qué falta o qué falla (incluye versión de Chrome, SO y salida de `node src/cli.js check <perfil>` si aplica).
2. Haz un fork, crea una rama (`feat/nuevo-locale`, `fix/canvas-audio`…) y envía un pull request.
3. Asegúrate de que `npm test` pasa en tu máquina.

## Ideas fáciles para empezar

- Añadir locales, plantillas de GPU/pantalla o perfiles de hardware en `src/profiles/generator.js`.
- Traducir la web pública a otro idioma.
- Mejorar el laboratorio con nuevas comprobaciones (por ejemplo, WebRTC o fonts).
- Documentar recetas de scraping con `proteus run`.
