import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { APP_NAME, ROOT_DIR, DASHBOARD_HOST, dataDir, dashboardPort } from '../config.js';
import {
  createProfile,
  deleteProfile,
  getProfile,
  listProfiles,
  publicProfile,
  updateProfile,
  ProfileError,
} from '../profiles/store.js';
import { findBrowser } from '../browser/find-browser.js';
import { LOCALES, OS_LIST } from '../profiles/generator.js';

const STATIC_DIR = path.join(path.dirname(fileURLToPath(import.meta.url)), 'static');
const CLI_PATH = path.join(ROOT_DIR, 'src', 'cli.js');

const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.png': 'image/png',
  '.ico': 'image/x-icon',
};

class HttpError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

function sendJson(res, status, payload) {
  const body = JSON.stringify(payload);
  res.writeHead(status, {
    'content-type': 'application/json; charset=utf-8',
    'cache-control': 'no-store',
    'x-content-type-options': 'nosniff',
  });
  res.end(body);
}

function sendFile(res, filePath) {
  try {
    const data = fs.readFileSync(filePath);
    res.writeHead(200, {
      'content-type': MIME[path.extname(filePath).toLowerCase()] || 'application/octet-stream',
      'cache-control': 'no-store',
      'x-content-type-options': 'nosniff',
    });
    res.end(data);
  } catch {
    res.writeHead(404, { 'content-type': 'text/plain; charset=utf-8' });
    res.end('No encontrado');
  }
}

function readJsonBody(req) {
  return new Promise((resolve, reject) => {
    let size = 0;
    const chunks = [];
    req.on('data', (chunk) => {
      size += chunk.length;
      if (size > 64 * 1024) {
        reject(new HttpError(413, 'Cuerpo de la petición demasiado grande.'));
        req.destroy();
        return;
      }
      chunks.push(chunk);
    });
    req.on('end', () => {
      if (!chunks.length) return resolve({});
      try {
        const data = JSON.parse(Buffer.concat(chunks).toString('utf8'));
        if (data === null || typeof data !== 'object' || Array.isArray(data)) throw new Error('no es un objeto');
        resolve(data);
      } catch {
        reject(new HttpError(400, 'JSON inválido.'));
      }
    });
    req.on('error', reject);
  });
}

function safeJsonForHtml(value) {
  return JSON.stringify(value)
    .replace(/</g, '\\u003c')
    .replace(/\u2028/g, '\\u2028')
    .replace(/\u2029/g, '\\u2029');
}

function renderLab(profile, requestHeaders) {
  let html = fs.readFileSync(path.join(STATIC_DIR, 'lab.html'), 'utf8');
  const payload = profile
    ? { id: profile.id, name: profile.name, fingerprint: profile.fingerprint }
    : null;
  html = html.replace('/*__EXPECTED__*/null', safeJsonForHtml(payload));
  html = html.replace('/*__NAV_HEADERS__*/null', safeJsonForHtml(requestHeaders || {}));
  return html;
}

function launchDetached(profileId, url, headless) {
  const args = [CLI_PATH, 'launch', profileId, `--url=${url}`];
  if (headless) args.push('--headless');
  const child = spawn(process.execPath, args, {
    detached: true,
    stdio: 'ignore',
    env: { ...process.env, PROTEUS_DATA_DIR: dataDir() },
  });
  child.unref();
}

function browserStatus() {
  try {
    const browser = findBrowser();
    return { found: true, path: browser.path, version: browser.version, source: browser.source };
  } catch (err) {
    return { found: false, error: err.message };
  }
}

