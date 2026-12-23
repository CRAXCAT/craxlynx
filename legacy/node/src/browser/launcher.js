import fs from 'node:fs';
import { chromium } from 'playwright-core';
import { findBrowser } from './find-browser.js';
import { stealthInit } from './stealth-script.js';
import { getProfile, saveProfile, getUserDataDir } from '../profiles/store.js';
import { generateFingerprint } from '../profiles/generator.js';
import { toPlaywrightProxy } from '../utils/proxy.js';

/**
 * Si Chrome/Chromium instalado se actualizó, regenera la huella con la nueva
 * versión (misma semilla => mismo resto de atributos) para que UA y motor encajen.
 */
export function syncFingerprintVersion(profile, browserVersion) {
  const fp = profile.fingerprint;
  if (!browserVersion || !browserVersion.major) return fp;
  const fullVersion = browserVersion.fullVersion || browserVersion.full;
  if (fp.browser.major === browserVersion.major && fp.browser.fullVersion === fullVersion) return fp;

  const regenerated = generateFingerprint({
    seed: profile.seed || fp.seed,
    os: fp.os,
    locale: fp.locale,
    timezone: fp.timezone,
    browserVersion: { major: browserVersion.major, fullVersion },
  });
  regenerated.geolocation = fp.geolocation ?? regenerated.geolocation;
  regenerated.doNotTrack = fp.doNotTrack ?? regenerated.doNotTrack;

  profile.fingerprint = regenerated;
  profile.browser = { ...regenerated.browser };
  try {
    saveProfile(profile);
  } catch {
    /* si no se puede guardar, seguimos con la huella en memoria */
  }
  return regenerated;
}

export function buildLaunchArgs(profile, fp, extraArgs = []) {
  // Nota: NO pasamos --disable-blink-features=AutomationControlled porque Chrome
  // de marca lo considera una "marca de línea de comandos no admitida" y muestra
  // un infobar de aviso. navigator.webdriver ya se neutraliza con stealthInit
  // (y con --enable-automation ausente). Tampoco deben pasarse otros flags de la
  // lista negra de Chrome (--no-sandbox, --disable-web-security, --ignore-certificate-errors…).
  const args = [
    `--lang=${fp.locale}`,
    `--window-size=${fp.screen.width},${fp.screen.height}`,
    '--no-first-run',
    '--no-default-browser-check',
    '--hide-crash-restore-bubble',
    '--disable-search-engine-choice-screen',
  ];

  // Evita que WebRTC revele la IP real cuando el perfil usa proxy.
  if (profile.proxy) args.push('--force-webrtc-ip-handling-policy=disable_non_proxied_udp');

  const custom = [...(profile.launch?.extraArgs || []), ...(extraArgs || [])];
  for (const arg of custom) {
    if (typeof arg === 'string' && arg && !args.includes(arg)) args.push(arg);
  }
  return args;
}

export function buildLaunchOptions(profile, browser, options = {}) {
  const fp = profile.fingerprint;
  const opts = {
    executablePath: browser.path,
    headless: options.headless === true,
    args: buildLaunchArgs(profile, fp, options.extraArgs),
    userAgent: fp.userAgent,
    locale: fp.locale,
    timezoneId: fp.timezone,
    viewport: { width: fp.screen.innerWidth, height: fp.screen.innerHeight },
    screen: { width: fp.screen.width, height: fp.screen.height },
    deviceScaleFactor: fp.screen.deviceScaleFactor,
    isMobile: false,
    hasTouch: false,
    colorScheme: 'light',
    acceptDownloads: true,
    // Playwright añade --no-sandbox por defecto, y Chrome/Edge de marca muestran
    // el aviso "marca de línea de comandos no admitida: --no-sandbox".
    // Con chromiumSandbox: true se lanza con el sandbox nativo (sin aviso).
    // En entornos donde el sandbox no está disponible (contenedores, CI) se
    // puede desactivar con PROTEUS_NO_SANDBOX=1.
    chromiumSandbox: process.env.PROTEUS_NO_SANDBOX !== '1',
  };

  if (profile.proxy) opts.proxy = toPlaywrightProxy(profile.proxy);

  if (fp.geolocation) {
    opts.geolocation = {
      latitude: fp.geolocation.latitude,
      longitude: fp.geolocation.longitude,
      accuracy: fp.geolocation.accuracy ?? 25,
    };
    opts.permissions = ['geolocation'];
  }

  if (options.slowMo) opts.slowMo = options.slowMo;
  if (options.recordVideoDir) opts.recordVideo = { dir: options.recordVideoDir };
  return opts;
}

