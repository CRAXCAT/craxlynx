import { subRng, sha256, randomSeed } from '../utils/random.js';

export const OS_LIST = ['windows', 'macos', 'linux'];

/**
 * Locales soportados con zona horaria e idiomas coherentes.
 * El orden de `languages` también define el Accept-Language (Chromium añade los q-values).
 */
export const LOCALES = {
  'es-ES': { timezone: 'Europe/Madrid', languages: ['es-ES', 'es', 'en'], weight: 16 },
  'es-MX': { timezone: 'America/Mexico_City', languages: ['es-MX', 'es', 'en'], weight: 11 },
  'es-AR': { timezone: 'America/Argentina/Buenos_Aires', languages: ['es-AR', 'es', 'en'], weight: 5 },
  'es-CO': { timezone: 'America/Bogota', languages: ['es-CO', 'es', 'en'], weight: 4 },
  'es-CL': { timezone: 'America/Santiago', languages: ['es-CL', 'es', 'en'], weight: 3 },
  'es-PE': { timezone: 'America/Lima', languages: ['es-PE', 'es', 'en'], weight: 3 },
  'en-US': { timezone: 'America/New_York', languages: ['en-US', 'en'], weight: 15 },
  'en-GB': { timezone: 'Europe/London', languages: ['en-GB', 'en'], weight: 6 },
  'en-CA': { timezone: 'America/Toronto', languages: ['en-CA', 'en'], weight: 3 },
  'en-AU': { timezone: 'Australia/Sydney', languages: ['en-AU', 'en'], weight: 2 },
  'pt-BR': { timezone: 'America/Sao_Paulo', languages: ['pt-BR', 'pt', 'en'], weight: 8 },
  'fr-FR': { timezone: 'Europe/Paris', languages: ['fr-FR', 'fr', 'en'], weight: 5 },
  'de-DE': { timezone: 'Europe/Berlin', languages: ['de-DE', 'de', 'en'], weight: 5 },
  'it-IT': { timezone: 'Europe/Rome', languages: ['it-IT', 'it', 'en'], weight: 3 },
  'nl-NL': { timezone: 'Europe/Amsterdam', languages: ['nl-NL', 'nl', 'en'], weight: 2 },
  'ru-RU': { timezone: 'Europe/Moscow', languages: ['ru-RU', 'ru', 'en'], weight: 3 },
};

/** Zona horaria aproximada para locales no incluidos en la tabla. */
const FALLBACK_TIMEZONES = {
  ES: 'Europe/Madrid', MX: 'America/Mexico_City', AR: 'America/Argentina/Buenos_Aires',
  CO: 'America/Bogota', CL: 'America/Santiago', PE: 'America/Lima', US: 'America/New_York',
  CA: 'America/Toronto', GB: 'Europe/London', AU: 'Australia/Sydney', BR: 'America/Sao_Paulo',
  FR: 'Europe/Paris', DE: 'Europe/Berlin', IT: 'Europe/Rome', NL: 'Europe/Amsterdam',
  RU: 'Europe/Moscow', JP: 'Asia/Tokyo', KR: 'Asia/Seoul', IN: 'Asia/Kolkata',
  CN: 'Asia/Shanghai', PT: 'Europe/Lisbon', PL: 'Europe/Warsaw', SE: 'Europe/Stockholm',
};

