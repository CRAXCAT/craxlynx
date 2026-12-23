#!/usr/bin/env node
/**
 * Puente para la interfaz Python (python/src/proteus).
 *
 * Lanza un perfil con el lanzador de Proteus, expone el endpoint CDP del navegador
 * por stdout (una línea JSON "ready") y permanece vivo hasta que el navegador se
 * cierra o el proceso padre cierra stdin.
 *
 * Uso interno:
 *   node src/bridge.js [--profile=<id|nombre>] [--os=windows|macos|linux] [--locale=es-ES]
 *                      [--timezone=Europe/Madrid] [--proxy=url] [--seed=texto] [--name=nombre]
 *                      [--headless] [--persist] [--executable-path=...] [--extra-arg=...]
 *
 * stdout está reservado para el handshake JSON; el resto de mensajes van a stderr.
 */
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { randomBytes } from 'node:crypto';
import { fileURLToPath } from 'node:url';

function parseArgs(argv) {
  const opts = { headless: false, persist: false, extraArgs: [] };
  for (const arg of argv) {
    if (arg === '--headless') { opts.headless = true; continue; }
    if (arg === '--persist') { opts.persist = true; continue; }
    if (!arg.startsWith('--')) continue;
    const eq = arg.indexOf('=');
    const key = eq === -1 ? arg.slice(2) : arg.slice(2, eq);
    const value = eq === -1 ? '' : arg.slice(eq + 1);
    if (key === 'extra-arg') opts.extraArgs.push(value);
    else if (key === 'profile') opts.profile = value;
    else if (key === 'os') opts.os = value;
    else if (key === 'locale') opts.locale = value;
    else if (key === 'timezone') opts.timezone = value;
    else if (key === 'proxy') opts.proxy = value;
    else if (key === 'seed') opts.seed = value;
    else if (key === 'name') opts.name = value;
    else if (key === 'executable-path') opts.executablePath = value;
  }
  return opts;
}

function emit(payload, callback) {
  process.stdout.write(`${JSON.stringify({ proteusBridge: 1, ...payload })}\n`, callback);
}

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

async function waitForEndpoint(portFile, timeoutMs) {
  const start = Date.now();
  while (Date.now() - start < timeoutMs) {
    try {
      const [portLine, wsLine] = fs.readFileSync(portFile, 'utf8').trim().split(/\r?\n/);
      const port = (portLine || '').trim();
      const wsPath = (wsLine || '').trim();
      if (/^\d+$/.test(port) && wsPath.startsWith('/devtools/browser/')) {
        return `ws://127.0.0.1:${port}${wsPath}`;
      }
    } catch {
      /* el archivo aún no existe o se está escribiendo */
    }
    await sleep(100);
  }
  return null;
}

export async function runBridge(argv = process.argv.slice(2)) {
  const opts = parseArgs(argv);

  // Perfil efímero: todo (perfil.json, user-data, cookies) vive en un directorio
  // temporal que se borra al terminar. No ensucia los perfiles del usuario.
  let tempDir = null;
  if (!opts.profile && !opts.persist) {
    tempDir = fs.mkdtempSync(path.join(os.tmpdir(), 'proteus-py-'));
    process.env.PROTEUS_DATA_DIR = tempDir;
  }

  let run = null;
  let cleanedUp = false;

  async function cleanup(exitCode = 0) {
    if (cleanedUp) return;
    cleanedUp = true;
    try { if (run) await run.close(); } catch { /* ya cerrado */ }
    if (tempDir) {
      try { fs.rmSync(tempDir, { recursive: true, force: true, maxRetries: 5, retryDelay: 150 }); } catch { /* ignore */ }
    }
    process.exit(exitCode);
  }

  try {
    // Import dinámico: config.js lee PROTEUS_DATA_DIR en tiempo de ejecución.
    const { createProfile, getProfile, publicProfile, getUserDataDir } = await import('./profiles/store.js');
    const { launchProfile } = await import('./browser/launcher.js');

    let profile;
    let ephemeralProfile = false;

    if (opts.profile) {
      profile = getProfile(opts.profile);
    } else {
      ephemeralProfile = !opts.persist;
      const name = opts.name || `py-${randomBytes(3).toString('hex')}`;
      profile = createProfile({
        name,
        os: opts.os || undefined,
        locale: opts.locale || undefined,
        timezone: opts.timezone || undefined,
        proxy: opts.proxy || undefined,
        seed: opts.seed || undefined,
      });
    }

    const userDataDir = getUserDataDir(profile);
    fs.mkdirSync(userDataDir, { recursive: true });
    const portFile = path.join(userDataDir, 'DevToolsActivePort');
    try { fs.rmSync(portFile, { force: true }); } catch { /* ignore */ }

    run = await launchProfile(profile.id, {
      headless: opts.headless,
      executablePath: opts.executablePath || undefined,
      extraArgs: ['--remote-debugging-port=0', ...(opts.extraArgs || [])],
    });

    const wsEndpoint = await waitForEndpoint(portFile, 20000);
    if (!wsEndpoint) throw new Error('El navegador no expuso el endpoint CDP (DevToolsActivePort).');

    emit({
      event: 'ready',
      wsEndpoint,
      profile: publicProfile(profile),
      fingerprint: run.fingerprint,
      browser: run.browser,
      ephemeral: ephemeralProfile,
    });

    // Cierre ordenado: ventana cerrada por el usuario o stdin cerrado por Python.
    let shuttingDown = false;
    const shutdown = () => {
      if (shuttingDown) return;
      shuttingDown = true;
      cleanup(0);
    };
    run.context.on('close', shutdown);
    process.stdin.resume();
    process.stdin.on('end', shutdown);
    process.stdin.on('close', shutdown);
    process.stdin.on('error', shutdown);
    process.on('SIGINT', shutdown);
    process.on('SIGTERM', shutdown);
  } catch (err) {
    const message = err && err.message ? String(err.message).split('\n')[0] : String(err);
    // Primero el handshake de error (para que Python lo lea) y después la limpieza.
    emit({ event: 'error', error: message }, () => { cleanup(1); });
  }
}

// Ejecutado directamente: node src/bridge.js ...
if (process.argv[1] && path.resolve(process.argv[1]) === path.resolve(fileURLToPath(import.meta.url))) {
  runBridge();
}
