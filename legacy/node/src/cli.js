#!/usr/bin/env node
import fs from 'node:fs';
import path from 'node:path';
import { spawn } from 'node:child_process';
import { pathToFileURL } from 'node:url';
import { APP_NAME, dataDir, dashboardPort } from './config.js';
import {
  createProfile,
  deleteProfile,
  getProfile,
  listProfiles,
  updateProfile,
  ProfileError,
} from './profiles/store.js';
import { summarizeFingerprint, OS_LIST, LOCALES } from './profiles/generator.js';
import { maskProxy } from './utils/proxy.js';
import { findBrowser } from './browser/find-browser.js';
import { launchProfile } from './browser/launcher.js';
import { startDashboard } from './server/dashboard.js';
import { runLabCheck } from './lab-check.js';

// ------------------------------------------------------------------ helpers
const useColor = Boolean(process.stdout.isTTY) && !process.env.NO_COLOR;
const paint = (code, text) => (useColor ? `\x1b[${code}m${text}\x1b[0m` : String(text));
const c = {
  bold: (t) => paint('1', t),
  dim: (t) => paint('2', t),
  red: (t) => paint('31', t),
  green: (t) => paint('32', t),
  yellow: (t) => paint('33', t),
  cyan: (t) => paint('36', t),
  violet: (t) => paint('35', t),
};

class UsageError extends Error {}

const BOOLEAN_FLAGS = new Set(['headless', 'help', 'json', 'no-open', 'no-proxy', 'yes']);

function parseArgs(argv) {
  const positionals = [];
  const flags = {};
  for (let i = 0; i < argv.length; i += 1) {
    const arg = argv[i];
    if (arg === '--') {
      positionals.push(...argv.slice(i + 1));
      break;
    }
    if (arg === '-h' || arg === '-?') {
      flags.help = true;
      continue;
    }
    if (arg.startsWith('--')) {
      const body = arg.slice(2);
      const eq = body.indexOf('=');
      if (eq !== -1) {
        flags[body.slice(0, eq)] = body.slice(eq + 1);
        continue;
      }
      if (BOOLEAN_FLAGS.has(body)) {
        flags[body] = true;
        continue;
      }
      const next = argv[i + 1];
      if (next !== undefined && !next.startsWith('--')) {
        flags[body] = next;
        i += 1;
      } else {
        flags[body] = true;
      }
      continue;
    }
    positionals.push(arg);
  }
  return { positionals, flags };
}

function renderTable(headers, rows) {
  const widths = headers.map((h, i) => Math.max(String(h).length, ...rows.map((r) => String(r[i] ?? '').length)));
  const line = (cells) => cells.map((cell, i) => String(cell ?? '').padEnd(widths[i])).join('  ');
  console.log(c.dim(line(headers)));
  for (const row of rows) console.log(line(row));
}

function openUrl(url) {
  try {
    if (process.platform === 'win32') {
      spawn('cmd', ['/c', 'start', '', url], { detached: true, stdio: 'ignore', windowsHide: true }).unref();
    } else if (process.platform === 'darwin') {
      spawn('open', [url], { detached: true, stdio: 'ignore' }).unref();
    } else {
      spawn('xdg-open', [url], { detached: true, stdio: 'ignore' }).unref();
    }
  } catch {
    /* si no se puede abrir, el usuario visita la URL manualmente */
  }
}

function printSummary(profile) {
  const s = summarizeFingerprint(profile.fingerprint);
  const rows = [
    ['ID', profile.id],
    ['Nombre', profile.name],
    ['Sistema', `${s.os} · ${s.browser}`],
    ['User-Agent', s.userAgent],
    ['Plataforma', s.platform],
    ['UA-CH', s.uaCH],
    ['Locale', `${s.locale} · ${s.languages}`],
    ['Zona horaria', s.timezone],
    ['Hardware', s.hardware],
    ['Pantalla', s.screen],
    ['WebGL', s.webgl],
    ['Proxy', profile.proxy ? maskProxy(profile.proxy) : 'sin proxy'],
    ['Semilla', profile.seed],
  ];
  for (const [key, value] of rows) console.log(`  ${c.dim(key.padEnd(13))} ${value}`);
}

