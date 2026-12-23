import crypto from 'node:crypto';

export function sha256(...parts) {
  return crypto.createHash('sha256').update(parts.join('|')).digest('hex');
}

export function randomSeed(byteLength = 16) {
  return crypto.randomBytes(byteLength).toString('hex');
}

export function randomId(prefix = 'p', bytes = 4) {
  return `${prefix}_${crypto.randomBytes(bytes).toString('hex')}`;
}

/** PRNG determinista (mulberry32) con utilidades. */
export function createRng(seedInput) {
  let a = typeof seedInput === 'number'
    ? seedInput >>> 0
    : parseInt(sha256(String(seedInput)).slice(0, 8), 16) >>> 0;

  const next = () => {
    a |= 0;
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };

  return {
    next,
    int: (min, max) => Math.floor(next() * (max - min + 1)) + min,
    pick: (arr) => arr[Math.floor(next() * arr.length)],
    chance: (p) => next() < p,
    /** entries: [[valor, peso], ...] */
    weighted: (entries) => {
      const total = entries.reduce((sum, [, weight]) => sum + weight, 0);
      let r = next() * total;
      for (const [value, weight] of entries) {
        r -= weight;
        if (r <= 0) return value;
      }
      return entries[entries.length - 1][0];
    },
  };
}

/** Generador independiente por sección: añadir una sección no altera las demás. */
export function subRng(seed, section) {
  return createRng(`${seed}:${section}`);
}
