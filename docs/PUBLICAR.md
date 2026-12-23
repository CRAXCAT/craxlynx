# Cómo publicar Proteus (y convertirlo en algo como CamouBrowser)

CamouBrowser (antes Camoufox) parece magia, pero son **tres capas** trabajando juntas:

| Capa | Qué es en CamouBrowser | Qué es en Proteus hoy |
|---|---|---|
| 1. Motor | Chromium/Firefox parcheado y compilado en C++ (Camoucat, Camouwolf) | Chrome/Chromium instalado + capa stealth (Playwright + CDP + init script) |
| 2. Lanzador | Paquetes Python (`pip install camoucat`) y Node (`playwright-core`) | Paquete npm `proteus-browser`, CLI, API JS, dashboard |
| 3. Producto | Web + docs + benchmark + waitlist + Pro de pago | `site/` (landing + docs) listo para desplegar; el resto es esta guía |

Lo que ya tienes en el repositorio:

- `site/` — landing + documentación en inglés, estática, **ya publicada en GitHub Pages**: https://craxcat.github.io/proteus-browser/ (workflow `.github/workflows/pages.yml`). También puede desplegarse en Cloudflare Pages / Netlify / Vercel.
- `LICENSE` (MIT), `.github/workflows/ci.yml` (tests en Windows y Linux), `package.json` preparado para npm (`files`, `bin`, `license`).
- `src/config.js` guarda los datos en `~/.proteus` cuando se instala como paquete global y en `./data` cuando se ejecuta desde el repo.
- Este documento y `docs/CHROMIUM.md` (cómo compilar tu propio Chromium).

> **Lo que no puedo hacer desde aquí:** crear tu cuenta de GitHub, publicar en npm, registrar un dominio ni desplegar la web. Todo eso necesita tus credenciales y decisiones (nombre, dominio, cuenta). Los pasos están abajo para que los hagas tú en unos minutos.

---

## 0. Antes de empezar: decide qué vas a publicar

Sé honesto con el estado real (también lo es la web que te dejé):

- **Hoy:** “Anti-detect automation browser for Playwright (capa stealth + perfiles aislados)”. No pongas “engine-level” ni “100 % indetectable” hasta que exista el binario parcheado.
- **Cuando compiles tu Chromium** (`docs/CHROMIUM.md`): podrás decir “engine-level” con razón y compararte con Camoucat/Camouwolf.
- **Nombre:** el proyecto se llama **Proteus**. Comprueba que el nombre/dominio estén libres antes de invertir en marca (npm, GitHub, dominio).

Las URLs ya apuntan a **https://github.com/CRAXCAT/proteus-browser** (en `site/`, `package.json` y README). Si algún día cambias de usuario o de nombre de repositorio, busca y reemplaza `CRAXCAT/proteus-browser` en esos archivos.

---

## 1. Publicar el código en GitHub

```powershell
cd C:\Users\CRAXCAT\Desktop\BROWSER
git init
git add .
git commit -m "feat: initial Proteus release (launcher, stealth layer, lab, dashboard, docs site)"

# Crea el repositorio vacío en https://github.com/new (por ejemplo proteus-browser)
git remote add origin https://github.com/TU_USUARIO/proteus-browser.git
git branch -M main
git push -u origin main
```

`.gitignore` ya excluye `node_modules/` y `data/` (tus perfiles y cookies **nunca** deben subirse).

En GitHub:

1. **About** → descripción corta, web (tu dominio) y *topics*: `playwright`, `anti-detect`, `stealth`, `browser-automation`, `fingerprinting`, `privacy`, `scraping`.
2. **Releases** → crea una etiqueta `v0.1.0` cuando el repo esté presentable.
3. **Actions** → el workflow de CI se ejecuta solo en cada push (Windows + Linux).
4. Añade capturas del dashboard y del laboratorio al README (puedes hacerlas con `npm run dashboard` y el propio Chrome).

---

## 2. Publicar la web (landing + docs)

La web está en `site/` y es 100 % estática (sin build). Para previsualizarla:

```powershell
npm run site        # http://127.0.0.1:4320
```

Opciones de hosting gratuito (elige una):

- **Cloudflare Pages** (recomendado): conecta el repo → *Build command*: vacío → *Output directory*: `site`. También puedes desplegar sin conectar el repo: `npx wrangler pages deploy site`.
- **Netlify**: *Publish directory*: `site`.
- **Vercel**: proyecto estático con *Output Directory* `site`.
- **GitHub Pages**: publica la carpeta `site/` con una Action (`actions/deploy-pages`), ya que Pages solo permite `/` o `/docs` desde rama.

### Dominio propio

1. Registra un dominio (Cloudflare Registrar, Porkbun, Namecheap… ~10–15 USD/año): por ejemplo `proteusbrowser.com`, `proteus.sh`, `getproteus.dev`.
2. En Cloudflare Pages / Netlify añade el dominio personalizado y sigue las instrucciones DNS.
3. Actualiza las URLs de `package.json` y, si quieres, añade `sitemap.xml` y `robots.txt` en `site/`.

### Waitlist / contacto

La landing no lleva backend. Si quieres un “Join the waitlist” como CamouBrowser:

- Crea un formulario en **Buttondown**, **Formspree** o **Tally** y pega el HTML del formulario en `site/index.html`.
- O un enlace `mailto:hola@tudominio.com`.

---

## 3. Publicar en npm

Comprueba que el nombre esté libre:

```powershell
npm view proteus-browser
```

