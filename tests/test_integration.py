"""Tests de integración: lanzan Chrome/Chromium real en headless y verifican la huella.

Se saltan automáticamente si no hay ningún navegador Chromium instalado.
"""

from __future__ import annotations

import asyncio
import base64
import json
import os
import shutil
import tempfile
import threading
import time
import unittest
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from craxlynx import config
from craxlynx.async_api import AsyncCraxLynx
from craxlynx.find_browser import BrowserNotFoundError, find_browser
from craxlynx.lab_check import run_lab_check
from craxlynx.launcher import launch_profile
from craxlynx.store import ProfileError, create_profile, delete_profile, get_profile
from craxlynx.sync_api import CraxLynx

FULL_JS = """async () => {
  const glInfo = (() => {
    const canvas = document.createElement('canvas');
    const gl = canvas.getContext('webgl');
    const ext = gl.getExtension('WEBGL_debug_renderer_info');
    return {
      vendor: gl.getParameter(ext.UNMASKED_VENDOR_WEBGL),
      renderer: gl.getParameter(ext.UNMASKED_RENDERER_WEBGL),
      webkit: gl.getParameter(gl.VENDOR),
      webkitRenderer: gl.getParameter(gl.RENDERER),
    };
  })();

  const uad = await navigator.userAgentData.getHighEntropyValues([
    'architecture', 'bitness', 'formFactors', 'fullVersionList', 'model', 'platformVersion', 'uaFullVersion', 'wow64',
  ]);

  // Ruido de canvas sobre un color sólido
  const solid = document.createElement('canvas');
  solid.width = 16; solid.height = 16;
  const sctx = solid.getContext('2d');
  sctx.fillStyle = 'rgb(120,130,140)';
  sctx.fillRect(0, 0, 16, 16);
  const img = sctx.getImageData(0, 0, 16, 16).data;
  let changed = 0, maxDelta = 0;
  const base = [120, 130, 140];
  for (let i = 0; i < img.length; i += 4) {
    for (let ch = 0; ch < 3; ch++) {
      const delta = Math.abs(img[i + ch] - base[ch]);
      if (delta > 0) { changed += 1; if (delta > maxDelta) maxDelta = delta; }
    }
  }

  const scene = () => {
    const c = document.createElement('canvas');
    c.width = 200; c.height = 50;
    const x = c.getContext('2d');
    const gr = x.createLinearGradient(0, 0, 200, 50);
    gr.addColorStop(0, '#f60'); gr.addColorStop(1, '#06c');
    x.fillStyle = gr; x.fillRect(0, 0, 200, 50);
    x.fillStyle = '#fff'; x.font = '18px sans-serif'; x.fillText('CraxLynx', 10, 30);
    return c.toDataURL();
  };
  const scene1 = scene(), scene2 = scene();

  const audioSum = async () => {
    const oc = new OfflineAudioContext(1, 4096, 44100);
    const osc = oc.createOscillator();
    osc.frequency.value = 440;
    const comp = oc.createDynamicsCompressor();
    comp.threshold.value = -50; comp.ratio.value = 12;
    osc.connect(comp); comp.connect(oc.destination); osc.start(0);
    const buffer = await oc.startRendering();
    const data = buffer.getChannelData(0);
    let sum = 0;
    for (let i = 0; i < data.length; i++) sum += Math.abs(data[i]);
    return sum;
  };
  const a1 = await audioSum(), a2 = await audioSum();

  const echo = await (await fetch('/echo')).json();
  const devices = await navigator.mediaDevices.enumerateDevices();
  const devices2 = await navigator.mediaDevices.enumerateDevices();

  return {
    webdriver: navigator.webdriver,
    ua: navigator.userAgent, platform: navigator.platform,
    languages: [...navigator.languages], hc: navigator.hardwareConcurrency, dm: navigator.deviceMemory,
    tz: Intl.DateTimeFormat().resolvedOptions().timeZone,
    intlLocale: Intl.DateTimeFormat().resolvedOptions().locale,
    locale: Intl.DateTimeFormat().resolvedOptions().locale,
    screen: {
      width: screen.width, height: screen.height, availWidth: screen.availWidth, availHeight: screen.availHeight,
      colorDepth: screen.colorDepth, dpr: devicePixelRatio,
      innerWidth: innerWidth, innerHeight: innerHeight, outerWidth: outerWidth, outerHeight: outerHeight,
    },
    gl: glInfo, uad, brands: navigator.userAgentData.brands.map((b) => ({ ...b })),
    plugins: [...navigator.plugins].map((p) => p.name),
    mimeCount: navigator.mimeTypes.length,
    canvas: { changed, maxDelta, stable: scene1 === scene2, length: scene1.length },
    audio: { a1, a2, stable: a1 === a2 },
    devices: devices.map((d) => d.kind),
    deviceIds: devices.map((d) => d.deviceId),
    deviceIds2: devices2.map((d) => d.deviceId),
    echo, chrome: typeof window.chrome,
    notif: Notification.permission,
    perm: (await navigator.permissions.query({ name: 'notifications' })).state,
  };
}"""


