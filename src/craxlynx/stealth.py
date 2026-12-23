"""Script de sigilo inyectado en cada frame antes del JavaScript de la página.

El cuerpo de ``STEALTH_FUNCTION`` es JavaScript autocontenido (no referencia nada
fuera de la función). Se inyecta con ``context.add_init_script`` y se ejecuta
también en la página inicial ya cargada.
"""

from __future__ import annotations

import json
from typing import Any, Mapping


def build_stealth_source(fingerprint: Mapping[str, Any]) -> str:
    """Devuelve el script JS a inyectar para una huella concreta."""
    payload = json.dumps(fingerprint, ensure_ascii=True)
    return f"({STEALTH_FUNCTION.strip()})({payload});"


STEALTH_FUNCTION = r'''
function stealthInit(fp) {
  'use strict';
  const w = window;

  // ---------------------------------------------------------------- utilidades
  const defineGetter = (targets, prop, getter) => {
    for (const target of targets) {
      if (!target) continue;
      try {
        const desc = Object.getOwnPropertyDescriptor(target, prop);
        if (desc && desc.configurable === false) continue;
        Object.defineProperty(target, prop, { get: getter, configurable: true, enumerable: true });
        return true;
      } catch {
        /* probamos el siguiente objetivo */
      }
    }
    return false;
  };

  const defineValue = (target, prop, value) => {
    try {
      const desc = Object.getOwnPropertyDescriptor(target, prop);
      if (desc && desc.configurable === false) return false;
      Object.defineProperty(target, prop, { value, configurable: true, writable: true, enumerable: false });
      return true;
    } catch {
      return false;
    }
  };

  const wrap = (target, prop, factory) => {
    try {
      const original = target && target[prop];
      if (typeof original !== 'function') return false;
      return defineValue(target, prop, factory(original));
    } catch {
      return false;
    }
  };

  const mulberry32 = (seed) => {
    let a = seed >>> 0;
    return () => {
      a = (a + 0x6d2b79f5) | 0;
      let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  };

  // --------------------------------------------------------------- navigator
  const navProto = w.Navigator ? Navigator.prototype : null;
  if (navProto) {
    defineGetter([navProto], 'webdriver', () => false);
    defineGetter([navProto], 'userAgent', () => fp.userAgent);
    defineGetter([navProto], 'appVersion', () => fp.userAgent.replace(/^Mozilla\//, ''));
    defineGetter([navProto], 'language', () => fp.languages[0]);
    defineGetter([navProto], 'languages', () => fp.languages.slice());
    defineGetter([navProto], 'platform', () => fp.platform);
    defineGetter([navProto], 'hardwareConcurrency', () => fp.hardwareConcurrency);
    defineGetter([navProto], 'deviceMemory', () => fp.deviceMemory);
    defineGetter([navProto], 'maxTouchPoints', () => 0);
    defineGetter([navProto], 'vendor', () => 'Google Inc.');
    defineGetter([navProto], 'vendorSub', () => '');
    defineGetter([navProto], 'productSub', () => '20030107');
    defineGetter([navProto], 'product', () => 'Gecko');
    defineGetter([navProto], 'appName', () => 'Netscape');
    defineGetter([navProto], 'appCodeName', () => 'Mozilla');
    defineGetter([navProto], 'doNotTrack', () => fp.doNotTrack ?? null);
    defineGetter([navProto], 'globalPrivacyControl', () => false);
  }

  // ------------------------------------------------------ plugins / mimeTypes
  try {
    const pluginProto = w.Plugin ? Plugin.prototype : Object.prototype;
    const mimeProto = w.MimeType ? MimeType.prototype : Object.prototype;
    const pluginArrayProto = w.PluginArray ? PluginArray.prototype : Object.prototype;
    const mimeArrayProto = w.MimeTypeArray ? MimeTypeArray.prototype : Object.prototype;

    const pluginNames = ['PDF Viewer', 'Chrome PDF Viewer', 'Chromium PDF Viewer', 'Microsoft Edge PDF Viewer', 'WebKit built-in PDF'];
    const mimeDefs = [
      { type: 'application/pdf', suffixes: 'pdf' },
      { type: 'text/pdf', suffixes: 'pdf' },
    ];

    const mimeObjects = mimeDefs.map((def) => {
      const mime = Object.create(mimeProto);
      Object.defineProperties(mime, {
        type: { value: def.type, enumerable: true },
        suffixes: { value: def.suffixes, enumerable: true },
        description: { value: 'Portable Document Format', enumerable: true },
        enabledPlugin: { value: null, writable: true, enumerable: true },
      });
      return mime;
    });

    const plugins = pluginNames.map((name) => {
      const plugin = Object.create(pluginProto);
      Object.defineProperties(plugin, {
        name: { value: name, enumerable: true },
        filename: { value: 'internal-pdf-viewer', enumerable: true },
        description: { value: 'Portable Document Format', enumerable: true },
        0: { value: mimeObjects[0], enumerable: true },
        length: { value: 1 },
      });
      Object.defineProperties(plugin, {
        item: { value: (i) => (Number(i) === 0 ? mimeObjects[0] : null) },
        namedItem: { value: (n) => (mimeDefs.some((m) => m.type === n) ? mimeObjects[0] : null) },
      });
      return plugin;
    });
    mimeObjects.forEach((mime) => { mime.enabledPlugin = plugins[0]; });

    const pluginsArray = Object.create(pluginArrayProto);
    plugins.forEach((plugin, i) => {
      Object.defineProperty(pluginsArray, i, { value: plugin, enumerable: true });
    });
    Object.defineProperties(pluginsArray, {
      length: { value: plugins.length },
      item: { value: (i) => plugins[Number(i)] || null },
      namedItem: { value: (n) => plugins.find((p) => p.name === n) || null },
      refresh: { value: () => {} },
    });

    const mimeArray = Object.create(mimeArrayProto);
    mimeObjects.forEach((mime, i) => {
      Object.defineProperty(mimeArray, i, { value: mime, enumerable: true });
    });
    Object.defineProperties(mimeArray, {
      length: { value: mimeObjects.length },
      item: { value: (i) => mimeObjects[Number(i)] || null },
      namedItem: { value: (n) => mimeObjects.find((m) => m.type === n) || null },
    });

    defineGetter([navProto], 'plugins', () => pluginsArray);
    defineGetter([navProto], 'mimeTypes', () => mimeArray);
  } catch {
    /* sin parche de plugins */
  }

  // ---------------------------------------------------------- navigator.userAgentData
  try {
    const copyBrands = (list) => list.map((b) => ({ brand: b.brand, version: b.version }));
    class NavigatorUAData {
      get brands() { return copyBrands(fp.uaCH.brands); }
      get mobile() { return fp.uaCH.mobile; }
      get platform() { return fp.uaCH.platform; }
      getHighEntropyValues(hints) {
        const out = { brands: copyBrands(fp.uaCH.brands), mobile: fp.uaCH.mobile, platform: fp.uaCH.platform };
        const requested = hints == null ? [] : Array.from(hints);
        const values = {
          architecture: fp.uaCH.architecture,
          bitness: fp.uaCH.bitness,
          formFactors: ['Desktop'],
          fullVersionList: copyBrands(fp.uaCH.fullVersionList),
          model: fp.uaCH.model,
          platformVersion: fp.uaCH.platformVersion,
          uaFullVersion: fp.browser.fullVersion,
          wow64: fp.uaCH.wow64,
        };
        for (const key of Object.keys(values)) {
          if (requested.includes(key)) out[key] = values[key];
        }
        return Promise.resolve(out);
      }
      toJSON() {
        return { brands: copyBrands(fp.uaCH.brands), mobile: fp.uaCH.mobile, platform: fp.uaCH.platform };
      }
    }
    try {
      Object.defineProperty(NavigatorUAData.prototype, Symbol.toStringTag, { value: 'NavigatorUAData' });
    } catch { /* ignore */ }
    const uaData = new NavigatorUAData();
    defineGetter([navProto], 'userAgentData', () => uaData);
  } catch {
    /* sin parche de userAgentData */
  }

  // -------------------------------------------------------------- dispositivos
  try {
    const md = navigator.mediaDevices;
    if (md && fp.media && Array.isArray(fp.media.devices)) {
      wrap(md, 'enumerateDevices', () => () =>
        Promise.resolve(fp.media.devices.map((d) => ({
          deviceId: d.deviceId,
          kind: d.kind,
          label: d.label,
          groupId: d.groupId,
        }))));
    }
  } catch {
    /* sin parche de mediaDevices */
  }

  // ------------------------------------------------------------------ pantalla
  try {
    const sc = fp.screen;
    const screenTargets = [w.Screen ? Screen.prototype : null, w.screen];
    defineGetter(screenTargets, 'width', () => sc.width);
    defineGetter(screenTargets, 'height', () => sc.height);
    defineGetter(screenTargets, 'availWidth', () => sc.availWidth);
    defineGetter(screenTargets, 'availHeight', () => sc.availHeight);
    defineGetter(screenTargets, 'availTop', () => sc.availTop || 0);
    defineGetter(screenTargets, 'availLeft', () => sc.availLeft || 0);
    defineGetter(screenTargets, 'colorDepth', () => sc.colorDepth);
    defineGetter(screenTargets, 'pixelDepth', () => sc.pixelDepth);

    defineGetter([w], 'outerWidth', () => sc.outerWidth);
    defineGetter([w], 'outerHeight', () => sc.outerHeight);
    defineGetter([w], 'screenX', () => 0);
    defineGetter([w], 'screenY', () => 0);
    defineGetter([w], 'screenLeft', () => 0);
    defineGetter([w], 'screenTop', () => 0);
    defineGetter([w, w.Window ? Window.prototype : null], 'devicePixelRatio', () => sc.deviceScaleFactor);

    if (w.screen && w.screen.orientation && w.ScreenOrientation) {
      defineGetter([ScreenOrientation.prototype, w.screen.orientation], 'type', () => 'landscape-primary');
      defineGetter([ScreenOrientation.prototype, w.screen.orientation], 'angle', () => 0);
    }
  } catch {
    /* sin parche de pantalla */
  }

  // -------------------------------------------------------------------- WebGL
  const patchGl = (proto) => {
    if (!proto) return;
    wrap(proto, 'getParameter', (orig) => function getParameter(param) {
      switch (param) {
        case 37445: return fp.webgl.vendor;      // UNMASKED_VENDOR_WEBGL
        case 37446: return fp.webgl.renderer;    // UNMASKED_RENDERER_WEBGL
        case 7936: return 'WebKit';              // VENDOR
        case 7937: return 'WebKit WebGL';        // RENDERER
        default: return orig.apply(this, arguments);
      }
    });
  };
  try {
    patchGl(w.WebGLRenderingContext && WebGLRenderingContext.prototype);
    patchGl(w.WebGL2RenderingContext && WebGL2RenderingContext.prototype);
  } catch {
    /* sin parche de WebGL */
  }

  // ------------------------------------------------------------------- Canvas
  const canvasCfg = fp.canvas || {};
  const canvasEnabled = canvasCfg.enabled !== false;
  const canvasSeed = (canvasCfg.seed || 0) >>> 0;

  const hashBytes = (data, init) => {
    let h = init >>> 0;
    const len = data.length;
    const step = len > 4096 ? Math.floor(len / 2048) : 1;
    for (let i = 0; i < len; i += step) {
      h ^= data[i];
      h = Math.imul(h, 16777619);
    }
    return h >>> 0;
  };

  /** Ruido determinista ligado al contenido: misma imagen => mismo resultado. */
  const perturbImage = (data, width, height) => {
    if (!canvasEnabled || !data || !data.length) return;
    const pixels = Math.floor(data.length / 4);
    if (pixels <= 0) return;
    let h = (canvasSeed ^ Math.imul(width | 0, 0x9e3779b1) ^ Math.imul(height | 0, 0x85ebca6b)) >>> 0;
    h = hashBytes(data, h);
    const rand = mulberry32(h);
    const count = Math.min(pixels * 3, 8 + Math.floor(rand() * 12));
    // Cada celda (píxel, canal) se perturba como máximo una vez: el delta siempre es ±1,
    // nunca ±2 por colisión de dos elecciones aleatorias sobre el mismo canal.
    const used = new Set();
    let applied = 0;
    let guard = 0;
    while (applied < count && guard < count * 8) {
      guard += 1;
      const px = Math.floor(rand() * pixels);
      const channel = Math.floor(rand() * 3);
      const key = px * 3 + channel;
      if (used.has(key)) continue;
      used.add(key);
      const delta = rand() < 0.5 ? -1 : 1;
      const off = px * 4 + channel;
      const value = data[off] + delta;
      data[off] = value < 0 ? 0 : value > 255 ? 255 : value;
      applied += 1;
    }
  };

  const patch2d = (proto) => {
    if (!proto) return;
    wrap(proto, 'getImageData', (orig) => function getImageData() {
      const result = orig.apply(this, arguments);
      try {
        perturbImage(result.data, result.width, result.height);
      } catch { /* ignore */ }
      return result;
    });
  };
  try {
    patch2d(w.CanvasRenderingContext2D && CanvasRenderingContext2D.prototype);
    patch2d(w.OffscreenCanvasRenderingContext2D && OffscreenCanvasRenderingContext2D.prototype);
  } catch { /* ignore */ }

  const perturbedCopy = (source) => {
    const width = source.width;
    const height = source.height;
    if (!width || !height) return null;
    const copy = document.createElement('canvas');
    copy.width = width;
    copy.height = height;
    const ctx = copy.getContext('2d', { willReadFrequently: true });
    if (!ctx) return null;
    ctx.drawImage(source, 0, 0);
    const img = ctx.getImageData(0, 0, width, height); // ya pasa por el parche
    ctx.putImageData(img, 0, 0);
    return copy;
  };

  try {
    if (w.HTMLCanvasElement) {
      const cproto = HTMLCanvasElement.prototype;
      wrap(cproto, 'toDataURL', (orig) => function toDataURL() {
        try {
          const copy = perturbedCopy(this);
          if (copy) return orig.apply(copy, arguments);
        } catch { /* canvas contaminado u otro error */ }
        return orig.apply(this, arguments);
      });
      wrap(cproto, 'toBlob', (orig) => function toBlob() {
        try {
          const copy = perturbedCopy(this);
          if (copy) return orig.apply(copy, arguments);
        } catch { /* canvas contaminado u otro error */ }
        return orig.apply(this, arguments);
      });
    }
    if (w.OffscreenCanvas && OffscreenCanvas.prototype.convertToBlob) {
      wrap(OffscreenCanvas.prototype, 'convertToBlob', (orig) => function convertToBlob() {
        try {
          const width = this.width;
          const height = this.height;
          if (width && height) {
            const copy = new OffscreenCanvas(width, height);
            const ctx = copy.getContext('2d');
            if (ctx) {
              ctx.drawImage(this, 0, 0);
              const img = ctx.getImageData(0, 0, width, height);
              ctx.putImageData(img, 0, 0);
              return orig.apply(copy, arguments);
            }
          }
        } catch { /* ignore */ }
        return orig.apply(this, arguments);
      });
    }
  } catch { /* ignore */ }

  // -------------------------------------------------------------------- Audio
  const audioCfg = fp.audio || {};
  const audioEnabled = audioCfg.enabled !== false;
  const audioSeed = (audioCfg.seed || 0) >>> 0;
  const audioAmp = typeof audioCfg.amplitude === 'number' ? audioCfg.amplitude : 0.00001;

  try {
    if (audioEnabled && w.AudioBuffer && AudioBuffer.prototype.getChannelData) {
      const modifiedCache = new WeakMap();

      wrap(AudioBuffer.prototype, 'getChannelData', (orig) => function getChannelData(channel) {
        const original = orig.apply(this, arguments);
        try {
          const ch = Number(channel) | 0;
          let cache = modifiedCache.get(this);
          if (cache && cache.has(ch)) return cache.get(ch);

          // Semilla ligada al contenido: audio idéntico => mismo ruido (también entre páginas).
          let h = (audioSeed ^ Math.imul(ch + 1, 0x85ebca6b) ^ Math.imul(original.length, 0x9e3779b1)) >>> 0;
          const words = new Int32Array(original.buffer, original.byteOffset, original.length);
          const step = words.length > 8192 ? Math.floor(words.length / 4096) : 1;
          for (let i = 0; i < words.length; i += step) {
            h ^= words[i];
            h = Math.imul(h, 16777619);
          }

          const rand = mulberry32(h >>> 0);
          const copy = new Float32Array(original.length);
          for (let i = 0; i < original.length; i += 1) {
            copy[i] = original[i] + (rand() - 0.5) * 2 * audioAmp;
          }

          if (!cache) {
            cache = new Map();
            modifiedCache.set(this, cache);
          }
          cache.set(ch, copy);
          return copy;
        } catch {
          return original;
        }
      });
    }

    if (audioEnabled && w.AnalyserNode && AnalyserNode.prototype.getFloatFrequencyData) {
      wrap(AnalyserNode.prototype, 'getFloatFrequencyData', (orig) => function getFloatFrequencyData(array) {
        orig.apply(this, arguments);
        try {
          const rand = mulberry32((audioSeed ^ Math.imul(array.length, 2654435761)) >>> 0);
          for (let i = 0; i < array.length; i += 1) {
            if (Number.isFinite(array[i])) array[i] += (rand() - 0.5) * 0.02;
          }
        } catch { /* ignore */ }
      });
    }

    if (audioEnabled && w.AnalyserNode && AnalyserNode.prototype.getFloatTimeDomainData) {
      wrap(AnalyserNode.prototype, 'getFloatTimeDomainData', (orig) => function getFloatTimeDomainData(array) {
        orig.apply(this, arguments);
        try {
          const rand = mulberry32((audioSeed ^ Math.imul(array.length, 40503)) >>> 0);
          for (let i = 0; i < array.length; i += 1) {
            array[i] += (rand() - 0.5) * 2 * audioAmp;
          }
        } catch { /* ignore */ }
      });
    }
  } catch { /* ignore */ }

  // -------------------------------------------------------------- permisos
  try {
    if (w.Permissions && Permissions.prototype.query) {
      wrap(Permissions.prototype, 'query', (orig) => function query(descriptor) {
        if (descriptor && descriptor.name === 'notifications' && w.Notification) {
          return Promise.resolve({ state: Notification.permission, onchange: null });
        }
        return orig.apply(this, arguments);
      });
    }
  } catch { /* ignore */ }

  // ------------------------------------------------------- window.chrome (stub)
  try {
    if (!w.chrome || typeof w.chrome !== 'object') {
      const chromeObj = {
        runtime: {},
        app: {
          isInstalled: false,
          InstallState: { DISABLED: 'disabled', INSTALLED: 'installed', NOT_INSTALLED: 'not_installed' },
          RunningState: { CANNOT_RUN: 'cannot_run', READY_TO_RUN: 'ready_to_run', RUNNING: 'running' },
          getIsInstalled: () => false,
          getDetails: () => null,
        },
        csi: () => {},
        loadTimes: () => {},
      };
      Object.defineProperty(w, 'chrome', { value: chromeObj, configurable: true, enumerable: true, writable: true });
    }
  } catch { /* ignore */ }
}
'''
