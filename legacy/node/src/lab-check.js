import { startDashboard } from './server/dashboard.js';
import { launchProfile } from './browser/launcher.js';
import { getProfile } from './profiles/store.js';

/**
 * Verificación automática en headless: sirve el laboratorio en un puerto efímero,
 * abre el perfil, espera a que termine el laboratorio y devuelve el informe.
 */
export async function runLabCheck(profileRef, options = {}) {
  const profile = getProfile(profileRef);
  const srv = await startDashboard({ port: 0 });
  let run;
  try {
    run = await launchProfile(profile.id, {
      headless: true,
      executablePath: options.executablePath,
      url: `${srv.url}/lab?profile=${encodeURIComponent(profile.id)}`,
    });
    await run.page.waitForFunction(() => window.__labDone === true, null, { timeout: options.timeout ?? 45000 });
    const results = await run.page.evaluate(() => window.__labResults);
    return { profile: { id: profile.id, name: profile.name }, results };
  } finally {
    if (run) await run.close();
    await srv.close();
  }
}
