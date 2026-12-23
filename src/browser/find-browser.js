import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { execFileSync } from 'node:child_process';

const versionCache = new Map();

function playwrightCacheDirs() {
  const home = os.homedir();
  const roots = [];
  if (process.platform === 'win32') {
    if (process.env.LOCALAPPDATA) roots.push(path.join(process.env.LOCALAPPDATA, 'ms-playwright'));
  } else if (process.platform === 'darwin') {
    roots.push(path.join(home, 'Library', 'Caches', 'ms-playwright'));
  } else {
    roots.push(path.join(home, '.cache', 'ms-playwright'));
  }
  return roots;
}

function findInPlaywrightCache() {
  const results = [];
  const layouts = {
    win32: [['chrome-win64', 'chrome.exe'], ['chrome-win', 'chrome.exe']],
    darwin: [
      ['chrome-mac-arm64', path.join('Chromium.app', 'Contents', 'MacOS', 'Chromium')],
      ['chrome-mac', path.join('Chromium.app', 'Contents', 'MacOS', 'Chromium')],
      ['chrome-mac-arm64', path.join('Google Chrome for Testing.app', 'Contents', 'MacOS', 'Google Chrome for Testing')],
      ['chrome-mac', path.join('Google Chrome for Testing.app', 'Contents', 'MacOS', 'Google Chrome for Testing')],
    ],
    linux: [
      ['chrome-linux64', 'chrome'],
      ['chrome-linux', 'chrome'],
      ['chrome-linux/headless_shell', 'headless_shell'],
    ],
  }[process.platform] || [];

  for (const root of playwrightCacheDirs()) {
    if (!fs.existsSync(root)) continue;
    let entries = [];
    try {
      entries = fs.readdirSync(root, { withFileTypes: true }).filter((e) => e.isDirectory()).map((e) => e.name).sort().reverse();
    } catch {
      continue;
    }
    for (const dir of entries) {
      for (const [sub, exe] of layouts) {
        const candidate = path.join(root, dir, sub, exe);
        if (fs.existsSync(candidate)) results.push(candidate);
      }
    }
  }
  return results;
}

function candidates() {
  const home = os.homedir();
  const list = [];
  if (process.platform === 'win32') {
    const pf = process.env.ProgramFiles || 'C:\\Program Files';
    const pf86 = process.env['ProgramFiles(x86)'] || 'C:\\Program Files (x86)';
    const local = process.env.LOCALAPPDATA || path.join(home, 'AppData', 'Local');
    list.push(
      path.join(pf, 'Google', 'Chrome', 'Application', 'chrome.exe'),
      path.join(pf86, 'Google', 'Chrome', 'Application', 'chrome.exe'),
      path.join(local, 'Google', 'Chrome', 'Application', 'chrome.exe'),
      path.join(local, 'Chromium', 'Application', 'chrome.exe'),
      path.join(pf, 'Microsoft', 'Edge', 'Application', 'msedge.exe'),
      path.join(pf86, 'Microsoft', 'Edge', 'Application', 'msedge.exe'),
    );
  } else if (process.platform === 'darwin') {
    list.push(
      '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
      path.join(home, 'Applications/Google Chrome.app/Contents/MacOS/Google Chrome'),
      '/Applications/Chromium.app/Contents/MacOS/Chromium',
      '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
    );
  } else {
    list.push(
      '/usr/bin/google-chrome',
      '/usr/bin/google-chrome-stable',
      '/usr/bin/chromium',
      '/usr/bin/chromium-browser',
      '/snap/bin/chromium',
      '/usr/bin/microsoft-edge',
      '/usr/bin/microsoft-edge-stable',
    );
  }
  list.push(...findInPlaywrightCache());
  return [...new Set(list)];
}

export function parseVersionString(raw) {
  const m = String(raw ?? '').match(/(\d+)\.(\d+)\.(\d+)\.(\d+)/);
  if (m) return { full: m[0], major: parseInt(m[1], 10) };
  const majorOnly = String(raw ?? '').match(/(\d+)/);
  if (majorOnly) return { full: `${majorOnly[1]}.0.0.0`, major: parseInt(majorOnly[1], 10) };
  return null;
}

/** Detecta la versión de un ejecutable Chromium (rápido por carpeta y, si no, por PowerShell/--version). */
export function detectBrowserVersion(executablePath) {
  if (versionCache.has(executablePath)) return versionCache.get(executablePath);

  let result = null;
  // Layout típico de Chrome/Edge: ...\Application\<version>\chrome.exe
  const dirName = path.basename(path.dirname(executablePath));
  result = parseVersionString(dirName);

  if (!result) {
    try {
      if (process.platform === 'win32') {
        const ps = `(Get-Item -LiteralPath '${executablePath.replace(/'/g, "''")}').VersionInfo.ProductVersion`;
        const out = execFileSync('powershell.exe', ['-NoProfile', '-NonInteractive', '-Command', ps], {
          encoding: 'utf8',
          timeout: 8000,
          windowsHide: true,
        }).trim();
        result = parseVersionString(out);
      } else {
        const out = execFileSync(executablePath, ['--version'], { encoding: 'utf8', timeout: 8000 }).trim();
        result = parseVersionString(out);
      }
    } catch {
      result = null;
    }
  }

  versionCache.set(executablePath, result);
  return result;
}

/**
 * Localiza un Chromium utilizable. Prioridad:
 * PROTEUS_BROWSER_PATH > preferido > Chrome instalado > Chromium > Edge > caché de Playwright.
 */
export function findBrowser(preferredPath) {
  const explicit = preferredPath || process.env.PROTEUS_BROWSER_PATH;
  if (explicit) {
    if (!fs.existsSync(explicit)) throw new Error(`No se encontró el navegador indicado: ${explicit}`);
    const version = detectBrowserVersion(explicit) || { full: '131.0.0.0', major: 131 };
    return { path: explicit, version, source: 'explicit' };
  }

  for (const candidate of candidates()) {
    if (!fs.existsSync(candidate)) continue;
    const version = detectBrowserVersion(candidate) || { full: '131.0.0.0', major: 131 };
    return { path: candidate, version, source: 'auto' };
  }

  throw new Error(
    'No se encontró ningún navegador Chromium (Chrome, Chromium, Edge o caché de Playwright). ' +
    'Instala Google Chrome o define PROTEUS_BROWSER_PATH con la ruta del ejecutable.'
  );
}
