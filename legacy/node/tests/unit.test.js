import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {
  generateFingerprint,
  buildBrands,
  generateSeed,
  LOCALES,
  OS_LIST,
} from '../src/profiles/generator.js';
import { parseProxy, maskProxy, toPlaywrightProxy } from '../src/utils/proxy.js';
import { syncFingerprintVersion } from '../src/browser/launcher.js';
import {
  createProfile,
  deleteProfile,
  getProfile,
  listProfiles,
  updateProfile,
  publicProfile,
  getUserDataDir,
  ProfileError,
} from '../src/profiles/store.js';

test('generateFingerprint es determinista con la misma semilla', () => {
  const a = generateFingerprint({ seed: 'semilla-fija-123', os: 'windows', locale: 'es-ES', browserVersion: '159.0.8154.108' });
  const b = generateFingerprint({ seed: 'semilla-fija-123', os: 'windows', locale: 'es-ES', browserVersion: '159.0.8154.108' });
  assert.deepEqual(a, b);
});

test('semillas distintas producen huellas distintas', () => {
  const a = generateFingerprint({ seed: 'aaaaaaaa', browserVersion: '159.0.0.0' });
  const b = generateFingerprint({ seed: 'bbbbbbbb', browserVersion: '159.0.0.0' });
  assert.notDeepEqual(a, b);
  assert.equal(a.seed, 'aaaaaaaa');
  assert.equal(b.seed, 'bbbbbbbb');
});

test('cada sistema operativo genera UA, plataforma y UA-CH coherentes', () => {
  const expected = {
    windows: { platform: 'Win32', uaPlatform: 'Windows', uaPart: 'Windows NT 10.0; Win64; x64', arch: ['x86'] },
    macos: { platform: 'MacIntel', uaPlatform: 'macOS', uaPart: 'Macintosh; Intel Mac OS X 10_15_7', arch: ['arm', 'x86'] },
    linux: { platform: 'Linux x86_64', uaPlatform: 'Linux', uaPart: 'X11; Linux x86_64', arch: ['x86'] },
  };

  for (const os of OS_LIST) {
    for (let i = 0; i < 20; i += 1) {
      const fp = generateFingerprint({ seed: `coherencia-${os}-${i}`, os, browserVersion: '159.0.8154.108' });
      const e = expected[os];
      assert.equal(fp.os, os);
      assert.equal(fp.platform, e.platform);
      assert.ok(fp.userAgent.includes(e.uaPart), `${os}: UA inesperado ${fp.userAgent}`);
      assert.ok(fp.userAgent.includes(`Chrome/${fp.browser.major}.0.0.0`));
      assert.equal(fp.uaCH.platform, e.uaPlatform);
      assert.ok(e.arch.includes(fp.uaCH.architecture));
      assert.equal(fp.uaCH.bitness, '64');
      assert.equal(fp.uaCH.mobile, false);
      assert.ok(fp.uaCH.brands.some((b) => b.brand === 'Google Chrome' && b.version === String(fp.browser.major)));
      assert.equal(fp.uaCH.brands.length, 3);
      assert.deepEqual(
        fp.uaCH.brands.map((b) => b.brand),
        fp.uaCH.fullVersionList.map((b) => b.brand),
      );
      assert.ok(fp.languages[0] === fp.locale);
      assert.ok(fp.screen.availHeight <= fp.screen.height);
      assert.ok(fp.screen.innerHeight < fp.screen.availHeight);
      assert.ok(fp.webgl.renderer.startsWith('ANGLE ('));
      if (os === 'macos' && fp.uaCH.architecture === 'arm') {
        assert.match(fp.webgl.renderer, /Apple/);
        assert.equal(fp.uaCH.architecture, 'arm');
      }
      if (os === 'macos' && fp.uaCH.architecture === 'x86') {
        assert.match(fp.webgl.renderer, /Intel Inc\./);
      }
    }
  }
});

