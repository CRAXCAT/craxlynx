# Cómo publicar Proteus (y convertirlo en algo como CamouBrowser)

CamouBrowser (antes Camoufox) son **tres capas** trabajando juntas:

| Capa | Qué es en CamouBrowser | Qué es en Proteus hoy |
|---|---|---|
| 1. Motor | Chromium/Firefox parcheado y compilado en C++ (Camoucat, Camouwolf) | Chrome/Chromium instalado + capa stealth (Playwright Python + CDP + init script) |
| 2. Lanzador | Paquetes Python (`pip install camoucat`) y Node | Paquete Python `proteus-browser` 100 % Python: `Proteus` / `AsyncProteus`, CLI y API |
| 3. Producto | Web + docs + benchmark + waitlist + Pro de pago | Web + docs **ya publicadas** en https://craxcat.github.io/proteus-browser/; CI, licencia MIT y guía de publicación |

Lo que ya está hecho en el repositorio:

- Código Python completo en `src/proteus/` (sin dependencia de Node.js).
- `site/` publicado en GitHub Pages vía `.github/workflows/pages.yml`: **https://craxcat.github.io/proteus-browser/**
- CI en `.github/workflows/ci.yml`: tests en Windows y Linux con Python 3.10, 3.12 y 3.13 + build de sdist/wheel.
- Workflow de publicación en PyPI con **Trusted Publishing** (sin tokens): `.github/workflows/publish-python.yml`.
- `LICENSE` (MIT), `CONTRIBUTING.md`, `pyproject.toml` listo para PyPI (`name = "proteus-browser"`, comando `proteus`).
- Guía para el motor propio: `docs/CHROMIUM.md`.

> **Lo que falta y solo puedes hacer tú:** configurar el Trusted Publisher en PyPI (una vez), crear la Release en GitHub para que se publique el paquete y, si quieres, registrar un dominio propio. Todo necesita tu cuenta.

---

## 1. Publicar en PyPI (lo que da el `pip install`)

El nombre **`proteus-browser` está libre en PyPI** (comprobado). El workflow `publish-python.yml` se encarga de todo al crear una Release.

### Configuración única (2 minutos)

1. Entra en <https://pypi.org/manage/account/publishing/> con tu cuenta de PyPI (créala si no la tienes y verifica el correo).
2. En **Add a new pending publisher** elige GitHub y rellena:
   - **PyPI Project Name:** `proteus-browser`
   - **Owner:** `CRAXCAT`
   - **Repository name:** `proteus-browser`
   - **Workflow name:** `publish-python.yml`
   - **Environment name:** `pypi`
3. Guarda. No necesitas tokens ni secretos en GitHub.

### Publicar la versión

1. Sube cualquier cambio pendiente a `main` (el workflow de CI debe estar en verde).
2. En GitHub: **Releases → Draft a new release** → etiqueta `v0.3.0` → *Publish release*.
3. El workflow **Publish to PyPI** construye `sdist` + `wheel` y los sube a PyPI (job `publish`, entorno `pypi`).
4. Comprueba:

```bash
pip install --upgrade proteus-browser
proteus info
proteus profile create demo --os=windows --locale=es-ES
proteus check demo
```

Para nuevas versiones: sube `version` en `pyproject.toml` (y `VERSION` en `src/proteus/config.py`), haz commit, crea una Release con la nueva etiqueta y el workflow publica solo.

### Alternativa manual (sin GitHub Actions)

```bash
pip install build twine
python -m build
twine upload dist/*
```

---

## 2. Web y dominio

- La web ya está desplegada en **https://craxcat.github.io/proteus-browser/** (workflow `pages.yml`, se actualiza al cambiar `site/`).
- Para previsualizarla en local: `python -m http.server 4320 --directory site` → http://127.0.0.1:4320
- **Dominio propio (opcional):** registra uno (Cloudflare Registrar, Porkbun, Namecheap… ~10–15 USD/año: `proteusbrowser.com`, `proteus.sh`…). Con Cloudflare Pages: conecta el repo, *Build command* vacío, *Output directory* `site`, y añade el dominio personalizado. Alternativa: en GitHub Pages → Settings → Pages → Custom domain, y crea el registro CNAME.
- Si cambias de dominio, actualiza `Homepage` en `pyproject.toml` y las URLs de `site/`.

