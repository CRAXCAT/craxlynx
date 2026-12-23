import test, { before, after } from 'node:test';
import assert from 'node:assert/strict';
import http from 'node:http';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { findBrowser } from '../src/browser/find-browser.js';
import { createProfile } from '../src/profiles/store.js';
import { launchProfile } from '../src/browser/launcher.js';
import { runLabCheck } from '../src/lab-check.js';

let browser = null;
try { browser = findBrowser(); } catch { browser = null; }

const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'proteus-int-'));
process.env.PROTEUS_DATA_DIR = tmp;

let server;
let base;
let lastNavHeaders = {};

before(async () => {
  server = http.createServer((req, res) => {
    if (req.url === '/echo') {
      res.writeHead(200, { 'content-type': 'application/json' });
      res.end(JSON.stringify(req.headers));
      return;
    }
    lastNavHeaders = req.headers;
    res.writeHead(200, { 'content-type': 'text/html; charset=utf-8' });
    res.end('<!doctype html><html><head><title>Proteus Test</title></head><body><h1>ok</h1></body></html>');
  });
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
  base = `http://127.0.0.1:${server.address().port}`;
});

after(async () => {
  await new Promise((resolve) => server.close(resolve));
  try { fs.rmSync(tmp, { recursive: true, force: true, maxRetries: 3, retryDelay: 200 }); } catch { /* ignore */ }
});

const noBrowser = !browser && 'No hay Chrome/Chromium instalado en esta máquina';