const GPU = {
  win: [
    { vendor: 'Google Inc. (Intel)', renderer: 'ANGLE (Intel, Intel(R) UHD Graphics 620 Direct3D11 vs_5_0 ps_5_0, D3D11)' },
    { vendor: 'Google Inc. (Intel)', renderer: 'ANGLE (Intel, Intel(R) Iris(R) Xe Graphics (0x0000A7A0) Direct3D11 vs_5_0 ps_5_0, D3D11)' },
    { vendor: 'Google Inc. (NVIDIA)', renderer: 'ANGLE (NVIDIA, NVIDIA GeForce RTX 3060 Direct3D11 vs_5_0 ps_5_0, D3D11)' },
    { vendor: 'Google Inc. (NVIDIA)', renderer: 'ANGLE (NVIDIA, NVIDIA GeForce GTX 1650 Direct3D11 vs_5_0 ps_5_0, D3D11)' },
    { vendor: 'Google Inc. (AMD)', renderer: 'ANGLE (AMD, AMD Radeon RX 580 Direct3D11 vs_5_0 ps_5_0, D3D11)' },
    { vendor: 'Google Inc. (AMD)', renderer: 'ANGLE (AMD, AMD Radeon(TM) Graphics Direct3D11 vs_5_0 ps_5_0, D3D11)' },
  ],
  macArm: [
    { vendor: 'Google Inc. (Apple)', renderer: 'ANGLE (Apple, ANGLE Metal Renderer: Apple M1, Unspecified Version)' },
    { vendor: 'Google Inc. (Apple)', renderer: 'ANGLE (Apple, ANGLE Metal Renderer: Apple M2, Unspecified Version)' },
    { vendor: 'Google Inc. (Apple)', renderer: 'ANGLE (Apple, ANGLE Metal Renderer: Apple M3, Unspecified Version)' },
    { vendor: 'Google Inc. (Apple)', renderer: 'ANGLE (Apple, ANGLE Metal Renderer: Apple M4, Unspecified Version)' },
  ],
  macIntel: [
    { vendor: 'Google Inc. (Intel Inc.)', renderer: 'ANGLE (Intel Inc., Intel(R) Iris(TM) Plus Graphics 640, OpenGL 4.1)' },
    { vendor: 'Google Inc. (Intel Inc.)', renderer: 'ANGLE (Intel Inc., Intel(R) Iris(TM) Plus Graphics 655, OpenGL 4.1)' },
  ],
  linux: [
    { vendor: 'Google Inc. (Intel)', renderer: 'ANGLE (Intel, Mesa Intel(R) UHD Graphics 620 (KBL GT2), OpenGL 4.6)' },
    { vendor: 'Google Inc. (Intel)', renderer: 'ANGLE (Intel, Mesa Intel(R) Iris(R) Xe Graphics (TGL GT2), OpenGL 4.6)' },
    { vendor: 'Google Inc. (AMD)', renderer: 'ANGLE (AMD, AMD Radeon RX 580 (POLARIS10), OpenGL 4.6)' },
    { vendor: 'Google Inc. (NVIDIA Corporation)', renderer: 'ANGLE (NVIDIA Corporation, NVIDIA GeForce GTX 1650/PCIe/SSE2, OpenGL 4.6.0)' },
  ],
};

const SCREENS = {
  windows: [
    { width: 1920, height: 1080, availHeight: 1040, innerHeight: 949, dpr: 1, weight: 22 },
    { width: 1366, height: 768, availHeight: 728, innerHeight: 641, dpr: 1, weight: 18 },
    { width: 1536, height: 864, availHeight: 824, innerHeight: 737, dpr: 1, weight: 14 },
    { width: 1600, height: 900, availHeight: 860, innerHeight: 773, dpr: 1, weight: 10 },
    { width: 2560, height: 1440, availHeight: 1400, innerHeight: 1313, dpr: 1, weight: 8 },
    { width: 1280, height: 720, availHeight: 680, innerHeight: 593, dpr: 1, weight: 6 },
  ],
  macos: [
    { width: 1512, height: 982, availHeight: 945, innerHeight: 826, dpr: 2, weight: 25 },
    { width: 1440, height: 900, availHeight: 875, innerHeight: 789, dpr: 2, weight: 18 },
    { width: 1728, height: 1117, availHeight: 1080, innerHeight: 994, dpr: 2, weight: 15 },
    { width: 1920, height: 1080, availHeight: 1055, innerHeight: 957, dpr: 1, weight: 12 },
    { width: 2560, height: 1440, availHeight: 1415, innerHeight: 1317, dpr: 1, weight: 8 },
  ],
  linux: [
    { width: 1920, height: 1080, availHeight: 1040, innerHeight: 953, dpr: 1, weight: 25 },
    { width: 1366, height: 768, availHeight: 728, innerHeight: 657, dpr: 1, weight: 20 },
    { width: 2560, height: 1440, availHeight: 1400, innerHeight: 1313, dpr: 1, weight: 12 },
    { width: 1600, height: 900, availHeight: 860, innerHeight: 773, dpr: 1, weight: 12 },
  ],
};

const OS_CONFIG = {
  windows: {
    platform: 'Win32',
    uaPlatform: 'Windows',
    architecture: 'x86',
    bitness: '64',
    platformVersions: [['15.0.0', 6], ['10.0.0', 4]], // 15.x ≈ Windows 11, 10.0 ≈ Windows 10
    buildUserAgent: (major) =>
      `Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/${major}.0.0.0 Safari/537.36`,
    screens: SCREENS.windows,
    gpuFor: () => GPU.win,
    archOptions: [['x86', 1]],
  },
  macos: {
    platform: 'MacIntel',
    uaPlatform: 'macOS',
    architecture: 'arm',
    bitness: '64',
    platformVersions: [['15.5.0', 5], ['14.7.0', 3], ['13.6.0', 2]],
    buildUserAgent: (major) =>
      `Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/${major}.0.0.0 Safari/537.36`,
    screens: SCREENS.macos,
    gpuFor: (arch) => (arch === 'arm' ? GPU.macArm : GPU.macIntel),
    archOptions: [['arm', 7], ['x86', 3]],
  },
  linux: {
    platform: 'Linux x86_64',
    uaPlatform: 'Linux',
    architecture: 'x86',
    bitness: '64',
    platformVersions: [['', 1]],
    buildUserAgent: (major) =>
      `Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/${major}.0.0.0 Safari/537.36`,
    screens: SCREENS.linux,
    gpuFor: () => GPU.linux,
    archOptions: [['x86', 1]],
  },
};