function printLaunchInfo(run) {
  const fp = run.fingerprint;
  console.log(`  ${c.dim('Navegador   ')} ${run.browser.path} ${c.dim(`(${run.browser.version.full})`)}`);
  console.log(`  ${c.dim('Perfil      ')} ${run.profile.name} · ${fp.os}/${fp.locale} · ${fp.uaCH.platform} ${fp.uaCH.platformVersion} · ${fp.uaCH.architecture}`);
  console.log(`  ${c.dim('Proxy       ')} ${run.profile.proxy ? maskProxy(run.profile.proxy) : 'sin proxy'}`);
}

function printReport(report) {
  const { checks, summary } = report.results;
  console.log('');
  console.log(`${c.violet('◈')} ${c.bold('Informe de verificación')} · ${report.profile.name} ${c.dim(`(${report.profile.id})`)}`);
  const verdict = summary.fail === 0 ? c.green('✓ huella coherente') : c.red(`✗ ${summary.fail} incoherencia(s)`);
  console.log(`  ${verdict} · ${summary.ok} OK · ${summary.fail} fallos · ${summary.warn} avisos · ${summary.info} datos`);
  console.log('');

  let currentSection = null;
  for (const check of checks) {
    if (check.section !== currentSection) {
      currentSection = check.section;
      console.log(`  ${c.bold(currentSection)}`);
    }
    const tag = {
      ok: c.green('[OK]   '),
      fail: c.red('[FALLO]'),
      warn: c.yellow('[AVISO]'),
      info: c.dim('[info] '),
    }[check.status] || '[?]';
    console.log(`    ${tag} ${check.name}${check.actual !== undefined ? `: ${check.actual}` : ''}`);
    if (check.status === 'fail' && check.expected !== undefined) {
      console.log(`            ${c.yellow('esperado:')} ${check.expected}`);
    }
    if (check.hint) console.log(`            ${c.dim(check.hint)}`);
  }
  console.log('');
}

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

/** Espera a que se cierre el navegador lanzado (o Ctrl+C). */
function waitForBrowserClose(run) {
  return new Promise((resolve) => {
    let finished = false;
    const finish = () => { if (!finished) { finished = true; resolve(); } };
    run.context.on('close', finish);
    const stop = async () => { await run.close(); finish(); };
    process.once('SIGINT', stop);
    process.once('SIGTERM', stop);
  });
}

// -------------------------------------------------------------------- help
const HELP = `
${c.violet('◈')} ${c.bold(`${APP_NAME} · navegador anti-detección para Playwright`)}

${c.bold('USO')}
  node src/cli.js <comando> [opciones]

${c.bold('PERFILES')}
  profile create <nombre> [--os=windows|macos|linux] [--locale=es-ES] [--timezone=Europe/Madrid]
                          [--proxy=http://user:pass@host:port] [--seed=texto] [--notes=texto]
  profile list
  profile show <perfil> [--json]
  profile update <perfil> [--name=...] [--notes=...] [--proxy=url | --no-proxy]
  profile delete <perfil>

${c.bold('NAVEGAR Y VERIFICAR')}
  launch <perfil> [--headless] [--url=https://...]     Abre el navegador con el perfil
  lab <perfil> [--headless]                            Abre el laboratorio de huella en el navegador
  check <perfil> [--json]                              Verificación automática en headless
  run <perfil> <script.js> [--headless] [--url=...]    Ejecuta un script de Playwright con el perfil
  dashboard [--port=4310] [--no-open]                  Levanta la interfaz web local
  info                                                 Muestra navegador detectado y rutas

${c.bold('EJEMPLOS')}
  node src/cli.js profile create tienda-es --os=windows --locale=es-ES --proxy=http://user:pass@1.2.3.4:8080
  node src/cli.js launch tienda-es --url=https://example.com
  node src/cli.js check tienda-es
  node src/cli.js run tienda-es examples/scrape-demo.js --headless
`;

