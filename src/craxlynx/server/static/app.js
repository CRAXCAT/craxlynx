/* CraxLynx · Dashboard (JS sin dependencias) */
(() => {
  'use strict';

  const state = {
    meta: null,
    profiles: [],
    headless: localStorage.getItem('craxlynx.headless') === '1',
    editingId: null,
  };

  const $ = (sel) => document.querySelector(sel);
  const els = {
    browserBadge: $('#browser-badge'),
    headlessToggle: $('#headless-toggle'),
    localeSelect: $('#locale-select'),
    createForm: $('#create-form'),
    createError: $('#create-error'),
    createBtn: $('#create-btn'),
    profilesGrid: $('#profiles-grid'),
    profilesCount: $('#profiles-count'),
    emptyState: $('#empty-state'),
    refreshBtn: $('#refresh-btn'),
    editDialog: $('#edit-dialog'),
    editForm: $('#edit-form'),
    editError: $('#edit-error'),
    editSubtitle: $('#edit-subtitle'),
    editCancel: $('#edit-cancel'),
    clearProxyWrap: $('#clear-proxy-wrap'),
    verifyDialog: $('#verify-dialog'),
    verifySubtitle: $('#verify-subtitle'),
    verifySummary: $('#verify-summary'),
    verifyBody: $('#verify-body'),
    verifyRaw: $('#verify-raw'),
    verifyClose: $('#verify-close'),
    toasts: $('#toasts'),
  };

  const esc = (value) => String(value ?? '').replace(/[&<>"']/g, (ch) => (
    { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch]
  ));

  const OS_LABELS = { windows: 'Windows', macos: 'macOS', linux: 'Linux' };

  async function api(method, url, body) {
    const options = { method, headers: {} };
    if (body !== undefined) {
      options.headers['content-type'] = 'application/json';
      options.body = JSON.stringify(body);
    }
    const res = await fetch(url, options);
    let data = null;
    try { data = await res.json(); } catch { /* sin cuerpo */ }
    if (!res.ok) throw new Error(data && data.error ? data.error : `Error ${res.status}`);
    return data;
  }

  function toast(message, type = 'info') {
    const el = document.createElement('div');
    el.className = `toast toast-${type}`;
    el.textContent = message;
    els.toasts.appendChild(el);
    setTimeout(() => el.remove(), 4800);
  }

  // ------------------------------------------------------------------- meta
  async function loadMeta() {
    try {
      const meta = await api('GET', '/api/meta');
      state.meta = meta;

      if (meta.browser.found) {
        els.browserBadge.textContent = `Chrome ${meta.browser.version.major} detectado`;
        els.browserBadge.className = 'badge badge-ok';
        els.browserBadge.title = meta.browser.path;
      } else {
        els.browserBadge.textContent = 'Navegador no encontrado';
        els.browserBadge.className = 'badge badge-danger';
        els.browserBadge.title = meta.browser.error || '';
      }

      for (const loc of meta.locales) {
        const opt = document.createElement('option');
        opt.value = loc.code;
        opt.textContent = `${loc.code} · ${loc.timezone}`;
        els.localeSelect.appendChild(opt);
      }
    } catch (err) {
      els.browserBadge.textContent = 'Error de conexión';
      els.browserBadge.className = 'badge badge-danger';
    }
  }

  // --------------------------------------------------------------- profiles
  async function loadProfiles() {
    try {
      const data = await api('GET', '/api/profiles');
      state.profiles = data.profiles;
      renderProfiles();
    } catch (err) {
      toast(err.message, 'error');
    }
  }

  function fact(label, value, cls = '') {
    return `<div><dt>${esc(label)}</dt><dd class="${cls}">${esc(value)}</dd></div>`;
  }

  function profileCard(profile) {
    const fp = profile.fingerprint;
    const osLabel = OS_LABELS[fp.os] || fp.os;
    const proxyText = profile.proxy ? profile.proxy.masked : 'Sin proxy';
    const uaCH = `${fp.uaCH.platform} ${fp.uaCH.platformVersion} · ${fp.uaCH.architecture}/${fp.uaCH.bitness}`.replace(/\s+/g, ' ').trim();
    const screen = `${fp.screen.width}×${fp.screen.height} @${fp.screen.deviceScaleFactor}x · ventana ${fp.screen.innerWidth}×${fp.screen.innerHeight}`;

    return `
      <article class="profile-card" data-id="${esc(profile.id)}">
        <div class="profile-head">
          <div>
            <h3>${esc(profile.name)}</h3>
            <code class="profile-id">${esc(profile.id)}</code>
          </div>
          <span class="badge badge-os">${esc(osLabel)}</span>
        </div>

        <dl class="facts">
          ${fact('Chrome', `${fp.browser.major} · ${uaCH}`)}
          ${fact('Idioma', `${fp.locale} · ${fp.timezone}`)}
          ${fact('Pantalla', screen)}
          ${fact('Hardware', `${fp.hardwareConcurrency} hilos · ${fp.deviceMemory} GB RAM`)}
          ${fact('GPU', fp.webgl.renderer, 'truncate')}
          ${fact('Proxy', proxyText, profile.proxy ? 'mono' : '')}
        </dl>

        ${profile.notes ? `<p class="notes">${esc(profile.notes)}</p>` : ''}

        <details>
          <summary>User-Agent y detalles</summary>
          <code>${esc(fp.userAgent)}</code>
          <code>Semilla: ${esc(profile.seed)}</code>
          <code>WebGL: ${esc(fp.webgl.vendor)}</code>
        </details>

        <div class="profile-actions">
          <button type="button" class="btn btn-primary btn-sm" data-action="lab">Abrir lab</button>
          <button type="button" class="btn btn-ghost btn-sm" data-action="browse">Navegar</button>
          <button type="button" class="btn btn-ghost btn-sm" data-action="verify">Verificar</button>
          <button type="button" class="btn btn-ghost btn-sm" data-action="edit">Editar</button>
          <button type="button" class="btn btn-danger btn-sm" data-action="delete">Eliminar</button>
        </div>
      </article>`;
  }

  function renderProfiles() {
    const profiles = state.profiles;
    els.profilesGrid.innerHTML = profiles.map(profileCard).join('');
    els.emptyState.hidden = profiles.length > 0;
    els.profilesCount.textContent = profiles.length === 1
      ? '1 perfil · aislamiento total entre sesiones'
      : `${profiles.length} perfiles · aislamiento total entre sesiones`;
  }

  // ----------------------------------------------------------------- create
  els.createForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    els.createError.hidden = true;
    const data = new FormData(els.createForm);
    const payload = {
      name: String(data.get('name') || '').trim(),
      os: String(data.get('os') || ''),
      locale: String(data.get('locale') || ''),
      timezone: String(data.get('timezone') || '').trim(),
      proxy: String(data.get('proxy') || '').trim(),
      seed: String(data.get('seed') || '').trim(),
      notes: String(data.get('notes') || '').trim(),
    };
    for (const key of ['os', 'locale', 'timezone', 'proxy', 'seed']) {
      if (!payload[key]) delete payload[key];
    }

    els.createBtn.disabled = true;
    els.createBtn.textContent = 'Creando…';
    try {
      const { profile } = await api('POST', '/api/profiles', payload);
      els.createForm.reset();
      toast(`Perfil "${profile.name}" creado.`, 'ok');
      await loadProfiles();
    } catch (err) {
      els.createError.textContent = err.message;
      els.createError.hidden = false;
    } finally {
      els.createBtn.disabled = false;
      els.createBtn.textContent = 'Crear perfil';
    }
  });

  // ---------------------------------------------------------------- actions
  async function launchProfile(id, payload) {
    await api('POST', `/api/profiles/${encodeURIComponent(id)}/launch`, payload);
  }

  async function verifyProfile(id, button) {
    const original = button.textContent;
    button.disabled = true;
    button.textContent = 'Verificando…';
    try {
      const report = await api('POST', `/api/profiles/${encodeURIComponent(id)}/verify`);
      showVerifyReport(report);
    } catch (err) {
      toast(err.message, 'error');
    } finally {
      button.disabled = false;
      button.textContent = original;
    }
  }

  function openEdit(profile) {
    state.editingId = profile.id;
    els.editError.hidden = true;
    els.editForm.elements.name.value = profile.name;
    els.editForm.elements.notes.value = profile.notes || '';
    const proxyInput = els.editForm.elements.proxy;
    proxyInput.value = '';
    proxyInput.placeholder = profile.proxy
      ? `Actual: ${profile.proxy.masked} (vacío = mantener)`
      : 'http://usuario:clave@host:8080';
    els.editForm.elements.clearProxy.checked = false;
    els.clearProxyWrap.hidden = !profile.proxy;
    els.editSubtitle.textContent = `${profile.id} · semilla ${profile.seed.slice(0, 12)}…`;
    els.editDialog.showModal();
  }

  els.editForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (!state.editingId) return;
    els.editError.hidden = true;
    const form = els.editForm.elements;
    const patch = { name: form.name.value.trim(), notes: form.notes.value.trim() };
    if (form.clearProxy.checked) patch.proxy = null;
    else if (form.proxy.value.trim()) patch.proxy = form.proxy.value.trim();

    try {
      await api('PATCH', `/api/profiles/${encodeURIComponent(state.editingId)}`, patch);
      els.editDialog.close();
      toast('Perfil actualizado.', 'ok');
      await loadProfiles();
    } catch (err) {
      els.editError.textContent = err.message;
      els.editError.hidden = false;
    }
  });

  els.editCancel.addEventListener('click', () => els.editDialog.close());

  async function deleteProfile(profile) {
    const ok = window.confirm(`¿Eliminar el perfil "${profile.name}"?\n\nSe borrarán también sus cookies, almacenamiento y datos de navegación.`);
    if (!ok) return;
    try {
      await api('DELETE', `/api/profiles/${encodeURIComponent(profile.id)}`);
      toast(`Perfil "${profile.name}" eliminado.`, 'ok');
      await loadProfiles();
    } catch (err) {
      toast(err.message, 'error');
    }
  }

  els.profilesGrid.addEventListener('click', async (event) => {
    const button = event.target.closest('button[data-action]');
    if (!button) return;
    const card = button.closest('.profile-card');
    const id = card && card.dataset.id;
    const profile = state.profiles.find((p) => p.id === id);
    if (!profile) return;

    const action = button.dataset.action;
    try {
      if (action === 'lab') {
        await launchProfile(id, { url: `${location.origin}/lab?profile=${encodeURIComponent(id)}`, headless: false });
        toast(`Abriendo el laboratorio con "${profile.name}"…`, 'info');
      } else if (action === 'browse') {
        const input = window.prompt('URL que quieres abrir con este perfil:', 'https://example.com');
        if (input === null) return;
        const target = input.trim() || 'about:blank';
        await launchProfile(id, { url: target, headless: state.headless });
        toast(state.headless ? 'Lanzado en headless (sigue ejecutándose en segundo plano).' : `Abriendo ${target}…`, 'info');
      } else if (action === 'verify') {
        await verifyProfile(id, button);
      } else if (action === 'edit') {
        openEdit(profile);
      } else if (action === 'delete') {
        await deleteProfile(profile);
      }
    } catch (err) {
      toast(err.message, 'error');
    }
  });

  // ------------------------------------------------------------- verify UI
  const STATUS_ICON = { ok: '✓', fail: '✗', warn: '!', info: 'i' };

  function showVerifyReport(report) {
    const results = report.results || { checks: [], summary: {} };
    const summary = results.summary || { ok: 0, fail: 0, warn: 0, info: 0, total: 0 };
    els.verifySubtitle.textContent = `${report.profile.name} · ${report.profile.id}`;

    const verdict = summary.fail === 0 ? 'badge badge-ok' : 'badge badge-danger';
    const verdictText = summary.fail === 0 ? 'Huella coherente' : `${summary.fail} comprobación(es) fallida(s)`;
    els.verifySummary.innerHTML = `
      <span class="${verdict}">${esc(verdictText)}</span>
      <span class="badge badge-ok">${summary.ok} OK</span>
      <span class="badge badge-danger">${summary.fail} fallos</span>
      <span class="badge badge-muted">${summary.warn} avisos</span>
      <span class="badge badge-muted">${summary.info} datos</span>`;

    const groups = new Map();
    for (const check of results.checks) {
      if (!groups.has(check.section)) groups.set(check.section, []);
      groups.get(check.section).push(check);
    }

    els.verifyBody.innerHTML = [...groups.entries()].map(([section, checks]) => `
      <section class="check-group">
        <h4>${esc(section)}</h4>
        ${checks.map((c) => {
          const values = [];
          if (c.actual !== undefined) values.push(`<span class="${c.status === 'fail' ? 'actual-bad' : ''}"><code>${esc(c.actual)}</code></span>`);
          if (c.status === 'fail' && c.expected !== undefined) values.push(`<span class="expected">esperado: <code>${esc(c.expected)}</code></span>`);
          return `
            <div class="check-row check-${esc(c.status)}">
              <span class="check-icon">${STATUS_ICON[c.status] || '·'}</span>
              <div>
                <div class="check-name">${esc(c.name)}</div>
                ${values.length ? `<div class="check-values">${values.join(' · ')}</div>` : ''}
                ${c.hint ? `<div class="check-values">${esc(c.hint)}</div>` : ''}
              </div>
            </div>`;
        }).join('')}
      </section>`).join('');

    els.verifyRaw.textContent = JSON.stringify(results.raw ?? {}, null, 2);
    els.verifyDialog.showModal();
  }

  els.verifyClose.addEventListener('click', () => els.verifyDialog.close());

  // --------------------------------------------------------------- misc UI
  els.headlessToggle.checked = state.headless;
  els.headlessToggle.addEventListener('change', () => {
    state.headless = els.headlessToggle.checked;
    localStorage.setItem('craxlynx.headless', state.headless ? '1' : '0');
  });

  els.refreshBtn.addEventListener('click', async () => {
    await Promise.all([loadMeta(), loadProfiles()]);
    toast('Lista actualizada.', 'info');
  });

  (async () => {
    await loadMeta();
    await loadProfiles();
  })();
})();
