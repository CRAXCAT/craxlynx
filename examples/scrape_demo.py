"""Script de ejemplo para `craxlynx run <perfil> examples/scrape_demo.py [--headless] [--url=https://...]`.

Playwright te entrega `ctx.page` y `ctx.context` ya inicializados con el perfil
(cookies aisladas, proxy, huella aplicada). Usa cualquier API de Playwright con normalidad.
Lo que devuelva `run(ctx)` se imprime como JSON.
"""

import os


def run(ctx):
    page = ctx.page
    target = os.environ.get("DEMO_URL", "https://example.com")

    ctx.log(f"Navegando a {target} …")
    try:
        page.goto(target, wait_until="domcontentloaded", timeout=30000)
    except Exception as exc:  # noqa: BLE001
        ctx.log(f"No se pudo navegar ({str(exc).splitlines()[0]}). Se muestran solo los datos locales.")

    data = page.evaluate("""async () => {
      const canvas = document.createElement('canvas');
      canvas.width = 120; canvas.height = 40;
      const ctx = canvas.getContext('2d');
      ctx.fillStyle = '#7c5cff'; ctx.fillRect(0, 0, 120, 40);
      ctx.fillStyle = '#fff'; ctx.font = '16px sans-serif'; ctx.fillText('demo', 8, 26);

      let webgl = null;
      try {
        const gl = document.createElement('canvas').getContext('webgl');
        const ext = gl.getExtension('WEBGL_debug_renderer_info');
        webgl = ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER);
      } catch (e) {}

      return {
        title: document.title,
        h1: document.querySelector('h1') ? document.querySelector('h1').textContent.trim() : null,
        webdriver: navigator.webdriver,
        userAgent: navigator.userAgent,
        platform: navigator.platform,
        languages: [...navigator.languages],
        timezone: Intl.DateTimeFormat().resolvedOptions().timeZone,
        hardwareConcurrency: navigator.hardwareConcurrency,
        screen: `${screen.width}x${screen.height}`,
        viewport: `${innerWidth}x${innerHeight}`,
        outer: `${outerWidth}x${outerHeight}`,
        webgl,
        canvasLength: canvas.toDataURL().length,
      };
    }""")

    # Ejemplo: abrir una segunda pestaña en el mismo contexto aislado.
    if os.environ.get("DEMO_SECOND_PAGE") == "1":
        page2 = ctx.context.new_page()
        page2.goto("about:blank")
        ctx.log(f"Segunda pestaña abierta (total: {len(ctx.context.pages)})")

    fp = ctx.fingerprint
    ctx.log(f"Perfil esperado: {fp['os']} / {fp['locale']} / {fp['uaCH']['platform']}")
    return data
