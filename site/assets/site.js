/* CraxLynx site · interacciones mínimas sin dependencias */
(() => {
  'use strict';

  // Pestañas de bloques de código
  document.querySelectorAll('[data-tabs]').forEach((tabs) => {
    const buttons = tabs.querySelectorAll('[data-tab]');
    const panes = tabs.querySelectorAll('[data-pane]');
    const activate = (name) => {
      buttons.forEach((b) => b.classList.toggle('active', b.dataset.tab === name));
      panes.forEach((p) => p.classList.toggle('active', p.dataset.pane === name));
    };
    buttons.forEach((b) => b.addEventListener('click', () => activate(b.dataset.tab)));
    if (buttons[0]) activate(buttons[0].dataset.tab);
  });

  // Botón "Copiar" en cada bloque de código
  if (navigator.clipboard) {
    document.querySelectorAll('.code-pane').forEach((pane) => {
      const pre = pane.querySelector('pre');
      if (!pre) return;
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'copy-btn';
      btn.textContent = 'Copiar';
      btn.addEventListener('click', async () => {
        try {
          await navigator.clipboard.writeText(pre.innerText.trim());
          btn.textContent = 'Copiado ✓';
          setTimeout(() => { btn.textContent = 'Copiar'; }, 1600);
        } catch {
          btn.textContent = 'No se pudo copiar';
        }
      });
      pane.appendChild(btn);
    });
  }
})();