const GREASE_BRANDS = [
  ['Not/A)Brand', '8'],
  ['Not_A Brand', '24'],
  ['Not)A;Brand', '99'],
];

/** Marcas UA-CH (Grease + Chrome + Chromium) coherentes con la versión mayor. */
export function buildBrands(major, fullVersion) {
  const [greaseBrand, greaseVersion] = GREASE_BRANDS[major % GREASE_BRANDS.length];
  const position = (major + 1) % 3;

  const brandList = [
    { brand: 'Google Chrome', version: String(major) },
    { brand: 'Chromium', version: String(major) },
  ];
  brandList.splice(position, 0, { brand: greaseBrand, version: greaseVersion });

  const fullList = [
    { brand: 'Google Chrome', version: fullVersion },
    { brand: 'Chromium', version: fullVersion },
  ];
  fullList.splice(position, 0, { brand: greaseBrand, version: `${greaseVersion}.0.0.0` });

  return { brands: brandList, fullVersionList: fullList };
}

export function generateSeed() {
  return randomSeed(16);
}

export function parseBrowserVersion(input) {
  if (!input) return { major: 131, fullVersion: '131.0.0.0' };
  const raw = typeof input === 'string' ? input : input.version || input.fullVersion || input.full || '';
  const m = String(raw).match(/(\d+)(?:\.(\d+))?(?:\.(\d+))?(?:\.(\d+))?/);
  if (!m) return { major: 131, fullVersion: '131.0.0.0' };
  const major = parseInt(m[1], 10);
  const fullVersion = m[2] !== undefined
    ? [m[1], m[2], m[3] ?? '0', m[4] ?? '0'].join('.')
    : `${major}.0.0.0`;
  return { major, fullVersion };
}

export function normalizeTimezone(timezone) {
  if (!timezone) return null;
  try {
    new Intl.DateTimeFormat('en-US', { timeZone: timezone });
    return timezone;
  } catch {
    throw new Error(`Zona horaria inválida: "${timezone}"`);
  }
}

export function languagesForLocale(locale) {
  if (LOCALES[locale]) return LOCALES[locale].languages.slice();
  const base = locale.split('-')[0];
  return base === 'en' ? [locale, 'en'] : [locale, base, 'en'];
}

function defaultTimezoneFor(locale) {
  if (LOCALES[locale]) return LOCALES[locale].timezone;
  const region = locale.split('-')[1]?.toUpperCase();
  return region ? FALLBACK_TIMEZONES[region] || 'UTC' : 'UTC';
}

/**
 * Genera una huella coherente y determinista a partir de una semilla.
 * Misma semilla + mismos parámetros => misma huella.
 *
 * @param {object} opts
 * @param {string} [opts.seed]
 * @param {'windows'|'macos'|'linux'} [opts.os]
 * @param {string} [opts.locale]
 * @param {string} [opts.timezone]
 * @param {string|{major:number,fullVersion:string}} [opts.browserVersion]
 */
