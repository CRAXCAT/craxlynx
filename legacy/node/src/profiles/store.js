import fs from 'node:fs';
import path from 'node:path';
import { profilesDir } from '../config.js';
import { randomId } from '../utils/random.js';
import { parseProxy, maskProxy } from '../utils/proxy.js';
import { generateFingerprint, generateSeed, OS_LIST } from './generator.js';
import { findBrowser } from '../browser/find-browser.js';

export class ProfileError extends Error {}

function profileDir(id) {
  return path.join(profilesDir(), id);
}

export function getUserDataDir(profile) {
  return path.join(profileDir(profile.id), 'user-data');
}

function profileFile(id) {
  return path.join(profileDir(id), 'profile.json');
}

function writeJsonAtomic(file, data) {
  fs.mkdirSync(path.dirname(file), { recursive: true });
  const tmp = `${file}.${process.pid}.tmp`;
  fs.writeFileSync(tmp, JSON.stringify(data, null, 2), 'utf8');
  fs.renameSync(tmp, file);
}

function normalizeName(name) {
  const clean = String(name ?? '').trim().replace(/\s+/g, ' ');
  if (!clean) throw new ProfileError('El nombre del perfil es obligatorio.');
  if (clean.length > 60) throw new ProfileError('El nombre no puede superar 60 caracteres.');
  if (/[\\/:*?"<>|]/.test(clean)) throw new ProfileError('El nombre contiene caracteres no permitidos.');
  return clean;
}

export function listProfiles() {
  const dir = profilesDir();
  if (!fs.existsSync(dir)) return [];
  const out = [];
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    if (!entry.isDirectory()) continue;
    const file = path.join(dir, entry.name, 'profile.json');
    try {
      const profile = JSON.parse(fs.readFileSync(file, 'utf8'));
      if (profile && profile.id && profile.fingerprint) out.push(profile);
    } catch {
      // Perfil corrupto o en creación: se ignora.
    }
  }
  out.sort((a, b) => String(a.createdAt).localeCompare(String(b.createdAt)));
  return out;
}

/** Resuelve un perfil por id, nombre (sin distinguir mayúsculas) o prefijo de id. */
export function getProfile(ref) {
  const query = String(ref ?? '').trim();
  if (!query) throw new ProfileError('Indica el id o nombre del perfil.');
  const profiles = listProfiles();

  const byId = profiles.find((p) => p.id === query);
  if (byId) return byId;

  const lower = query.toLowerCase();
  const byName = profiles.filter((p) => p.name.toLowerCase() === lower);
  if (byName.length === 1) return byName[0];

  const byPrefix = profiles.filter((p) => p.id.startsWith(query));
  if (byPrefix.length === 1) return byPrefix[0];
  if (byPrefix.length > 1) {
    throw new ProfileError(`El prefijo "${query}" coincide con varios perfiles: ${byPrefix.map((p) => p.id).join(', ')}`);
  }
  throw new ProfileError(`No existe ningún perfil que coincida con "${query}".`);
}

export function saveProfile(profile) {
  profile.updatedAt = new Date().toISOString();
  writeJsonAtomic(profileFile(profile.id), profile);
  return profile;
}

export function createProfile(opts = {}) {
  const name = normalizeName(opts.name);
  const existing = listProfiles();
  if (existing.some((p) => p.name.toLowerCase() === name.toLowerCase())) {
    throw new ProfileError(`Ya existe un perfil llamado "${name}".`);
  }

  const os = opts.os || undefined;
  if (os && !OS_LIST.includes(os)) {
    throw new ProfileError(`Sistema operativo no soportado: "${os}" (usa ${OS_LIST.join(', ')}).`);
  }

  let proxy;
  try {
    proxy = parseProxy(opts.proxy);
  } catch (err) {
    throw new ProfileError(err.message);
  }
  const seed = opts.seed ? String(opts.seed).trim() : generateSeed();
  if (!seed || seed.length > 128) throw new ProfileError('La semilla debe tener entre 1 y 128 caracteres.');

  // Si no se indica versión, se usa la del navegador instalado para que UA y motor encajen.
  let browserVersion = opts.browserVersion;
  if (!browserVersion) {
    try {
      browserVersion = findBrowser().version.full;
    } catch {
      browserVersion = undefined;
    }
  }

  const fingerprint = generateFingerprint({
    seed,
    os,
    locale: opts.locale || undefined,
    timezone: opts.timezone || undefined,
    browserVersion,
  });

  let id = randomId('p', 4);
  while (existing.some((p) => p.id === id)) id = randomId('p', 4);

  const now = new Date().toISOString();
  const profile = {
    schemaVersion: 1,
    id,
    name,
    notes: String(opts.notes ?? '').slice(0, 500),
    createdAt: now,
    updatedAt: now,
    seed,
    proxy,
    browser: { ...fingerprint.browser },
    launch: { extraArgs: [] },
    fingerprint,
  };

  fs.mkdirSync(getUserDataDir(profile), { recursive: true });
  saveProfile(profile);
  return profile;
}

/** patch: { name?, notes?, proxy? } — proxy: undefined no cambia, null/'' lo elimina. */
export function updateProfile(ref, patch = {}) {
  const profile = getProfile(ref);

  if (patch.name !== undefined) {
    const name = normalizeName(patch.name);
    const clash = listProfiles().some((p) => p.id !== profile.id && p.name.toLowerCase() === name.toLowerCase());
    if (clash) throw new ProfileError(`Ya existe un perfil llamado "${name}".`);
    profile.name = name;
  }
  if (patch.notes !== undefined) {
    profile.notes = String(patch.notes ?? '').slice(0, 500);
  }
  if (patch.proxy !== undefined) {
    try {
      profile.proxy = parseProxy(patch.proxy);
    } catch (err) {
      throw new ProfileError(err.message);
    }
  }
  return saveProfile(profile);
}

export function deleteProfile(ref) {
  const profile = getProfile(ref);
  try {
    fs.rmSync(profileDir(profile.id), { recursive: true, force: true });
  } catch (err) {
    throw new ProfileError(`No se pudo borrar el perfil (¿está el navegador abierto?): ${err.message}`);
  }
  return profile;
}

/** Datos del perfil sin contraseña de proxy, para API/UI. */
export function publicProfile(profile) {
  const fp = profile.fingerprint;
  return {
    id: profile.id,
    name: profile.name,
    notes: profile.notes || '',
    createdAt: profile.createdAt,
    updatedAt: profile.updatedAt,
    seed: profile.seed,
    browser: profile.browser,
    proxy: profile.proxy
      ? { server: profile.proxy.server, hasAuth: Boolean(profile.proxy.username), masked: maskProxy(profile.proxy) }
      : null,
    fingerprint: fp,
  };
}