test('todos los locales tienen zona horaria válida e idiomas coherentes', () => {
  for (const [locale, cfg] of Object.entries(LOCALES)) {
    const fp = generateFingerprint({ seed: `loc-${locale}`, os: 'windows', locale, browserVersion: '159.0.0.0' });
    assert.equal(fp.locale, locale);
    assert.deepEqual(fp.languages, cfg.languages);
    assert.equal(fp.timezone, cfg.timezone);
    assert.doesNotThrow(() => new Intl.DateTimeFormat('en-US', { timeZone: fp.timezone }));
  }
});

test('locale y zona horaria personalizados', () => {
  const fp = generateFingerprint({ seed: 'custom', os: 'linux', locale: 'ja-JP', timezone: 'Asia/Tokyo', browserVersion: '159.0.0.0' });
  assert.equal(fp.locale, 'ja-JP');
  assert.deepEqual(fp.languages, ['ja-JP', 'ja', 'en']);
  assert.equal(fp.timezone, 'Asia/Tokyo');
  assert.throws(() => generateFingerprint({ seed: 'x', timezone: 'Marte/Olimpo' }), /Zona horaria inválida/);
  assert.throws(() => generateFingerprint({ seed: 'x', locale: 'no valido!!' }), /Locale inválido/);
  assert.throws(() => generateFingerprint({ seed: 'x', os: 'amiga' }), /Sistema operativo no soportado/);
});

test('buildBrands genera marcas Grease + Chrome + Chromium', () => {
  for (const major of [120, 131, 140, 158, 159, 160]) {
    const { brands, fullVersionList } = buildBrands(major, `${major}.0.100.1`);
    assert.equal(brands.length, 3);
    assert.equal(fullVersionList.length, 3);
    assert.ok(brands.some((b) => b.brand === 'Google Chrome' && b.version === String(major)));
    assert.ok(brands.some((b) => b.brand === 'Chromium' && b.version === String(major)));
    assert.ok(brands.some((b) => b.brand.startsWith('Not')));
    assert.ok(fullVersionList.some((b) => b.brand === 'Google Chrome' && b.version === `${major}.0.100.1`));
  }
  // Chrome 159 usa "Not/A)Brand" v="8" en el índice 1 (igual que Chrome real)
  const { brands } = buildBrands(159, '159.0.8154.108');
  assert.deepEqual(brands.map((b) => b.brand), ['Google Chrome', 'Not/A)Brand', 'Chromium']);
  assert.equal(brands[1].version, '8');
});

test('generateSeed produce semillas hexadecimales únicas', () => {
  const seeds = new Set(Array.from({ length: 50 }, () => generateSeed()));
  assert.equal(seeds.size, 50);
  for (const seed of seeds) assert.match(seed, /^[0-9a-f]{32}$/);
});

test('parseProxy acepta formatos habituales y rechaza inválidos', () => {
  assert.deepEqual(parseProxy('http://user:pass@1.2.3.4:8080'), { server: 'http://1.2.3.4:8080', username: 'user', password: 'pass' });
  assert.deepEqual(parseProxy('1.2.3.4:8080'), { server: 'http://1.2.3.4:8080' });
  assert.deepEqual(parseProxy('socks5://host.example:1080'), { server: 'socks5://host.example:1080' });
  assert.deepEqual(parseProxy('http://us%40r:p%3Ass@host:3128'), { server: 'http://host:3128', username: 'us@r', password: 'p:ss' });
  assert.equal(parseProxy(''), null);
  assert.equal(parseProxy(null), null);
  assert.throws(() => parseProxy('http://host'), /falta el puerto/);
  assert.throws(() => parseProxy('ftp://host:21'), /no soportado/);

  const proxy = parseProxy('http://user:secret@host:8080');
  assert.equal(maskProxy(proxy), 'http://user:••••@host:8080');
  assert.deepEqual(toPlaywrightProxy(proxy), { server: 'http://host:8080', username: 'user', password: 'secret' });
  assert.equal(toPlaywrightProxy(null), undefined);
});