test('perfil Windows: la huella del navegador coincide con la del perfil', { skip: noBrowser }, async () => {
  const profile = createProfile({
    name: 'win-es',
    os: 'windows',
    locale: 'es-ES',
    timezone: 'Europe/Madrid',
    browserVersion: browser.version.full,
  });
  const fp = profile.fingerprint;
  const run = await launchProfile(profile.id, { headless: true, url: `${base}/` });
  try {
    // Cabeceras reales de la petición de navegación
    assert.equal(lastNavHeaders['user-agent'], fp.userAgent);
    assert.equal(lastNavHeaders['sec-ch-ua-platform'], '"Windows"');
    assert.ok(lastNavHeaders['sec-ch-ua'].includes(`"Google Chrome";v="${fp.browser.major}"`));
    assert.ok(lastNavHeaders['accept-language'].startsWith('es-ES'));

    const out = await run.page.evaluate(async () => {
      const glInfo = (() => {
        const canvas = document.createElement('canvas');
        const gl = canvas.getContext('webgl');
        const ext = gl.getExtension('WEBGL_debug_renderer_info');
        return {
          vendor: gl.getParameter(ext.UNMASKED_VENDOR_WEBGL),
          renderer: gl.getParameter(ext.UNMASKED_RENDERER_WEBGL),
          webkit: gl.getParameter(gl.VENDOR),
          webkitRenderer: gl.getParameter(gl.RENDERER),
        };
      })();

      const uad = await navigator.userAgentData.getHighEntropyValues([
        'architecture', 'bitness', 'formFactors', 'fullVersionList', 'model', 'platformVersion', 'uaFullVersion', 'wow64',
      ]);

      // Ruido de canvas sobre un color sólido
      const canvas = document.createElement('canvas');
      canvas.width = 16;
      canvas.height = 16;
      const ctx = canvas.getContext('2d');
      ctx.fillStyle = 'rgb(120,130,140)';
      ctx.fillRect(0, 0, 16, 16);
      const img = ctx.getImageData(0, 0, 16, 16).data;
      let changed = 0;
      let maxDelta = 0;
      for (let i = 0; i < img.length; i += 4) {
        for (let ch = 0; ch < 3; ch += 1) {
          const delta = Math.abs(img[i + ch] - [120, 130, 140][ch]);
          if (delta > 0) { changed += 1; if (delta > maxDelta) maxDelta = delta; }
        }
      }

      const scene = () => {
        const c = document.createElement('canvas');
        c.width = 200;
        c.height = 50;
        const x = c.getContext('2d');
        const gr = x.createLinearGradient(0, 0, 200, 50);
        gr.addColorStop(0, '#f60');
        gr.addColorStop(1, '#06c');
        x.fillStyle = gr;
        x.fillRect(0, 0, 200, 50);
        x.fillStyle = '#fff';
        x.font = '18px sans-serif';
        x.fillText('Proteus', 10, 30);
        return c.toDataURL();
      };
      const scene1 = scene();
      const scene2 = scene();

      const audioSum = async () => {
        const oc = new OfflineAudioContext(1, 4096, 44100);
        const osc = oc.createOscillator();
        osc.frequency.value = 440;
        const comp = oc.createDynamicsCompressor();
        comp.threshold.value = -50;
        comp.ratio.value = 12;
        osc.connect(comp);
        comp.connect(oc.destination);
        osc.start(0);
        const buffer = await oc.startRendering();
        const data = buffer.getChannelData(0);
        let sum = 0;
        for (let i = 0; i < data.length; i += 1) sum += Math.abs(data[i]);
        return sum;
      };
      const audio1 = await audioSum();
      const audio2 = await audioSum();

      const echo = await (await fetch('/echo')).json();
      const devices = await navigator.mediaDevices.enumerateDevices();

      return {
        webdriver: navigator.webdriver,
        ua: navigator.userAgent,
        platform: navigator.platform,
        languages: [...navigator.languages],
        hc: navigator.hardwareConcurrency,
        dm: navigator.deviceMemory,
        tz: Intl.DateTimeFormat().resolvedOptions().timeZone,
        locale: Intl.DateTimeFormat().resolvedOptions().locale,
        screen: {
          width: screen.width,
          height: screen.height,
          availWidth: screen.availWidth,
          availHeight: screen.availHeight,
          colorDepth: screen.colorDepth,
          dpr: devicePixelRatio,
          innerWidth,
          innerHeight,
          outerWidth,
          outerHeight,
        },
        gl: glInfo,
        uad,
        brands: navigator.userAgentData.brands,
        plugins: [...navigator.plugins].map((p) => p.name),
        mimeCount: navigator.mimeTypes.length,
        canvas: { changed, maxDelta, stable: scene1 === scene2, length: scene1.length },
        audio: { a1: audio1, a2: audio2, stable: audio1 === audio2 },
        devices: devices.map((d) => d.kind),
        deviceIdsStable: (await navigator.mediaDevices.enumerateDevices()).map((d) => d.deviceId),
        echo,
        chrome: typeof window.chrome,
        notif: Notification.permission,
        perm: (await navigator.permissions.query({ name: 'notifications' })).state,
      };
    });

    assert.equal(out.webdriver, false);
    assert.equal(out.ua, fp.userAgent);
    assert.equal(out.platform, fp.platform);
    assert.deepEqual(out.languages, fp.languages);
    assert.equal(out.hc, fp.hardwareConcurrency);
    assert.equal(out.dm, fp.deviceMemory);
    assert.equal(out.tz, fp.timezone);
    assert.equal(out.locale, fp.locale);

    for (const key of ['width', 'height', 'availWidth', 'availHeight', 'colorDepth', 'innerWidth', 'innerHeight', 'outerWidth', 'outerHeight']) {
      assert.equal(out.screen[key], fp.screen[key], `screen.${key}`);
    }
    assert.equal(out.screen.dpr, fp.screen.deviceScaleFactor);

    assert.equal(out.gl.vendor, fp.webgl.vendor);
    assert.equal(out.gl.renderer, fp.webgl.renderer);
    assert.equal(out.gl.webkit, 'WebKit');
    assert.equal(out.gl.webkitRenderer, 'WebKit WebGL');

    // UA-CH de alto y bajo nivel
    assert.deepEqual(out.brands.map((b) => ({ ...b })), fp.uaCH.brands);
    for (const key of ['platform', 'platformVersion', 'architecture', 'bitness', 'model', 'fullVersionList', 'uaFullVersion']) {
      assert.deepEqual(out.uad[key], fp.uaCH[key] ?? fp.browser.fullVersion, `uaData.${key}`);
    }
    assert.equal(out.uad.mobile, false);
    assert.deepEqual(out.uad.formFactors, ['Desktop']);

    // Plugins y MIME
    assert.equal(out.plugins.length, 5);
    assert.ok(out.plugins.includes('PDF Viewer'));
    assert.equal(out.mimeCount, 2);

    // Canvas y audio deterministas + ruido activo
    assert.equal(out.canvas.stable, true);
    assert.ok(out.canvas.changed > 0, 'el ruido de canvas debería alterar algún canal');
    assert.ok(out.canvas.maxDelta <= 1, `la perturbación máxima debería ser ±1, fue ${out.canvas.maxDelta}`);
    assert.equal(out.audio.stable, true, `audio inestable: ${out.audio.a1} vs ${out.audio.a2}`);
    assert.ok(Number.isFinite(out.audio.a1) && out.audio.a1 !== 0);

    // Dispositivos / permisos
    assert.deepEqual(out.devices, fp.media.devices.map((d) => d.kind));
    assert.deepEqual(out.deviceIdsStable, fp.media.devices.map((d) => d.deviceId));
    assert.equal(out.notif, out.perm);

    // Cabeceras de un fetch desde la página
    assert.equal(out.echo['user-agent'], fp.userAgent);
    assert.equal(out.echo['sec-ch-ua-platform'], '"Windows"');
    assert.ok(out.echo['sec-ch-ua'].includes(`"Google Chrome";v="${fp.browser.major}"`));
    assert.equal(out.echo['sec-ch-ua-mobile'], '?0');
    assert.ok(out.echo['accept-language'].startsWith('es-ES'));
    assert.equal(out.chrome, 'object');

    // El perfil no debe haber cambiado su huella (misma versión de navegador)
    assert.deepEqual(run.fingerprint, fp);
  } finally {
    await run.close();
  }
});