const PROFILE_HELP = `
${c.bold('PERFILES')}
  profile create <nombre> [--os=windows|macos|linux] [--locale=es-ES] [--timezone=Europe/Madrid]
                          [--proxy=http://user:pass@host:port] [--seed=texto] [--notes=texto]
  profile list
  profile show <perfil> [--json]
  profile update <perfil> [--name=...] [--notes=...] [--proxy=url | --no-proxy]
  profile delete <perfil>
`;

// ---------------------------------------------------------------- commands
async function cmdProfile(positionals, flags) {
  const sub = positionals[1];
  const rest = positionals.slice(2);
  if (flags.help || !sub) {
    console.log(PROFILE_HELP);
    if (!sub && !flags.help) throw new UsageError('Indica un subcomando de profile.');
    return;
  }

  if (sub === 'create') {
    const name = flags.name || rest[0];
    if (!name || name === true) throw new UsageError('Uso: profile create <nombre> [opciones]');
    if (flags.os && !OS_LIST.includes(flags.os)) throw new UsageError(`Sistema operativo no válido. Usa: ${OS_LIST.join(', ')}`);
    const profile = createProfile({
      name,
      os: flags.os || undefined,
      locale: typeof flags.locale === 'string' ? flags.locale : undefined,
      timezone: typeof flags.timezone === 'string' ? flags.timezone : undefined,
      proxy: typeof flags.proxy === 'string' ? flags.proxy : undefined,
      seed: typeof flags.seed === 'string' ? flags.seed : undefined,
      notes: typeof flags.notes === 'string' ? flags.notes : undefined,
    });
    console.log(`${c.green('✓')} Perfil creado: ${c.bold(profile.name)}`);
    printSummary(profile);
    console.log('');
    console.log(`  Laboratorio:  ${c.cyan(`node src/cli.js lab ${profile.id}`)}`);
    console.log(`  Automatizar:  ${c.cyan(`node src/cli.js run ${profile.id} examples/scrape-demo.js --headless`)}`);
    return;
  }

  if (sub === 'list') {
    const profiles = listProfiles();
    if (!profiles.length) {
      console.log('No hay perfiles todavía. Crea uno con: node src/cli.js profile create <nombre>');
      return;
    }
    const rows = profiles.map((p) => [
      p.id,
      p.name,
      p.fingerprint.os,
      `${p.fingerprint.locale} · ${p.fingerprint.timezone}`,
      `${p.fingerprint.screen.width}×${p.fingerprint.screen.height}`,
      p.proxy ? maskProxy(p.proxy) : '—',
      String(p.createdAt).slice(0, 10),
    ]);
    renderTable(['ID', 'NOMBRE', 'OS', 'IDIOMA', 'PANTALLA', 'PROXY', 'CREADO'], rows);
    return;
  }

  if (sub === 'show') {
    const profile = getProfile(rest[0]);
    if (flags.json) {
      console.log(JSON.stringify(profile, null, 2));
      return;
    }
    printSummary(profile);
    if (profile.notes) console.log(`  ${c.dim('Notas'.padEnd(13))} ${profile.notes}`);
    console.log('');
    console.log(c.dim(JSON.stringify(profile.fingerprint, null, 2)));
    return;
  }

  if (sub === 'update') {
    const ref = rest[0];
    if (!ref) throw new UsageError('Uso: profile update <perfil> [--name=...] [--notes=...] [--proxy=url | --no-proxy]');
    const patch = {};
    if (flags.name !== undefined) patch.name = flags.name;
    if (flags.notes !== undefined) patch.notes = flags.notes === true ? '' : flags.notes;
    if (flags['no-proxy']) patch.proxy = null;
    else if (flags.proxy !== undefined) {
      if (flags.proxy === true) throw new UsageError('Indica la URL del proxy: --proxy=http://host:puerto o usa --no-proxy para quitarlo.');
      patch.proxy = flags.proxy;
    }
    if (!Object.keys(patch).length) throw new UsageError('No indicaste ningún cambio (--name, --notes, --proxy o --no-proxy).');
    const profile = updateProfile(ref, patch);
    console.log(`${c.green('✓')} Perfil actualizado: ${c.bold(profile.name)} (${profile.id})`);
    console.log(`  ${c.dim('Proxy:')} ${profile.proxy ? maskProxy(profile.proxy) : 'sin proxy'}`);
    return;
  }

  if (sub === 'delete') {
    const profile = deleteProfile(rest[0]);
    console.log(`${c.green('✓')} Perfil eliminado: ${profile.name} (${profile.id})`);
    return;
  }

  throw new UsageError(`Subcomando desconocido: "${sub}". Usa: create, list, show, update o delete.`);
}