export function generateFingerprint(opts = {}) {
  const seed = opts.seed ? String(opts.seed) : generateSeed();

  // 1) Sistema operativo
  const osRng = subRng(seed, 'os');
  const os = opts.os || osRng.weighted([['windows', 65], ['macos', 22], ['linux', 13]]);
  if (!OS_CONFIG[os]) throw new Error(`Sistema operativo no soportado: "${os}" (usa ${OS_LIST.join(', ')})`);
  const osCfg = OS_CONFIG[os];

  // 2) Navegador
  const browserVersion = parseBrowserVersion(opts.browserVersion);
  const major = browserVersion.major;
  const fullVersion = browserVersion.fullVersion;
  const userAgent = osCfg.buildUserAgent(major);
  const { brands, fullVersionList } = buildBrands(major, fullVersion);

  // 3) Arquitectura + plataforma UA-CH
  const archRng = subRng(seed, 'arch');
  const resolvedArch = archRng.weighted(osCfg.archOptions);
  const architecture = os === 'macos' ? resolvedArch : osCfg.architecture;
  const platformVersion = archRng.weighted(osCfg.platformVersions);

  // 4) Pantalla
  const screenRng = subRng(seed, 'screen');
  const scr = screenRng.weighted(osCfg.screens.map((s) => [s, s.weight]));
  const screen = {
    width: scr.width,
    height: scr.height,
    availWidth: scr.width,
    availHeight: scr.availHeight,
    availTop: 0,
    availLeft: 0,
    colorDepth: 24,
    pixelDepth: 24,
    deviceScaleFactor: scr.dpr,
    innerWidth: scr.width,
    innerHeight: scr.innerHeight,
    outerWidth: scr.width,
    outerHeight: scr.availHeight,
  };

  // 5) Locale, idiomas y zona horaria
  const localeRng = subRng(seed, 'locale');
  let locale = opts.locale ? String(opts.locale) : localeRng.weighted(Object.entries(LOCALES).map(([code, cfg]) => [code, cfg.weight]));
  try {
    const canonical = Intl.getCanonicalLocales(locale)[0];
    if (canonical) locale = canonical;
  } catch {
    throw new Error(`Locale inválido: "${locale}"`);
  }
  const languages = languagesForLocale(locale);
  const timezone = normalizeTimezone(opts.timezone) || defaultTimezoneFor(locale);

  // 6) Hardware
  const hwRng = subRng(seed, 'hardware');
  const hardwareConcurrency = hwRng.weighted([[4, 1], [6, 2], [8, 5], [12, 3], [16, 2]]);
  const deviceMemory = hwRng.weighted([[8, 8], [4, 2]]);
  const mediaCounts = hwRng.weighted([
    [{ audioinput: 1, audiooutput: 1, videoinput: 1 }, 6],
    [{ audioinput: 1, audiooutput: 1, videoinput: 0 }, 3],
    [{ audioinput: 0, audiooutput: 1, videoinput: 0 }, 1],
  ]);
  const mediaDevices = [];
  const groupId = sha256(seed, 'device-group').slice(0, 32);
  for (const kind of ['audioinput', 'audiooutput', 'videoinput']) {
    for (let i = 0; i < mediaCounts[kind]; i += 1) {
      mediaDevices.push({
        kind,
        deviceId: sha256(seed, 'device', kind, i).slice(0, 48),
        groupId,
        label: '',
      });
    }
  }

  // 7) GPU / WebGL
  const gpuRng = subRng(seed, 'gpu');
  const gpu = gpuRng.pick(osCfg.gpuFor(architecture));

  // 8) Ruido determinista de canvas y audio
  const noiseRng = subRng(seed, 'noise');
  const canvasSeed = Math.floor(noiseRng.next() * 0xffffffff) >>> 0;
  const audioSeed = Math.floor(noiseRng.next() * 0xffffffff) >>> 0;

  return {
    version: 1,
    seed,
    os,
    browser: { name: 'Google Chrome', major, fullVersion },
    userAgent,
    platform: osCfg.platform,
    uaCH: {
      brands,
      fullVersionList,
      platform: osCfg.uaPlatform,
      platformVersion,
      architecture,
      bitness: osCfg.bitness,
      model: '',
      mobile: false,
      wow64: false,
    },
    locale,
    languages,
    timezone,
    hardwareConcurrency,
    deviceMemory,
    screen,
    webgl: { vendor: gpu.vendor, renderer: gpu.renderer },
    canvas: { enabled: true, seed: canvasSeed },
    audio: { enabled: true, seed: audioSeed, amplitude: 0.00001 },
    media: { devices: mediaDevices },
    doNotTrack: null,
    geolocation: null,
  };
}

/** Resumen legible de una huella (para consola y UI). */
export function summarizeFingerprint(fp) {
  return {
    os: fp.os,
    browser: `Chrome ${fp.browser.major} (${fp.browser.fullVersion})`,
    userAgent: fp.userAgent,
    platform: fp.platform,
    uaCH: `${fp.uaCH.platform} ${fp.uaCH.platformVersion}`.trim() + ` · ${fp.uaCH.architecture}/${fp.uaCH.bitness}`,
    locale: fp.locale,
    languages: fp.languages.join(', '),
    timezone: fp.timezone,
    hardware: `${fp.hardwareConcurrency} hilos · ${fp.deviceMemory} GB RAM`,
    screen: `${fp.screen.width}x${fp.screen.height} @${fp.screen.deviceScaleFactor}x · viewport ${fp.screen.innerWidth}x${fp.screen.innerHeight}`,
    webgl: fp.webgl.renderer,
    canvasSeed: fp.canvas.seed,
    audioSeed: fp.audio.seed,
  };
}