Si no está libre, usa un paquete con ámbito: cambia `"name"` en `package.json` a `"@tu-usuario/proteus-browser"` y el comando de instalación a `npm install -g @tu-usuario/proteus-browser` (el binario sigue siendo `proteus`).

Antes de publicar, revisa qué se subirá:

```powershell
npm pack --dry-run
```

Solo deben aparecer `src/`, `examples/`, `docs/`, `README.md`, `LICENSE` y `package.json` (nada de `data/` ni `tests/`).

```powershell
npm login
npm publish --access public
```

Después:

```powershell
npm install -g proteus-browser
proteus info
proteus profile create demo --os=windows --locale=es-ES
proteus check demo
```

Para nuevas versiones:

```powershell
npm version patch        # o minor / major
git push --follow-tags
npm publish
```

Notas:

- El README en español es la portada del paquete en npm. Si quieres alcance internacional, añade un `README.en.md` y enlázalo arriba.
- Si algún día incluyes el binario de tu Chromium, **no lo metas en el paquete npm** (pesa cientos de MB): descárgalo en la primera ejecución desde GitHub Releases, como hace Playwright con sus navegadores.
- Etiqueta las releases de GitHub con el mismo número de versión.

---

## 4. Interfaz en Python (lo que hace Camoucat con `pip install`)

Camoucat se adopta masivamente porque muchos scrapers usan Playwright en Python. Para tener algo equivalente:

- Crea un paquete `proteus` en PyPI con API síncrona y asíncrona, por ejemplo:
  `from proteus.sync_api import Proteus` → `with Proteus(os="windows", locale="es-ES", proxy=...) as browser: page = browser.new_page()`.
- Por debajo puede hablar con este mismo motor: o bien un pequeño puente Node (`proteus serve --cdp`) que lancé el perfil y exponga el endpoint CDP para que Playwright Python se conecte con `connect_over_cdp`, o bien portar la lógica de lanzamiento a Python.
- Publícalo con `twine upload dist/*` (nombre libre en PyPI, por ejemplo `proteus-browser`).
- Pídelo si quieres que lo construya: es el siguiente paso técnico natural para parecerse a CamouBrowser.

---

## 5. Dar el salto al motor propio (lo que realmente te diferencia)

Sin el binario parcheado, Proteus es “un buen launcher stealth”, no un anti-detect de nivel motor. El plan está en `docs/CHROMIUM.md`:

1. Compila Chromium limpio (150–250 GB de disco; en tu `C:` hay ~103 GB libres, así que usa otro disco/máquina o libera espacio).
2. Aplica los parches en C++ por fases: identidad (UA/UA-CH/plataforma/idiomas/timezone), pantalla/hardware/WebGL, canvas/audio, fuentes, dispositivos/WebRTC.
3. Crea un pipeline que genere un ZIP por versión de Chromium y súbelo a **GitHub Releases** (o a tu servidor).
4. Haz que el launcher lo descargue/verifique y lo use como `executablePath` (ya está soportado).
5. Firma el ejecutable (evita SmartScreen) y publica checksums.
6. Cumple las licencias: Chromium es BSD; si algún día haces un fork de Firefox, su código es MPL 2.0. Tu launcher sigue siendo MIT.

Mientras tanto, la web ya separa con honestidad “launcher layer” (hoy) de “engine layer” (roadmap).

---

## 6. Confianza, benchmark y comunidad

Lo que hace creíble a CamouBrowser no es solo el binario: son las **pruebas reproducibles**.

- Publica un benchmark propio solo si puedes reproducirlo: por ejemplo, el porcentaje de detección de tu propio lab en Chrome normal vs. Proteus, o una comparativa frente a detectores públicos. No copies cifras ajenas.
- Mantén `docs/` al día con limitaciones reales (ya hay una tabla honesta en la web y en el README).
- Añade `CHANGELOG.md`, plantillas de issues y una política de seguridad (`SECURITY.md`) cuando tengas usuarios.
- Licencia MIT + guía de contribución (`CONTRIBUTING.md` ya incluida).
- Lanza en comunidades de scraping/automatización (Reddit r/webscraping, Hacker News, dev.to, LinkedIn) con contenido útil, no spam.

---

## 7. Monetización opcional (open-core)

El modelo de CamouBrowser: **núcleo open source y gratis + Pro de pago**. Ideas aplicables:

- **Gratis:** launcher, generador de huellas, lab, builds de Chromium.
- **Pro / patrocinado:** perfiles gestionados en la nube, sincronización de equipos, builds prioritarios, panel de proxies, soporte.
- **Partners:** enlaces de afiliado de proveedores de proxies (dejando claro que son patrocinios).
- **Sponsors:** GitHub Sponsors / Open Collective.

Nada de prometer “indetectable 100 %” ni vender evasión de CAPTCHAs como si fuera magia: la confianza es el activo principal.

---

## 8. Checklist final

- [x] URLs apuntando a `github.com/CRAXCAT/proteus-browser` en `site/`, `package.json` y README.
- [ ] Repo en GitHub con topics, descripción y CI en verde.
- [ ] Web desplegada (Cloudflare Pages/Netlify/Vercel) con dominio propio (opcional).
- [ ] `npm pack --dry-run` limpio y `npm publish` hecho.
- [ ] `npm install -g proteus-browser` probado en una carpeta limpia.
- [ ] Release `v0.1.0` etiquetada en GitHub.
- [ ] README con capturas y enlace a la web.
- [ ] (Siguiente nivel) interfaz Python publicada en PyPI.
- [ ] (Siguiente nivel) primer build de Chromium parcheado en GitHub Releases.