/**
 * Aplica la huella a nivel de red/UA-CH mediante CDP. Debe ejecutarse antes de
 * navegar para que las cabeceras Sec-CH-UA y navigator.platform sean correctas.
 */
export async function applyCdpProfile(context, page, fp) {
  const cdp = await context.newCDPSession(page);
  await cdp.send('Network.setUserAgentOverride', {
    userAgent: fp.userAgent,
    acceptLanguage: fp.languages.join(','),
    platform: fp.platform,
    userAgentMetadata: {
      brands: fp.uaCH.brands,
      fullVersionList: fp.uaCH.fullVersionList,
      platform: fp.uaCH.platform,
      platformVersion: fp.uaCH.platformVersion,
      architecture: fp.uaCH.architecture,
      model: fp.uaCH.model,
      mobile: fp.uaCH.mobile,
      bitness: fp.uaCH.bitness,
      wow64: fp.uaCH.wow64,
    },
  });
  return cdp;
}

/**
 * Lanza un perfil con Playwright (contexto persistente = cookies/storage aislados).
 *
 * @param {string|object} profileRef id/nombre del perfil o el objeto perfil
 * @param {object} [options]
 * @param {boolean} [options.headless=false]
 * @param {string} [options.executablePath]
 * @param {string[]} [options.extraArgs]
 * @param {string} [options.url] Navega a esta URL tras aplicar la huella
 */
export async function launchProfile(profileRef, options = {}) {
  const profile = typeof profileRef === 'string' ? getProfile(profileRef) : profileRef;
  const browser = findBrowser(options.executablePath || profile.browser?.executablePath);
  const fp = syncFingerprintVersion(profile, browser.version);

  fs.mkdirSync(getUserDataDir(profile), { recursive: true });

  let context;
  try {
    context = await chromium.launchPersistentContext(getUserDataDir(profile), buildLaunchOptions(profile, browser, options));
  } catch (err) {
    const detail = String(err.message || err).split('\n')[0];
    throw new Error(`No se pudo lanzar el navegador: ${detail}`);
  }

  // Parches de JS en cada frame, antes de cualquier script de la página.
  await context.addInitScript(stealthInit, fp);

  const attached = new WeakSet();
  const attach = async (page) => {
    if (attached.has(page)) return;
    attached.add(page);
    try {
      await applyCdpProfile(context, page, fp);
    } catch {
      /* la página pudo cerrarse antes de adjuntar CDP */
    }
  };

  // Páginas nuevas (pestañas, popups): aplicar CDP cuanto antes.
  context.on('page', (page) => { attach(page).catch(() => {}); });

  const pages = context.pages();
  for (const page of pages) {
    await attach(page);
    // La página inicial (about:blank) ya está cargada: aplicar también los parches JS.
    await page.evaluate(stealthInit, fp).catch(() => {});
  }

  let page = pages[0];
  if (!page) {
    page = await context.newPage();
    await attach(page);
  }

  if (options.url) {
    await page.goto(options.url, { waitUntil: 'domcontentloaded', timeout: options.timeout ?? 45000 });
  }

  return {
    context,
    page,
    profile,
    fingerprint: fp,
    browser: { path: browser.path, version: browser.version, source: browser.source },
    close: async () => {
      try { await context.close(); } catch { /* ya cerrado */ }
    },
  };
}