async function cmdLaunch(positionals, flags) {
  const ref = positionals[1];
  if (!ref) throw new UsageError('Uso: launch <perfil> [--headless] [--url=https://...]');
  const profile = getProfile(ref);
  const url = typeof flags.url === 'string' ? flags.url : undefined;
  const run = await launchProfile(profile.id, { headless: Boolean(flags.headless), url });
  console.log(`${c.violet('◈')} Lanzando ${c.bold(profile.name)} ${c.dim(`(${profile.id})`)}${flags.headless ? c.dim(' · headless') : ''}`);
  printLaunchInfo(run);
  await sleep(50);
  if (url) console.log(`  ${c.dim('URL         ')} ${url}`);
  console.log(c.dim('\nCierra la ventana del navegador (o pulsa Ctrl+C) para terminar.'));
  await waitForBrowserClose(run);
}

async function cmdLab(positionals, flags) {
  const ref = positionals[1] || (typeof flags.profile === 'string' ? flags.profile : undefined);
  if (!ref) throw new UsageError('Uso: lab <perfil> [--headless]');
  const profile = getProfile(ref);

  let srv;
  try {
    srv = await startDashboard({ port: dashboardPort() });
  } catch (err) {
    if (err && err.code === 'EADDRINUSE') srv = await startDashboard({ port: 0 });
    else throw err;
  }

  const url = `${srv.url}/lab?profile=${encodeURIComponent(profile.id)}`;
  try {
    console.log(`${c.violet('◈')} Laboratorio: ${c.cyan(url)}`);
    const run = await launchProfile(profile.id, { headless: Boolean(flags.headless), url });
    printLaunchInfo(run);
    console.log(c.dim('\nEl informe se muestra en el navegador. Cierra la ventana (o pulsa Ctrl+C) para terminar.'));
    await waitForBrowserClose(run);
  } finally {
    await srv.close();
  }
}

async function cmdCheck(positionals, flags) {
  const ref = positionals[1];
  if (!ref) throw new UsageError('Uso: check <perfil> [--json]');
  const report = await runLabCheck(ref);
  if (flags.json) {
    console.log(JSON.stringify(report, null, 2));
  } else {
    printReport(report);
  }
  if (report.results.summary.fail > 0) process.exitCode = 2;
}

async function cmdRun(positionals, flags) {
  const ref = positionals[1];
  const scriptArg = positionals[2];
  if (!ref || !scriptArg) throw new UsageError('Uso: run <perfil> <script.js> [--headless] [--url=https://...]');

  const scriptPath = path.resolve(process.cwd(), scriptArg);
  if (!fs.existsSync(scriptPath)) throw new UsageError(`No existe el script: ${scriptPath}`);

  const profile = getProfile(ref);
  const url = typeof flags.url === 'string' ? flags.url : undefined;
  const run = await launchProfile(profile.id, { headless: Boolean(flags.headless), url });
  console.log(`${c.violet('◈')} ${c.bold(run.profile.name)} ${c.dim(`(${run.profile.id})`)} · Chrome ${run.fingerprint.browser.major} · ${run.fingerprint.uaCH.platform} · ${run.fingerprint.locale}${flags.headless ? ' · headless' : ''}`);
  printLaunchInfo(run);
  console.log('');

  try {
    const mod = await import(`${pathToFileURL(scriptPath).href}?t=${Date.now()}`);
    const fn = mod.default;
    if (typeof fn !== 'function') {
      throw new Error('El script debe exportar una función por defecto: export default async function ({ context, page, profile, fingerprint, log }) { ... }');
    }
    const log = (...args) => console.log(...args);
    const result = await fn({
      context: run.context,
      page: run.page,
      profile: run.profile,
      fingerprint: run.fingerprint,
      browser: run.browser,
      log,
    });
    if (result !== undefined) {
      console.log(typeof result === 'string' ? result : JSON.stringify(result, null, 2));
    }
  } finally {
    await run.close();
  }
}

