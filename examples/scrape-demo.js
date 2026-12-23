/**
 * Script de ejemplo para `proteus run <perfil> examples/scrape-demo.js [--headless] [--url=https://...]`
 *
 * Playwright te entrega `context` y `page` ya inicializados con el perfil
 * (cookies aisladas, proxy, huella aplicada). Aquí puedes usar cualquier API
 * de Playwright normalmente.
 */
export default async function run({ page, context, fingerprint, log }) {
  const target = process.env.DEMO_URL || 'https://example.com';

  log(`Navegando a ${target} …`);
  try {
    await page.goto(target, { waitUntil: 'domcontentloaded', timeout: 30000 });
  } catch (err) {
    log(`No se pudo navegar (${String(err.message).split('\n')[0]}). Se muestran solo los datos locales.`);
  }

  const data = await page.evaluate(async () => {
    const canvas = document.createElement('canvas');
    canvas.width = 120;
    canvas.height = 40;
    const ctx = canvas.getContext('2d');
    ctx.fillStyle = '#7c5cff';
    ctx.fillRect(0, 0, 120, 40);
    ctx.fillStyle = '#fff';
    ctx.font = '16px sans-serif';
    ctx.fillText('demo', 8, 26);

    let webgl = null;
    try {
      const gl = document.createElement('canvas').getContext('webgl');
      const ext = gl.getExtension('WEBGL_debug_renderer_info');
      webgl = ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER);
    } catch { /* sin WebGL */ }

    return {
      title: document.title,
      h1: document.querySelector('h1')?.textContent?.trim() ?? null,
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
  });

  // Ejemplo: abrir una segunda pestaña en el mismo contexto aislado.
  if (process.env.DEMO_SECOND_PAGE === '1') {
    const page2 = await context.newPage();
    await page2.goto('about:blank');
    log(`Segunda pestaña abierta (total: ${context.pages().length})`);
  }

  log(`Perfil esperado: ${fingerprint.os} / ${fingerprint.locale} / ${fingerprint.uaCH.platform}`);
  return data;
}