async function handleRequest(req, res, ctx) {
  const url = new URL(req.url, `http://${req.headers.host || '127.0.0.1'}`);
  const pathname = url.pathname;
  const method = req.method || 'GET';

  // ---------------------------------------------------------------- estáticos
  if (method === 'GET' && pathname === '/') return sendFile(res, path.join(STATIC_DIR, 'index.html'));

  if (method === 'GET' && pathname.startsWith('/static/')) {
    const name = path.basename(pathname);
    if (!/^[\w.-]+$/.test(name)) throw new HttpError(400, 'Ruta inválida');
    return sendFile(res, path.join(STATIC_DIR, name));
  }

  if (method === 'GET' && pathname === '/lab') {
    const ref = url.searchParams.get('profile');
    let profile = null;
    if (ref) {
      try { profile = getProfile(ref); } catch { profile = null; }
    }
    const html = renderLab(profile, req.headers);
    res.writeHead(200, {
      'content-type': 'text/html; charset=utf-8',
      'cache-control': 'no-store',
      'x-content-type-options': 'nosniff',
    });
    return res.end(html);
  }

  // -------------------------------------------------------------------- API
  if (method === 'GET' && pathname === '/api/echo') {
    return sendJson(res, 200, { headers: req.headers, remoteAddress: req.socket.remoteAddress });
  }

  if (method === 'GET' && pathname === '/api/meta') {
    return sendJson(res, 200, {
      app: APP_NAME,
      browser: browserStatus(),
      dataDir: dataDir(),
      port: ctx.getPort(),
      osList: OS_LIST,
      locales: Object.entries(LOCALES).map(([code, cfg]) => ({ code, timezone: cfg.timezone, languages: cfg.languages })),
    });
  }

  if (pathname === '/api/profiles' && method === 'GET') {
    return sendJson(res, 200, { profiles: listProfiles().map(publicProfile) });
  }

  if (pathname === '/api/profiles' && method === 'POST') {
    const body = await readJsonBody(req);
    const profile = createProfile({
      name: body.name,
      os: body.os || undefined,
      locale: body.locale || undefined,
      timezone: body.timezone || undefined,
      proxy: body.proxy || undefined,
      seed: body.seed || undefined,
      notes: body.notes || undefined,
    });
    return sendJson(res, 201, { profile: publicProfile(profile) });
  }

  const profileMatch = pathname.match(/^\/api\/profiles\/([^/]+)(?:\/(launch|verify))?$/);
  if (profileMatch) {
    const id = decodeURIComponent(profileMatch[1]);
    const action = profileMatch[2];

    if (!action && method === 'GET') {
      return sendJson(res, 200, { profile: publicProfile(getProfile(id)) });
    }

    if (!action && method === 'PATCH') {
      const body = await readJsonBody(req);
      const patch = {};
      if (body.name !== undefined) patch.name = body.name;
      if (body.notes !== undefined) patch.notes = body.notes;
      if (body.proxy !== undefined) patch.proxy = body.proxy;
      const profile = updateProfile(id, patch);
      return sendJson(res, 200, { profile: publicProfile(profile) });
    }

    if (!action && method === 'DELETE') {
      const profile = deleteProfile(id);
      return sendJson(res, 200, { ok: true, id: profile.id });
    }

    if (action === 'launch' && method === 'POST') {
      const body = await readJsonBody(req);
      const profile = getProfile(id);
      let target = typeof body.url === 'string' && body.url.trim()
        ? body.url.trim()
        : `http://${req.headers.host || `127.0.0.1:${ctx.getPort()}`}/lab?profile=${encodeURIComponent(profile.id)}`;
      if (!/^(https?:\/\/|about:)/i.test(target)) target = `https://${target}`;
      launchDetached(profile.id, target, body.headless === true);
      return sendJson(res, 200, { ok: true, id: profile.id, url: target, headless: body.headless === true });
    }

    if (action === 'verify' && method === 'POST') {
      const profile = getProfile(id);
      const { runLabCheck } = await import('../lab-check.js');
      const report = await runLabCheck(profile.id);
      return sendJson(res, 200, report);
    }
  }

  throw new HttpError(404, 'Ruta no encontrada.');
}

/**
 * Arranca el dashboard (API + UI + laboratorio). Escucha solo en localhost.
 * @param {{port?: number, host?: string, quiet?: boolean}} [options]
 */
export async function startDashboard(options = {}) {
  const host = options.host || DASHBOARD_HOST;
  const requestedPort = options.port ?? dashboardPort();
  let actualPort = requestedPort;
  const ctx = { getPort: () => actualPort };

  const server = http.createServer((req, res) => {
    handleRequest(req, res, ctx).catch((err) => {
      if (res.headersSent) {
        try { res.end(); } catch { /* ignore */ }
        return;
      }
      if (err instanceof HttpError) return sendJson(res, err.status, { error: err.message });
      if (err instanceof ProfileError) return sendJson(res, 400, { error: err.message });
      sendJson(res, 500, { error: err.message || 'Error interno del servidor.' });
    });
  });

  await new Promise((resolve, reject) => {
    const onError = (err) => reject(err);
    server.once('error', onError);
    server.listen(requestedPort, host, () => {
      server.off('error', onError);
      actualPort = server.address().port;
      resolve();
    });
  });

  const url = `http://${host}:${actualPort}`;
  return {
    server,
    host,
    port: actualPort,
    url,
    close: () => new Promise((resolve) => {
      server.close(() => resolve());
      server.closeAllConnections?.();
    }),
  };
}
