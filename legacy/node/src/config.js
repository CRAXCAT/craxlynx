import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

export const APP_NAME = 'Proteus';
export const VERSION = '0.1.0';
export const ROOT_DIR = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
export const DEFAULT_DASHBOARD_PORT = 4310;
export const DASHBOARD_HOST = '127.0.0.1';

/**
 * Directorio de datos (perfiles, user-data, etc.).
 * - PROTEUS_DATA_DIR tiene prioridad.
 * - Instalado como paquete npm (dentro de node_modules): ~/.proteus
 * - Ejecutado desde el repositorio: ./data
 */
export function dataDir() {
  if (process.env.PROTEUS_DATA_DIR) return path.resolve(process.env.PROTEUS_DATA_DIR);
  const parts = ROOT_DIR.split(/[\\/]/);
  if (parts.includes('node_modules')) return path.join(os.homedir(), '.proteus');
  return path.join(ROOT_DIR, 'data');
}

export function profilesDir() {
  return path.join(dataDir(), 'profiles');
}

export function dashboardPort() {
  const raw = process.env.PROTEUS_PORT;
  const n = raw ? Number(raw) : DEFAULT_DASHBOARD_PORT;
  return Number.isInteger(n) && n > 0 && n < 65536 ? n : DEFAULT_DASHBOARD_PORT;
}