async function cmdDashboard(flags) {
  const port = flags.port !== undefined ? Number(flags.port) : dashboardPort();
  if (!Number.isInteger(port) || port < 1 || port > 65535) throw new UsageError('Puerto inválido.');
  let srv;
  try {
    srv = await startDashboard({ port });
  } catch (err) {
    if (err && err.code === 'EADDRINUSE') {
      throw new Error(`El puerto ${port} está ocupado. Prueba con otro: node src/cli.js dashboard --port=${port + 1}`);
    }
    throw err;
  }
  console.log(`${c.violet('◈')} ${APP_NAME} dashboard: ${c.cyan(srv.url)}`);
  console.log(c.dim('Pulsa Ctrl+C para detener el servidor.'));
  if (!flags['no-open']) openUrl(srv.url);
  await new Promise((resolve) => {
    const stop = async () => {
      await srv.close();
      resolve();
    };
    process.once('SIGINT', stop);
    process.once('SIGTERM', stop);
  });
}

function cmdInfo() {
  console.log(`${c.violet('◈')} ${c.bold(APP_NAME)} · información del entorno`);
  console.log(`  ${c.dim('Datos        ')} ${dataDir()}`);
  console.log(`  ${c.dim('Perfiles     ')} ${listProfiles().length}`);
  console.log(`  ${c.dim('Dashboard    ')} http://127.0.0.1:${dashboardPort()}`);
  console.log(`  ${c.dim('Node         ')} ${process.version}`);
  try {
    const b = findBrowser();
    console.log(`  ${c.dim('Navegador    ')} ${b.path}`);
    console.log(`  ${c.dim('Versión      ')} ${b.version.full}`);
  } catch (err) {
    console.log(`  ${c.dim('Navegador    ')} ${c.red('no encontrado')} · ${err.message}`);
    process.exitCode = 1;
  }
  console.log(`  ${c.dim('Locales      ')} ${Object.keys(LOCALES).join(', ')}`);
}

// -------------------------------------------------------------------- main
async function main(argv) {
  // Subcomando interno usado por la interfaz Python (python/src/proteus):
  // los argumentos se pasan tal cual al puente.
  if (argv[0] === 'bridge') {
    const { runBridge } = await import('./bridge.js');
    await runBridge(argv.slice(1));
    return;
  }

  const { positionals, flags } = parseArgs(argv);
  if (flags.help && positionals.length === 0) {
    console.log(HELP);
    return;
  }
  if (flags.version) {
    console.log('0.1.0');
    return;
  }

  const command = positionals[0];
  if (!command) {
    console.log(HELP);
    return;
  }

  switch (command) {
    case 'help': console.log(HELP); return;
    case 'profile': await cmdProfile(positionals, flags); return;
    case 'launch': await cmdLaunch(positionals, flags); return;
    case 'lab': await cmdLab(positionals, flags); return;
    case 'check': await cmdCheck(positionals, flags); return;
    case 'run': await cmdRun(positionals, flags); return;
    case 'dashboard': await cmdDashboard(flags); return;
    case 'info': cmdInfo(); return;
    default:
      throw new UsageError(`Comando desconocido: "${command}". Ejecuta "node src/cli.js help".`);
  }
}

main(process.argv.slice(2)).catch((err) => {
  if (err instanceof UsageError) {
    console.error(`${c.red('✗')} ${err.message}`);
  } else if (err instanceof ProfileError) {
    console.error(`${c.red('✗')} ${err.message}`);
  } else {
    console.error(`${c.red('✗ Error:')} ${err && err.message ? err.message : String(err)}`);
    if (process.env.PROTEUS_DEBUG && err && err.stack) console.error(err.stack);
  }
  process.exitCode = 1;
});