test('syncFingerprintVersion actualiza solo la versión del navegador y conserva el resto', () => {
  const fp = generateFingerprint({ seed: 'sync-test', os: 'windows', locale: 'es-ES', browserVersion: '158.0.100.1' });
  const profile = { seed: 'sync-test', fingerprint: structuredClone(fp), browser: { ...fp.browser } };
  // No debe tocar nada si la versión coincide
  const same = syncFingerprintVersion(profile, { major: 158, full: '158.0.100.1' });
  assert.equal(same, profile.fingerprint);

  const updated = syncFingerprintVersion(profile, { major: 159, full: '159.0.8154.108' });
  assert.equal(updated.browser.major, 159);
  assert.equal(updated.browser.fullVersion, '159.0.8154.108');
  assert.ok(updated.userAgent.includes('Chrome/159.0.0.0'));
  assert.equal(updated.platform, fp.platform);
  assert.deepEqual(updated.screen, fp.screen);
  assert.deepEqual(updated.webgl, fp.webgl);
  assert.deepEqual(updated.uaCH.brands, buildBrands(159, '159.0.8154.108').brands);
  assert.equal(profile.browser.major, 159);
});

test('almacén de perfiles: crear, listar, resolver, actualizar y borrar', () => {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'proteus-store-'));
  const previous = process.env.PROTEUS_DATA_DIR;
  process.env.PROTEUS_DATA_DIR = tmp;
  try {
    assert.throws(() => createProfile({ name: '   ' }), ProfileError);

    const p1 = createProfile({ name: 'Tienda ES', os: 'windows', locale: 'es-ES', seed: 'semilla-1', browserVersion: '159.0.0.0', notes: 'primera' });
    assert.match(p1.id, /^p_[0-9a-f]{8}$/);
    assert.equal(p1.fingerprint.locale, 'es-ES');
    assert.ok(fs.existsSync(getUserDataDir(p1)));

    assert.throws(() => createProfile({ name: 'tienda es' }), /Ya existe un perfil/);
    assert.throws(() => createProfile({ name: 'x', proxy: 'http://host' }), /falta el puerto/);

    const p2 = createProfile({ name: 'Shop US', os: 'macos', locale: 'en-US', seed: 'semilla-2', browserVersion: '159.0.0.0', proxy: 'http://u:p@1.2.3.4:8080' });
    assert.equal(listProfiles().length, 2);
    assert.equal(getProfile('Tienda ES').id, p1.id);
    assert.equal(getProfile(p1.id.slice(0, 6)).id, p1.id);
    assert.equal(getProfile(p2.id).name, 'Shop US');
    assert.throws(() => getProfile('no-existe'), /No existe ningún perfil/);

    const pub = publicProfile(p2);
    assert.equal(pub.proxy.masked, 'http://u:••••@1.2.3.4:8080');
    assert.equal(JSON.stringify(pub).includes('"password"'), false);
    assert.equal(JSON.stringify(pub).includes('"p"'), false);

    const upd = updateProfile('Shop US', { name: 'Shop US 2', notes: 'editado', proxy: null });
    assert.equal(upd.name, 'Shop US 2');
    assert.equal(upd.notes, 'editado');
    assert.equal(upd.proxy, null);
    assert.throws(() => updateProfile(p1.id, { name: 'shop us 2' }), /Ya existe un perfil/);

    const upd2 = updateProfile(p1.id, { proxy: 'socks5://host:1080' });
    assert.equal(upd2.proxy.server, 'socks5://host:1080');

    // Persistencia en disco
    const reread = JSON.parse(fs.readFileSync(path.join(tmp, 'profiles', p1.id, 'profile.json'), 'utf8'));
    assert.equal(reread.name, 'Tienda ES');
    assert.equal(reread.proxy.server, 'socks5://host:1080');

    deleteProfile(p1.id);
    assert.equal(listProfiles().length, 1);
    assert.equal(fs.existsSync(path.join(tmp, 'profiles', p1.id)), false);
  } finally {
    if (previous === undefined) delete process.env.PROTEUS_DATA_DIR;
    else process.env.PROTEUS_DATA_DIR = previous;
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});
