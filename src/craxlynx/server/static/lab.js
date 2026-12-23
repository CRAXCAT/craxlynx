/* CraxLynx Lab · ejecuta comprobaciones de coherencia de la huella en el navegador */
(async () => {
  'use strict';

  const expected = window.__EXPECTED__ || null;
  const fp = expected ? expected.fingerprint : null;
  const navHeaders = window.__NAV_HEADERS__ || {};
  const checks = [];
  const raw = {};

  const fmt = (value) => (typeof value === 'string' ? value : JSON.stringify(value));
  const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);

  function add(section, name, status, actual, expectedValue, hint) {
    const check = { section, name, status };
    if (actual !== undefined && actual !== null) check.actual = fmt(actual);
    if (expectedValue !== undefined && expectedValue !== null) check.expected = fmt(expectedValue);
    if (hint) check.hint = hint;
    checks.push(check);
  }

  function expect(section, name, actual, expectedValue, options = {}) {
    const ok = options.compare ? options.compare(actual, expectedValue) : same(actual, expectedValue);
    const display = options.display || ((v) => fmt(v));
    add(section, name, ok ? 'ok' : 'fail', display(actual), ok ? undefined : display(expectedValue), options.hint);
  }

  const expectInfo = (section, name, actual) => add(section, name, 'info', actual);

  // ------------------------------------------------------------ utilidades
  const hashString = (str) => {
    let h = 2166136261 >>> 0;
    for (let i = 0; i < str.length; i += 1) {
      h ^= str.charCodeAt(i);
      h = Math.imul(h, 16777619);
    }
    return (h >>> 0).toString(16).padStart(8, '0');
  };

  try {
    // ---------------------------------------------------------- identidad
    const webdriver = navigator.webdriver;
    const plugins = Array.from(navigator.plugins || []).map((p) => p.name);
    const mimeTypes = Array.from(navigator.mimeTypes || []).map((m) => m.type);
    const uaDataLow = navigator.userAgentData
      ? { brands: navigator.userAgentData.brands.map((b) => ({ brand: b.brand, version: b.version })), mobile: navigator.userAgentData.mobile, platform: navigator.userAgentData.platform }
      : null;
    let uaDataHigh = null;
    if (navigator.userAgentData) {
      try {
        uaDataHigh = await navigator.userAgentData.getHighEntropyValues([
          'architecture', 'bitness', 'formFactors', 'fullVersionList', 'model', 'platformVersion', 'uaFullVersion', 'wow64',
        ]);
      } catch { /* ignore */ }
    }

    // ---------------------------------------------------- pantalla/ventana
    const screenNow = {
      width: screen.width,
      height: screen.height,
      availWidth: screen.availWidth,
      availHeight: screen.availHeight,
      colorDepth: screen.colorDepth,
      pixelDepth: screen.pixelDepth,
      dpr: window.devicePixelRatio,
      innerWidth: window.innerWidth,
      innerHeight: window.innerHeight,
      outerWidth: window.outerWidth,
      outerHeight: window.outerHeight,
    };

    // ------------------------------------------------------------- WebGL
    let gl = null;
    try {
      const canvas = document.createElement('canvas');
      const ctx = canvas.getContext('webgl') || canvas.getContext('experimental-webgl');
      if (ctx) {
        const ext = ctx.getExtension('WEBGL_debug_renderer_info');
        gl = {
          vendor: ctx.getParameter(ctx.VENDOR),
          renderer: ctx.getParameter(ctx.RENDERER),
          unmaskedVendor: ext ? ctx.getParameter(ext.UNMASKED_VENDOR_WEBGL) : null,
          unmaskedRenderer: ext ? ctx.getParameter(ext.UNMASKED_RENDERER_WEBGL) : null,
        };
      }
    } catch { /* ignore */ }

    // ------------------------------------------------------------ Canvas
    const drawScene = () => {
      const canvas = document.createElement('canvas');
      canvas.width = 240;
      canvas.height = 64;
      const ctx = canvas.getContext('2d');
      const gradient = ctx.createLinearGradient(0, 0, 240, 64);
      gradient.addColorStop(0, '#ff7a18');
      gradient.addColorStop(1, '#5b4bff');
      ctx.fillStyle = gradient;
      ctx.fillRect(0, 0, 240, 64);
      ctx.fillStyle = '#ffffff';
      ctx.font = '600 22px "Segoe UI", Arial, sans-serif';
      ctx.fillText('CraxLynx Lab', 14, 40);
      ctx.beginPath();
      ctx.arc(210, 32, 16, 0, Math.PI * 2);
      ctx.fillStyle = 'rgba(255,255,255,0.35)';
      ctx.fill();
      return canvas.toDataURL();
    };
    const canvasA = drawScene();
    const canvasB = drawScene();
    const canvasStable = canvasA === canvasB;

    const solidNoise = (() => {
      const canvas = document.createElement('canvas');
      canvas.width = 24;
      canvas.height = 24;
      const ctx = canvas.getContext('2d');
      ctx.fillStyle = 'rgb(120,130,140)';
      ctx.fillRect(0, 0, 24, 24);
      const data = ctx.getImageData(0, 0, 24, 24).data;
      const base = [120, 130, 140];
      let changed = 0;
      let maxDelta = 0;
      for (let i = 0; i < data.length; i += 4) {
        for (let ch = 0; ch < 3; ch += 1) {
          const delta = Math.abs(data[i + ch] - base[ch]);
          if (delta > 0) { changed += 1; if (delta > maxDelta) maxDelta = delta; }
        }
      }
      return { changed, maxDelta };
    })();

    // ------------------------------------------------------------- Audio
    const audioSum = async () => {
      const ctx = new OfflineAudioContext(1, 6000, 44100);
      const osc = ctx.createOscillator();
      osc.type = 'triangle';
      osc.frequency.value = 440;
      const comp = ctx.createDynamicsCompressor();
      comp.threshold.value = -50;
      comp.ratio.value = 12;
      comp.knee.value = 40;
      comp.attack.value = 0;
      comp.release.value = 0.25;
      osc.connect(comp);
      comp.connect(ctx.destination);
      osc.start(0);
      const buffer = await ctx.startRendering();
      const data = buffer.getChannelData(0);
      let sum = 0;
      for (let i = 0; i < data.length; i += 1) sum += Math.abs(data[i]);
      return sum;
    };
    let audioA = null;
    let audioB = null;
    try {
      audioA = await audioSum();
      audioB = await audioSum();
    } catch { /* ignore */ }

    // -------------------------------------------------------- dispositivos
    let devices = [];
    try {
      devices = (await navigator.mediaDevices.enumerateDevices()).map((d) => ({ kind: d.kind, deviceId: d.deviceId, groupId: d.groupId, label: d.label }));
    } catch { /* ignore */ }
    let notificationPermission = null;
    let permissionState = null;
    try {
      notificationPermission = typeof Notification !== 'undefined' ? Notification.permission : null;
      permissionState = (await navigator.permissions.query({ name: 'notifications' })).state;
    } catch { /* ignore */ }

    // ----------------------------------------------------------- cabeceras
    const fetchInfo = await fetch('/api/echo', { cache: 'no-store' }).then((r) => r.json()).catch(() => null);
    const fetchHeaders = fetchInfo ? fetchInfo.headers : {};

    raw.expected = fp ? { id: expected.id, name: expected.name, fingerprint: fp } : null;
    raw.navigator = {
      userAgent: navigator.userAgent,
      platform: navigator.platform,
      webdriver,
      language: navigator.language,
      languages: Array.from(navigator.languages || []),
      hardwareConcurrency: navigator.hardwareConcurrency,
      deviceMemory: navigator.deviceMemory,
      maxTouchPoints: navigator.maxTouchPoints,
      vendor: navigator.vendor,
      plugins,
      mimeTypes,
      uaDataLow,
      uaDataHigh,
    };
    raw.intl = {
      timezone: Intl.DateTimeFormat().resolvedOptions().timeZone,
      locale: Intl.DateTimeFormat().resolvedOptions().locale,
      offsetMinutes: new Date().getTimezoneOffset(),
    };
    raw.screen = screenNow;
    raw.webgl = gl;
    raw.canvas = {
      stable: canvasStable,
      hash: hashString(canvasA),
      length: canvasA.length,
      dataUrl: canvasA,
      solidNoise,
    };
    raw.audio = { sumA: audioA, sumB: audioB, stable: audioA === audioB };
    raw.devices = devices;
    raw.permissions = { notificationPermission, permissionState };
    raw.headers = { navigation: navHeaders, fetch: fetchHeaders };
    raw.window = { chrome: typeof window.chrome, dpr: window.devicePixelRatio };

    // ========================================================== checks
    const h = (name) => navHeaders[name];

    if (fp) {
      // Identidad
      expect('Identidad', 'navigator.webdriver es false', webdriver, false);
      expect('Identidad', 'User-Agent (JS)', navigator.userAgent, fp.userAgent);
      expect('Identidad', 'Plataforma (navigator.platform)', navigator.platform, fp.platform);
      expect('Identidad', 'Idiomas (navigator.languages)', Array.from(navigator.languages || []), fp.languages);
      expect('Identidad', 'hardwareConcurrency', navigator.hardwareConcurrency, fp.hardwareConcurrency);
      expect('Identidad', 'deviceMemory', navigator.deviceMemory, fp.deviceMemory);
      expect('Identidad', 'Visor de PDF en plugins', plugins.includes('PDF Viewer'), true, { display: (v) => (v ? 'PDF Viewer presente' : 'ausente') });
      expect('Identidad', 'Tipo MIME application/pdf', mimeTypes.includes('application/pdf'), true, { display: (v) => (v ? 'presente' : 'ausente') });
      add('Identidad', 'Plugins declarados', 'info', `${plugins.length}: ${plugins.join(', ')}`);

      // Idioma y red (cabeceras de la navegación inicial)
      expect('Idioma y red', 'Zona horaria (Intl)', raw.intl.timezone, fp.timezone);
      expect('Idioma y red', 'Locale (Intl)', raw.intl.locale, fp.locale, {
        compare: (a, b) => String(a).toLowerCase() === String(b).toLowerCase(),
      });
      expect('Idioma y red', 'Cabecera User-Agent', h('user-agent'), fp.userAgent);
      expect('Idioma y red', 'Cabecera Accept-Language', h('accept-language'), fp.languages[0], {
        compare: (a, b) => typeof a === 'string' && a.split(',')[0].trim() === b,
        display: (v) => fmt(v),
      });
      expect('Idioma y red', 'Cabecera Sec-CH-UA-Platform', h('sec-ch-ua-platform'), `"${fp.uaCH.platform}"`);
      expect('Idioma y red', 'Cabecera Sec-CH-UA (marca y versión)', h('sec-ch-ua'), fp.browser.major, {
        compare: (a, b) => typeof a === 'string' && a.includes(`"Google Chrome";v="${b}"`) && a.includes(`"Chromium";v="${b}"`),
        display: (a) => fmt(a),
      });
      expect('Idioma y red', 'Cabecera Sec-CH-UA-Mobile', h('sec-ch-ua-mobile'), '?0');
      expect('Idioma y red', 'Cabecera Accept-Language (fetch)', (fetchHeaders['accept-language'] || '').split(',')[0].trim(), fp.languages[0]);
      expect('Idioma y red', 'Cabecera Sec-CH-UA-Platform (fetch)', fetchHeaders['sec-ch-ua-platform'], `"${fp.uaCH.platform}"`);

      // Client Hints (JS)
      if (uaDataLow && uaDataHigh) {
        expect('Client Hints (JS)', 'userAgentData.platform', uaDataLow.platform, fp.uaCH.platform);
        expect('Client Hints (JS)', 'userAgentData.brands', uaDataLow.brands, fp.uaCH.brands);
        expect('Client Hints (JS)', 'platformVersion', uaDataHigh.platformVersion, fp.uaCH.platformVersion);
        expect('Client Hints (JS)', 'architecture', uaDataHigh.architecture, fp.uaCH.architecture);
        expect('Client Hints (JS)', 'bitness', uaDataHigh.bitness, fp.uaCH.bitness);
        expect('Client Hints (JS)', 'model', uaDataHigh.model, fp.uaCH.model);
        expect('Client Hints (JS)', 'fullVersionList', uaDataHigh.fullVersionList, fp.uaCH.fullVersionList);
        expect('Client Hints (JS)', 'uaFullVersion', uaDataHigh.uaFullVersion, fp.browser.fullVersion);
      } else {
        add('Client Hints (JS)', 'navigator.userAgentData disponible', 'fail', 'ausente');
      }

      // Pantalla
      // El viewport real puede variar ±2 px por el redondeo de ventana del sistema
      // (p. ej. escalado 125 % en Windows); el resto debe coincidir exactamente.
      const dims = (value) => String(value).split('×').map(Number);
      const closeDims = (tolerance) => (a, b) => {
        const [aw, ah] = dims(a);
        const [bw, bh] = dims(b);
        return Math.abs(aw - bw) <= tolerance && Math.abs(ah - bh) <= tolerance;
      };
      expect('Pantalla y ventana', 'Resolución de pantalla', `${screenNow.width}×${screenNow.height}`, `${fp.screen.width}×${fp.screen.height}`);
      expect('Pantalla y ventana', 'Área disponible', `${screenNow.availWidth}×${screenNow.availHeight}`, `${fp.screen.availWidth}×${fp.screen.availHeight}`);
      expect('Pantalla y ventana', 'Viewport interior', `${screenNow.innerWidth}×${screenNow.innerHeight}`, `${fp.screen.innerWidth}×${fp.screen.innerHeight}`, { compare: closeDims(2) });
      expect('Pantalla y ventana', 'Ventana exterior', `${screenNow.outerWidth}×${screenNow.outerHeight}`, `${fp.screen.outerWidth}×${fp.screen.outerHeight}`);
      expect('Pantalla y ventana', 'Profundidad de color', `${screenNow.colorDepth} bits`, `${fp.screen.colorDepth} bits`);
      expect('Pantalla y ventana', 'Device Pixel Ratio', screenNow.dpr, fp.screen.deviceScaleFactor);

      // WebGL
      if (gl) {
        expect('WebGL', 'Renderer sin enmascarar', gl.unmaskedRenderer, fp.webgl.renderer);
        expect('WebGL', 'Vendor sin enmascarar', gl.unmaskedVendor, fp.webgl.vendor);
      } else {
        add('WebGL', 'Contexto WebGL disponible', 'fail', 'no disponible');
      }

      // Dispositivos
      const countKinds = (list) => {
        const counts = { audioinput: 0, audiooutput: 0, videoinput: 0 };
        for (const d of list) counts[d.kind] = (counts[d.kind] || 0) + 1;
        return counts;
      };
      expect('Dispositivos y permisos', 'Dispositivos multimedia', countKinds(devices), countKinds(fp.media.devices));
      expect('Dispositivos y permisos', 'Permiso de notificaciones coherente', permissionState, notificationPermission);

      expectInfo('Dispositivos y permisos', 'Dispositivos enumerados', devices.map((d) => `${d.kind}:${d.deviceId.slice(0, 8)}…`).join(', ') || 'ninguno');
    } else {
      add('Información', 'Laboratorio abierto sin perfil esperado', 'info', 'Abre /lab?profile=<id> para comparar con una huella');
      expectInfo('Identidad', 'User-Agent', navigator.userAgent);
      expectInfo('Identidad', 'Plataforma', navigator.platform);
      expectInfo('Identidad', 'navigator.webdriver', webdriver);
      expectInfo('Idioma y red', 'Timezone / Locale', `${raw.intl.timezone} · ${raw.intl.locale}`);
    }

    // ----------------------------------------- Canvas y audio (siempre)
    expect('Canvas y audio', 'Canvas determinista (misma escena ⇒ mismo toDataURL)', canvasStable, true, { display: (v) => (v ? 'estable' : 'inestable') });
    expect('Canvas y audio', 'Ruido de canvas activo (perturbación ±1 px)', solidNoise.changed > 0 && solidNoise.maxDelta <= 1, true, {
      display: () => (solidNoise.changed > 0 ? `${solidNoise.changed} canales alterados (máx ±${solidNoise.maxDelta})` : 'sin alteraciones'),
      hint: solidNoise.changed > 0 && solidNoise.maxDelta > 1 ? 'La perturbación debería ser de ±1 como máximo.' : undefined,
    });
    expect('Canvas y audio', 'Audio determinista entre renderizados', audioA === audioB && audioA !== null, true, {
      display: () => (audioA === audioB ? `suma=${Number(audioA).toFixed(6)}` : `suma1=${audioA} · suma2=${audioB}`),
    });
    add('Canvas y audio', 'Hash de canvas (FNV-1a)', 'info', hashString(canvasA));
  } catch (err) {
    add('Laboratorio', 'Error ejecutando las comprobaciones', 'fail', String((err && err.message) || err));
  }

  // ------------------------------------------------------------- resumen
  const summary = { ok: 0, fail: 0, warn: 0, info: 0, total: checks.length };
  for (const c of checks) summary[c.status] = (summary[c.status] || 0) + 1;

  const results = {
    profile: expected ? { id: expected.id, name: expected.name } : null,
    checks,
    summary,
    raw,
    finishedAt: new Date().toISOString(),
  };
  window.__labResults = results;

  // ------------------------------------------------------------- render
  try {
    const subtitle = document.getElementById('lab-subtitle');
    subtitle.textContent = expected
      ? `Perfil «${expected.name}» · ${expected.id} · ${expected.fingerprint.os} / ${expected.fingerprint.locale}`
      : 'Sin perfil esperado: solo se muestran datos informativos';

    const verdict = document.getElementById('lab-verdict');
    verdict.innerHTML = '';
    const badge = document.createElement('span');
    badge.className = `badge ${summary.fail === 0 ? 'badge-ok' : 'badge-danger'} lab-badge`;
    badge.textContent = summary.fail === 0 ? '✓ Huella coherente' : `✗ ${summary.fail} incoherencia(s)`;
    verdict.appendChild(badge);

    const summaryEl = document.getElementById('lab-summary');
    summaryEl.innerHTML = '';
    const chips = [
      ['badge-ok', `${summary.ok} OK`],
      ['badge-danger', `${summary.fail} fallos`],
      ['badge-muted', `${summary.warn} avisos`],
      ['badge-muted', `${summary.info} datos`],
    ];
    for (const [cls, text] of chips) {
      const chip = document.createElement('span');
      chip.className = `badge ${cls}`;
      chip.textContent = text;
      summaryEl.appendChild(chip);
    }

    const icons = { ok: '✓', fail: '✗', warn: '!', info: 'i' };
    const body = document.getElementById('lab-body');
    body.innerHTML = '';
    const groups = new Map();
    for (const check of checks) {
      if (!groups.has(check.section)) groups.set(check.section, []);
      groups.get(check.section).push(check);
    }
    for (const [section, list] of groups) {
      const group = document.createElement('section');
      group.className = 'check-group';
      const title = document.createElement('h4');
      title.textContent = section;
      group.appendChild(title);

      for (const check of list) {
        const row = document.createElement('div');
        row.className = `check-row check-${check.status}`;

        const icon = document.createElement('span');
        icon.className = 'check-icon';
        icon.textContent = icons[check.status] || '·';
        row.appendChild(icon);

        const content = document.createElement('div');
        const name = document.createElement('div');
        name.className = 'check-name';
        name.textContent = check.name;
        content.appendChild(name);

        if (check.actual !== undefined) {
          const values = document.createElement('div');
          values.className = 'check-values';
          const actual = document.createElement('code');
          if (check.status === 'fail') actual.className = 'actual-bad';
          actual.textContent = check.actual;
          values.appendChild(actual);
          if (check.status === 'fail' && check.expected !== undefined) {
            values.appendChild(document.createTextNode(' · esperado: '));
            const exp = document.createElement('code');
            exp.className = 'expected';
            exp.textContent = check.expected;
            values.appendChild(exp);
          }
          content.appendChild(values);
        }
        if (check.hint) {
          const hint = document.createElement('div');
          hint.className = 'check-values';
          hint.textContent = check.hint;
          content.appendChild(hint);
        }
        row.appendChild(content);
        group.appendChild(row);
      }
      body.appendChild(group);
    }

    document.getElementById('lab-raw').textContent = JSON.stringify(raw, null, 2);
  } catch (err) {
    // El informe ya está en window.__labResults aunque falle el render.
    console.error('Error renderizando el laboratorio', err);
  } finally {
    window.__labDone = true;
  }
})();