class EchoHandler(BaseHTTPRequestHandler):
    last_headers: dict = {}

    def do_GET(self):  # noqa: N802
        headers = {k.lower(): v for k, v in self.headers.items()}
        if self.path == "/echo":
            body = json.dumps(headers).encode("utf-8")
            self.send_response(200)
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        EchoHandler.last_headers = headers
        body = b"<!doctype html><html><head><title>CraxLynx Test</title></head><body><h1>ok</h1></body></html>"
        self.send_response(200)
        self.send_header("content-type", "text/html; charset=utf-8")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):  # noqa: D401
        pass


class IntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.browser_info = find_browser()
        except BrowserNotFoundError as exc:
            raise unittest.SkipTest(f"No hay Chrome/Chromium instalado: {exc}")

        cls._prev_data_env = os.environ.get("CRAXLYNX_DATA_DIR")
        cls._tmp_data = tempfile.mkdtemp(prefix="craxlynx-test-data-")
        os.environ["CRAXLYNX_DATA_DIR"] = cls._tmp_data

        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), EchoHandler)
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        try:
            cls.server.shutdown()
            cls.server.server_close()
        finally:
            if cls._prev_data_env is None:
                os.environ.pop("CRAXLYNX_DATA_DIR", None)
            else:
                os.environ["CRAXLYNX_DATA_DIR"] = cls._prev_data_env
            for _ in range(5):
                try:
                    shutil.rmtree(cls._tmp_data)
                    break
                except OSError:
                    time.sleep(0.2)

    def _create(self, name, **kwargs):
        kwargs.setdefault("browser_version", self.browser_info["version"]["full"])
        return create_profile(name, **kwargs)

    # ------------------------------------------------------------------ store + launcher
    def test_windows_profile_matches_fingerprint(self):
        profile = self._create("win-es", os="windows", locale="es-ES", timezone="Europe/Madrid")
        fp = profile["fingerprint"]
        run = launch_profile(profile, headless=True, url=f"{self.base}/")
        try:
            # Cabeceras reales de la petición de navegación
            h = EchoHandler.last_headers
            self.assertEqual(h.get("user-agent"), fp["userAgent"])
            self.assertEqual(h.get("sec-ch-ua-platform"), '"Windows"')
            self.assertIn(f'"Google Chrome";v="{fp["browser"]["major"]}"', h.get("sec-ch-ua", ""))
            self.assertTrue(h.get("accept-language", "").startswith("es-ES"))

            out = run.page.evaluate(FULL_JS)

            self.assertIs(out["webdriver"], False)
            self.assertEqual(out["ua"], fp["userAgent"])
            self.assertEqual(out["platform"], fp["platform"])
            self.assertEqual(out["languages"], fp["languages"])
            self.assertEqual(out["hc"], fp["hardwareConcurrency"])
            self.assertEqual(out["dm"], fp["deviceMemory"])
            self.assertEqual(out["tz"], fp["timezone"])
            self.assertEqual(out["locale"], fp["locale"])

            for key in ("width", "height", "availWidth", "availHeight", "colorDepth", "innerWidth", "innerHeight", "outerWidth", "outerHeight"):
                self.assertEqual(out["screen"][key], fp["screen"][key], f"screen.{key}")
            self.assertEqual(out["screen"]["dpr"], fp["screen"]["deviceScaleFactor"])

            self.assertEqual(out["gl"]["vendor"], fp["webgl"]["vendor"])
            self.assertEqual(out["gl"]["renderer"], fp["webgl"]["renderer"])
            self.assertEqual(out["gl"]["webkit"], "WebKit")
            self.assertEqual(out["gl"]["webkitRenderer"], "WebKit WebGL")

            self.assertEqual(out["brands"], fp["uaCH"]["brands"])
            uad = out["uad"]
            for key in ("platform", "platformVersion", "architecture", "bitness", "model", "fullVersionList"):
                self.assertEqual(uad[key], fp["uaCH"][key], f"uaData.{key}")
            self.assertEqual(uad["uaFullVersion"], fp["browser"]["fullVersion"])
            self.assertIs(uad["mobile"], False)
            self.assertEqual(uad["formFactors"], ["Desktop"])

            self.assertEqual(len(out["plugins"]), 5)
            self.assertIn("PDF Viewer", out["plugins"])
            self.assertEqual(out["mimeCount"], 2)

            self.assertTrue(out["canvas"]["stable"])
            self.assertGreater(out["canvas"]["changed"], 0)
            self.assertLessEqual(out["canvas"]["maxDelta"], 1)
            self.assertTrue(out["audio"]["stable"], f"audio inestable: {out['audio']['a1']} vs {out['audio']['a2']}")
            self.assertTrue(out["audio"]["a1"] != 0)

            self.assertEqual(out["devices"], [d["kind"] for d in fp["media"]["devices"]])
            self.assertEqual(out["deviceIds"], [d["deviceId"] for d in fp["media"]["devices"]])
            self.assertEqual(out["deviceIds"], out["deviceIds2"])
            self.assertEqual(out["notif"], out["perm"])

            echo = out["echo"]
            self.assertEqual(echo.get("user-agent"), fp["userAgent"])
            self.assertEqual(echo.get("sec-ch-ua-platform"), '"Windows"')
            self.assertIn(f'"Google Chrome";v="{fp["browser"]["major"]}"', echo.get("sec-ch-ua", ""))
            self.assertEqual(echo.get("sec-ch-ua-mobile"), "?0")
            self.assertTrue(echo.get("accept-language", "").startswith("es-ES"))
            self.assertEqual(out["chrome"], "object")

            self.assertEqual(run.fingerprint, fp)
        finally:
            run.close()

    def test_macos_cross_os_and_session_persistence(self):
        profile = self._create("mac-us", os="macos", locale="en-US", timezone="America/New_York")
        fp = profile["fingerprint"]
        pid = profile["id"]

        run = launch_profile(profile, headless=True, url=f"{self.base}/")
        try:
            self.assertEqual(EchoHandler.last_headers.get("sec-ch-ua-platform"), '"macOS"')
            self.assertEqual(EchoHandler.last_headers.get("user-agent"), fp["userAgent"])
            first = run.page.evaluate(FULL_JS)
            self.assertEqual(first["platform"], "MacIntel")
            self.assertEqual(first["languages"], ["en-US", "en"])
            self.assertEqual(first["tz"], "America/New_York")
            self.assertEqual(first["locale"], "en-US")
            self.assertEqual(first["uad"]["platform"], "macOS")
            self.assertEqual(first["uad"]["architecture"], fp["uaCH"]["architecture"])
            self.assertEqual(first["uad"]["platformVersion"], fp["uaCH"]["platformVersion"])
            self.assertIs(first["webdriver"], False)
            self.assertEqual(first["screen"]["dpr"], fp["screen"]["deviceScaleFactor"])

            run.page.evaluate("() => localStorage.setItem('craxlynx-test', 'persistente')")
            # Las cookies persistentes (con caducidad) sobreviven al cierre; las de sesión
            # sin expires las descarta Chrome al reiniciar, igual que en Chrome normal.
            run.context.add_cookies([{
                "name": "craxlynx_cookie", "value": "ok", "url": self.base,
                "expires": time.time() + 3600,
            }])
            time.sleep(0.4)
        finally:
            run.close()

        run = launch_profile(get_profile(pid), headless=True, url=f"{self.base}/")
        try:
            second = run.page.evaluate("""() => ({
              ls: localStorage.getItem('craxlynx-test'), cookie: document.cookie,
              webdriver: navigator.webdriver, platform: navigator.platform,
              tz: Intl.DateTimeFormat().resolvedOptions().timeZone,
            })""")
            self.assertEqual(second["ls"], "persistente")
            self.assertIn("craxlynx_cookie=ok", second["cookie"])
            self.assertIs(second["webdriver"], False)
            self.assertEqual(second["platform"], "MacIntel")
            self.assertEqual(second["tz"], "America/New_York")
        finally:
            run.close()

    def test_lab_check_reports_no_failures(self):
        profile = self._create("lab-linux", os="linux", locale="pt-BR")
        report = run_lab_check(profile["id"])
        results = report["results"]
        failed = [c for c in results["checks"] if c["status"] == "fail"]
        self.assertEqual(failed, [], f"Fallos del laboratorio: {json.dumps(failed, indent=2)}")
        self.assertGreaterEqual(results["summary"]["ok"], 30)
        self.assertEqual(results["summary"]["total"], len(results["checks"]))
        self.assertEqual(report["profile"]["id"], profile["id"])

    # ------------------------------------------------------------------ API síncrona
    def test_sync_api_ephemeral_profile_is_removed(self):
        with CraxLynx(os="macos", locale="en-US", timezone="America/New_York", headless=True) as browser:
            fp = browser.fingerprint
            self.assertTrue(browser.ephemeral)
            self.assertEqual(fp["os"], "macos")
            self.assertEqual(fp["platform"], "MacIntel")
            pid = browser.profile["id"]
            ephemeral_root = browser._cleanup_path
            self.assertTrue(ephemeral_root)
            # El perfil efímero vive en un directorio temporal, no en los datos del usuario
            self.assertTrue((Path(ephemeral_root) / "profiles" / pid / "profile.json").is_file())
            self.assertFalse((config.data_dir() / "profiles" / pid).exists())

            # La pestaña inicial se expone como browser.page (evita un about:blank extra)
            self.assertIs(browser.page, browser.pages[0])
            self.assertEqual(len(browser.pages), 1)
            page = browser.new_page()
            self.assertEqual(len(browser.pages), 2)

            page.goto(self.base + "/", wait_until="domcontentloaded")
            self.assertEqual(page.title(), "CraxLynx Test")

            h = EchoHandler.last_headers
            self.assertEqual(h.get("user-agent"), fp["userAgent"])
            self.assertEqual(h.get("sec-ch-ua-platform"), '"macOS"')
            self.assertTrue(h.get("accept-language", "").startswith("en-US"))

            out = page.evaluate(FULL_JS)
            self.assertIs(out["webdriver"], False)
            self.assertEqual(out["ua"], fp["userAgent"])
            self.assertEqual(out["platform"], "MacIntel")
            self.assertEqual(out["languages"], ["en-US", "en"])
            self.assertEqual(out["tz"], "America/New_York")
            self.assertEqual(out["intlLocale"], "en-US")
            self.assertEqual(out["screen"]["width"], fp["screen"]["width"])
            self.assertEqual(out["screen"]["height"], fp["screen"]["height"])
            self.assertEqual(out["screen"]["outerWidth"], fp["screen"]["outerWidth"])
            self.assertEqual(out["screen"]["outerHeight"], fp["screen"]["outerHeight"])
            self.assertEqual(out["screen"]["dpr"], fp["screen"]["deviceScaleFactor"])
            self.assertEqual(out["gl"]["renderer"], fp["webgl"]["renderer"])
            self.assertEqual(out["gl"]["vendor"], fp["webgl"]["vendor"])
            self.assertEqual(out["uad"]["platform"], "macOS")
            self.assertEqual(out["uad"]["architecture"], fp["uaCH"]["architecture"])
            self.assertEqual(out["uad"]["fullVersionList"], fp["uaCH"]["fullVersionList"])
            self.assertEqual(out["brands"], fp["uaCH"]["brands"])
            self.assertEqual(len(out["plugins"]), 5)
            self.assertGreater(out["canvas"]["changed"], 0)
            self.assertTrue(out["canvas"]["stable"])
            self.assertTrue(out["audio"]["stable"])

            echo = out["echo"]
            self.assertEqual(echo.get("user-agent"), fp["userAgent"])
            self.assertEqual(echo.get("sec-ch-ua-platform"), '"macOS"')
            self.assertTrue(echo.get("accept-language", "").startswith("en-US"))

        # El perfil efímero y su user-data desaparecen al cerrar
        self.assertFalse((config.data_dir() / "profiles" / pid).exists())
        self.assertFalse(Path(ephemeral_root).exists())

    def test_sync_api_persistent_profile_keeps_cookies_and_fingerprint(self):
        name = f"py-test-{uuid.uuid4().hex[:8]}"
        profile_id = None
        try:
            with CraxLynx(os="windows", locale="es-ES", name=name, persist=True, headless=True) as browser:
                profile_id = browser.profile["id"]
                fp1 = browser.fingerprint
                self.assertFalse(browser.ephemeral)
                page = browser.new_page()
                page.goto(self.base + "/", wait_until="domcontentloaded")
                browser.context.add_cookies([{
                    "name": "craxlynx_py", "value": "ok", "url": self.base,
                    "expires": time.time() + 3600,
                }])
                page.evaluate("() => localStorage.setItem('craxlynx_py', 'persistente')")
                time.sleep(0.4)

            self.assertTrue((config.data_dir() / "profiles" / profile_id / "profile.json").is_file())

            with CraxLynx(profile=profile_id, headless=True) as browser2:
                self.assertEqual(browser2.profile["id"], profile_id)
                self.assertEqual(browser2.fingerprint["userAgent"], fp1["userAgent"])
                self.assertEqual(browser2.fingerprint["seed"], fp1["seed"])
                page2 = browser2.new_page()
                page2.goto(self.base + "/", wait_until="domcontentloaded")
                state = page2.evaluate("() => ({ ls: localStorage.getItem('craxlynx_py'), cookie: document.cookie, webdriver: navigator.webdriver, platform: navigator.platform })")
                self.assertEqual(state["ls"], "persistente")
                self.assertIn("craxlynx_py=ok", state["cookie"])
                self.assertIs(state["webdriver"], False)
                self.assertEqual(state["platform"], "Win32")
        finally:
            if profile_id:
                try:
                    delete_profile(profile_id)
                except ProfileError:
                    pass

    def test_http_proxy_with_auth_is_used(self):
        hits = []
        expected_auth = "Basic " + base64.b64encode(b"alice:s3cret").decode()

        class TestProxy(BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802
                hits.append((self.path, self.headers.get("Proxy-Authorization") == expected_auth))
                if self.headers.get("Proxy-Authorization") != expected_auth:
                    self.send_response(407)
                    self.send_header("Proxy-Authenticate", 'Basic realm="test"')
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                try:
                    with urllib.request.urlopen(self.path, timeout=15) as upstream:
                        data = upstream.read()
                        self.send_response(upstream.status)
                        self.send_header("Content-Type", upstream.headers.get("content-type", "text/html"))
                        self.send_header("Content-Length", str(len(data)))
                        self.end_headers()
                        self.wfile.write(data)
                except Exception:  # noqa: BLE001
                    self.send_response(502)
                    self.send_header("Content-Length", "0")
                    self.end_headers()

            def log_message(self, *args):  # noqa: D401
                pass

        proxy = ThreadingHTTPServer(("127.0.0.1", 0), TestProxy)
        threading.Thread(target=proxy.serve_forever, daemon=True).start()
        proxy_port = proxy.server_address[1]
        try:
            proxy_url = f"http://alice:s3cret@127.0.0.1:{proxy_port}"
            with CraxLynx(os="windows", locale="en-US", proxy=proxy_url, headless=True) as browser:
                page = browser.page
                page.goto(f"{self.base}/via-proxy", wait_until="domcontentloaded")
                self.assertEqual(page.title(), "CraxLynx Test")
                self.assertEqual(page.evaluate("() => location.pathname"), "/via-proxy")
            authed = [path for path, ok in hits if ok and path.startswith("http://127.0.0.1:") and path.endswith("/via-proxy")]
            self.assertTrue(authed, f"La petición no pasó por el proxy con credenciales: {hits}")
        finally:
            proxy.shutdown()
            proxy.server_close()

    def test_python_api_validation_errors(self):
        with self.assertRaises(ValueError):
            CraxLynx(os="amiga")
        with self.assertRaises(ValueError):
            CraxLynx(profile="demo", locale="es-ES")
        with self.assertRaises(ProfileError):
            with CraxLynx(profile="perfil-que-no-existe-xyz"):
                pass

    # ------------------------------------------------------------------ API asíncrona
    def test_async_api_linux_identity(self):
        async def scenario():
            async with AsyncCraxLynx(os="linux", locale="pt-BR", headless=True) as browser:
                fp = browser.fingerprint
                self.assertEqual(fp["platform"], "Linux x86_64")
                self.assertTrue(browser.ephemeral)
                self.assertIs(browser.page, browser.pages[0])
                page = await browser.new_page()
                await page.goto(self.base + "/", wait_until="domcontentloaded")
                self.assertEqual(await page.title(), "CraxLynx Test")

                h = EchoHandler.last_headers
                self.assertEqual(h.get("sec-ch-ua-platform"), '"Linux"')
                self.assertEqual(h.get("user-agent"), fp["userAgent"])
                self.assertTrue(h.get("accept-language", "").startswith("pt-BR"))

                out = await page.evaluate(FULL_JS)
                self.assertIs(out["webdriver"], False)
                self.assertEqual(out["platform"], "Linux x86_64")
                self.assertEqual(out["languages"], ["pt-BR", "pt", "en"])
                self.assertEqual(out["tz"], "America/Sao_Paulo")
                self.assertEqual(out["uad"]["platform"], "Linux")
                self.assertEqual(out["gl"]["renderer"], fp["webgl"]["renderer"])
                self.assertGreater(out["canvas"]["changed"], 0)
                self.assertTrue(out["canvas"]["stable"])
                self.assertTrue(out["audio"]["stable"])
                self.assertEqual(out["echo"].get("sec-ch-ua-platform"), '"Linux"')
                pid = browser.profile["id"]
                ephemeral_root = browser._cleanup_path
            self.assertFalse((config.data_dir() / "profiles" / pid).exists())
            self.assertFalse(Path(ephemeral_root).exists())

        asyncio.run(scenario())


if __name__ == "__main__":
    unittest.main(verbosity=2)