test('perfil macOS en host Windows: UA, plataforma, timezone y persistencia de sesión', { skip: noBrowser }, async () => {
  const profile = createProfile({
    name: 'mac-us',
    os: 'macos',
    locale: 'en-US',
    timezone: 'America/New_York',
    browserVersion: browser.version.full,
  });
  const fp = profile.fingerprint;

  let run = await launchProfile(profile.id, { headless: true, url: `${base}/` });
  try {
    assert.equal(lastNavHeaders['sec-ch-ua-platform'], '"macOS"');
    assert.equal(lastNavHeaders['user-agent'], fp.userAgent);

    const first = await run.page.evaluate(async () => {
      localStorage.setItem('proteus-test', 'persistente');
      const uad = await navigator.userAgentData.getHighEntropyValues(['platform', 'architecture', 'platformVersion', 'fullVersionList']);
      return {
        platform: navigator.platform,
        languages: [...navigator.languages],
        tz: Intl.DateTimeFormat().resolvedOptions().timeZone,
        locale: Intl.DateTimeFormat().resolvedOptions().locale,
        uadPlatform: navigator.userAgentData.platform,
        arch: uad.architecture,
        platformVersion: uad.platformVersion,
        webdriver: navigator.webdriver,
        dpr: devicePixelRatio,
      };
    });

    assert.equal(first.platform, 'MacIntel');
    assert.deepEqual(first.languages, ['en-US', 'en']);
    assert.equal(first.tz, 'America/New_York');
    assert.equal(first.locale, 'en-US');
    assert.equal(first.uadPlatform, 'macOS');
    assert.equal(first.arch, fp.uaCH.architecture);
    assert.equal(first.platformVersion, fp.uaCH.platformVersion);
    assert.equal(first.webdriver, false);
    assert.equal(first.dpr, fp.screen.deviceScaleFactor);

    // Las cookies persistentes (con caducidad) sobreviven al cierre; las de sesión
    // sin expires las descarta Chrome al reiniciar, igual que en Chrome normal.
    await run.context.addCookies([{
      name: 'proteus_cookie',
      value: 'ok',
      url: base,
      expires: Math.floor(Date.now() / 1000) + 3600,
    }]);
    await new Promise((resolve) => setTimeout(resolve, 300));
  } finally {
    await run.close();
  }

  // Relanzar el mismo perfil: cookies y localStorage deben persistir
  run = await launchProfile(profile.id, { headless: true, url: `${base}/` });
  try {
    const second = await run.page.evaluate(() => ({
      ls: localStorage.getItem('proteus-test'),
      cookie: document.cookie,
      webdriver: navigator.webdriver,
      platform: navigator.platform,
      tz: Intl.DateTimeFormat().resolvedOptions().timeZone,
    }));
    assert.equal(second.ls, 'persistente');
    assert.match(second.cookie, /proteus_cookie=ok/);
    assert.equal(second.webdriver, false);
    assert.equal(second.platform, 'MacIntel');
    assert.equal(second.tz, 'America/New_York');
  } finally {
    await run.close();
  }
});

test('el laboratorio (check headless) no reporta incoherencias', { skip: noBrowser, timeout: 90000 }, async () => {
  const profile = createProfile({
    name: 'lab-linux',
    os: 'linux',
    locale: 'pt-BR',
    browserVersion: browser.version.full,
  });
  const report = await runLabCheck(profile.id);
  const failed = report.results.checks.filter((c) => c.status === 'fail');
  assert.deepEqual(failed, [], `Fallos del laboratorio: ${JSON.stringify(failed, null, 2)}`);
  assert.ok(report.results.summary.ok >= 30, `Se esperaban al menos 30 comprobaciones OK, hubo ${report.results.summary.ok}`);
  assert.equal(report.results.summary.total, report.results.checks.length);
});