### Waitlist / contacto

La landing no lleva backend. Si quieres un “Join the waitlist” como CamouBrowser: crea un formulario en Buttondown, Formspree o Tally y pega su HTML en `site/index.html`; o un enlace `mailto:hola@tudominio.com`.

---

## 3. Qué ofrece ya la interfaz Python

```python
from proteus.sync_api import Proteus

with Proteus(os="windows", locale="es-ES") as browser:
    page = browser.new_page()
    page.goto("https://example.com")
```

- `Proteus` (síncrono) y `AsyncProteus` (asíncrono), en `proteus.sync_api` / `proteus.async_api`.
- Perfiles efímeros por defecto (huella nueva en cada lanzamiento, limpieza automática), persistentes con `persist=True`, o reutilizando un perfil existente con `profile="id-o-nombre"`.
- `os`, `locale`, `timezone`, `proxy` (URL o dict estilo Playwright), `seed`, `headless`, `executable_path`, `extra_args`.
- Playwright Python normal debajo: la `Page` que devuelve `browser.new_page()` es una `Page` estándar.

Con esto ya tienes el equivalente a `from camoucat.sync_api import Camoucat`, pero con motor Chrome/Chromium y capa stealth.

---

## 4. Dar el salto al motor propio (lo que realmente te diferencia)

Sin el binario parcheado, Proteus es un muy buen lanzador stealth, no un anti-detect de nivel motor. El plan está en `docs/CHROMIUM.md`:

1. Compila Chromium limpio (150–250 GB de disco; en tu `C:` hay ~103 GB libres, así que usa otro disco/máquina o libera espacio).
2. Aplica los parches en C++ por fases: identidad (UA/UA-CH/plataforma/idiomas/timezone), pantalla/hardware/WebGL, canvas/audio, fuentes, dispositivos/WebRTC.
3. Genera un ZIP por versión de Chromium y súbelo a **GitHub Releases** (o a tu servidor).
4. El lanzador ya acepta `executable_path` / `PROTEUS_BROWSER_PATH`: solo hay que apuntarlo al build (y más adelante automatizar la descarga).
5. Firma el ejecutable y publica checksums.
6. Cumple las licencias: Chromium es BSD; si algún día haces un fork de Firefox, su código es MPL 2.0. Tu lanzador sigue siendo MIT.

---

## 5. Confianza, benchmark y comunidad

- Publica un benchmark propio solo si puedes reproducirlo (por ejemplo, resultados de tu propio lab en Chrome normal vs. Proteus, o frente a detectores públicos). No copies cifras ajenas.
- Mantén `docs/` y la web al día con limitaciones reales.
- Añade `CHANGELOG.md`, plantillas de issues y `SECURITY.md` cuando tengas usuarios.
- Lanza en comunidades de scraping/automatización (Reddit r/webscraping, Hacker News, dev.to, LinkedIn) con contenido útil, no spam.

---

## 6. Monetización opcional (open-core)

El modelo de CamouBrowser: **núcleo open source y gratis + Pro de pago**. Ideas aplicables:

- **Gratis:** lanzador, generador de huellas, lab, builds de Chromium.
- **Pro / patrocinado:** perfiles gestionados en la nube, sincronización de equipos, builds prioritarios, panel de proxies, soporte.
- **Partners:** enlaces de afiliado de proveedores de proxies (dejando claro que son patrocinios).
- **Sponsors:** GitHub Sponsors / Open Collective.

Nada de prometer “indetectable 100 %” ni vender evasión de CAPTCHAs como si fuera magia: la confianza es el activo principal.

---

## 7. Checklist final

- [x] Repo público en GitHub con topics, descripción, CI y docs site en Pages.
- [ ] Trusted Publisher configurado en PyPI (`proteus-browser`, owner `CRAXCAT`, workflow `publish-python.yml`, entorno `pypi`).
- [ ] Release `v0.3.0` publicada → workflow **Publish to PyPI** en verde.
- [ ] `pip install proteus-browser` probado en una carpeta limpia.
- [ ] (Opcional) Dominio propio apuntando a la web.
- [ ] (Siguiente nivel) primer build de Chromium parcheado en GitHub Releases.
