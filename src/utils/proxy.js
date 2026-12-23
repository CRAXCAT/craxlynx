const SUPPORTED_PROTOCOLS = new Set(['http:', 'https:', 'socks5:', 'socks4:']);

/**
 * Acepta "http://user:pass@host:port", "socks5://host:port", "host:port", etc.
 * Devuelve null si la entrada está vacía.
 */
export function parseProxy(input) {
  if (input === null || input === undefined) return null;
  const raw = String(input).trim();
  if (!raw) return null;

  let candidate = raw;
  if (!/^[a-z][a-z0-9+.-]*:\/\//i.test(candidate)) candidate = `http://${candidate}`;

  let url;
  try {
    url = new URL(candidate);
  } catch {
    throw new Error(`Proxy inválido: "${raw}"`);
  }

  if (!SUPPORTED_PROTOCOLS.has(url.protocol)) {
    throw new Error(`Protocolo de proxy no soportado: ${url.protocol.replace(':', '')} (usa http, https, socks5 o socks4)`);
  }
  if (!url.hostname) throw new Error(`Proxy inválido (falta el host): "${raw}"`);
  if (!url.port) throw new Error(`Proxy inválido (falta el puerto): "${raw}"`);

  const host = url.hostname.includes(':') ? `[${url.hostname}]` : url.hostname;
  const proxy = { server: `${url.protocol}//${host}:${url.port}` };
  if (url.username) proxy.username = decodeURIComponent(url.username);
  if (url.password) proxy.password = decodeURIComponent(url.password);
  return proxy;
}

/** Versión apta para mostrar (oculta la contraseña). */
export function maskProxy(proxy) {
  if (!proxy) return null;
  const [protocol, rest] = proxy.server.split('://');
  let auth = '';
  if (proxy.username) {
    auth = encodeURIComponent(proxy.username);
    if (proxy.password) auth += ':••••';
    auth += '@';
  }
  return `${protocol}://${auth}${rest}`;
}

export function toPlaywrightProxy(proxy) {
  if (!proxy) return undefined;
  const out = { server: proxy.server };
  if (proxy.username) out.username = proxy.username;
  if (proxy.password) out.password = proxy.password;
  return out;
}
