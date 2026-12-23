"""Tests unitarios de CraxLynx (sin navegador)."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import time

from craxlynx.api_common import cleanup_stale_ephemeral, normalize_os
from craxlynx.generator import (
    LOCALES,
    OS_LIST,
    FingerprintError,
    build_brands,
    generate_fingerprint,
    generate_seed,
)
from craxlynx.launcher import sync_fingerprint_version
from craxlynx.proxy import (
    ProxyError,
    mask_proxy,
    parse_proxy,
    proxy_to_url,
    to_playwright_proxy,
)
from craxlynx.store import (
    ProfileError,
    create_profile,
    delete_profile,
    get_profile,
    get_user_data_dir,
    list_profiles,
    public_profile,
    update_profile,
)


class GeneratorTests(unittest.TestCase):
    def test_deterministic_for_same_seed(self):
        a = generate_fingerprint(seed="semilla-fija-123", os="windows", locale="es-ES", browser_version="159.0.8154.108")
        b = generate_fingerprint(seed="semilla-fija-123", os="windows", locale="es-ES", browser_version="159.0.8154.108")
        self.assertEqual(a, b)

    def test_different_seeds_differ(self):
        a = generate_fingerprint(seed="aaaaaaaa", browser_version="159.0.0.0")
        b = generate_fingerprint(seed="bbbbbbbb", browser_version="159.0.0.0")
        self.assertNotEqual(a, b)
        self.assertEqual(a["seed"], "aaaaaaaa")
        self.assertEqual(b["seed"], "bbbbbbbb")
        self.assertNotEqual(json.dumps(a, sort_keys=True), json.dumps(b, sort_keys=True))

    def test_os_coherence(self):
        expected = {
            "windows": {"platform": "Win32", "ua_platform": "Windows", "ua_part": "Windows NT 10.0; Win64; x64", "arch": ["x86"]},
            "macos": {"platform": "MacIntel", "ua_platform": "macOS", "ua_part": "Macintosh; Intel Mac OS X 10_15_7", "arch": ["arm", "x86"]},
            "linux": {"platform": "Linux x86_64", "ua_platform": "Linux", "ua_part": "X11; Linux x86_64", "arch": ["x86"]},
        }
        seen_mac_arch = set()
        for os_name in OS_LIST:
            for i in range(20):
                fp = generate_fingerprint(seed=f"coherencia-{os_name}-{i}", os=os_name, browser_version="159.0.8154.108")
                exp = expected[os_name]
                self.assertEqual(fp["os"], os_name)
                self.assertEqual(fp["platform"], exp["platform"])
                self.assertIn(exp["ua_part"], fp["userAgent"])
                self.assertIn(f"Chrome/{fp['browser']['major']}.0.0.0", fp["userAgent"])
                self.assertEqual(fp["uaCH"]["platform"], exp["ua_platform"])
                self.assertIn(fp["uaCH"]["architecture"], exp["arch"])
                self.assertEqual(fp["uaCH"]["bitness"], "64")
                self.assertIs(fp["uaCH"]["mobile"], False)
                self.assertTrue(any(b["brand"] == "Google Chrome" and b["version"] == str(fp["browser"]["major"]) for b in fp["uaCH"]["brands"]))
                self.assertEqual(len(fp["uaCH"]["brands"]), 3)
                self.assertEqual([b["brand"] for b in fp["uaCH"]["brands"]], [b["brand"] for b in fp["uaCH"]["fullVersionList"]])
                self.assertEqual(fp["languages"][0], fp["locale"])
                self.assertLessEqual(fp["screen"]["availHeight"], fp["screen"]["height"])
                self.assertLess(fp["screen"]["innerHeight"], fp["screen"]["availHeight"])
                self.assertTrue(fp["webgl"]["renderer"].startswith("ANGLE ("))
                if os_name == "macos":
                    seen_mac_arch.add(fp["uaCH"]["architecture"])
                    if fp["uaCH"]["architecture"] == "arm":
                        self.assertIn("Apple", fp["webgl"]["renderer"])
                    else:
                        self.assertIn("Intel Inc.", fp["webgl"]["renderer"])
        self.assertEqual(seen_mac_arch, {"arm", "x86"})

    def test_locales(self):
        for locale, cfg in LOCALES.items():
            fp = generate_fingerprint(seed=f"loc-{locale}", os="windows", locale=locale, browser_version="159.0.0.0")
            self.assertEqual(fp["locale"], locale)
            self.assertEqual(fp["languages"], cfg["languages"])
            self.assertEqual(fp["timezone"], cfg["timezone"])

    def test_custom_locale_timezone_and_errors(self):
        fp = generate_fingerprint(seed="custom", os="linux", locale="ja-JP", timezone="Asia/Tokyo", browser_version="159.0.0.0")
        self.assertEqual(fp["locale"], "ja-JP")
        self.assertEqual(fp["languages"], ["ja-JP", "ja", "en"])
        self.assertEqual(fp["timezone"], "Asia/Tokyo")

        fp2 = generate_fingerprint(seed="custom2", locale="en-us", browser_version="159.0.0.0")
        self.assertEqual(fp2["locale"], "en-US")

        with self.assertRaises(FingerprintError):
            generate_fingerprint(seed="x", timezone="Marte/Olimpo")
        with self.assertRaises(FingerprintError):
            generate_fingerprint(seed="x", locale="no valido!!")
        with self.assertRaises(FingerprintError):
            generate_fingerprint(seed="x", os="amiga")

    def test_build_brands(self):
        for major in (120, 131, 140, 158, 159, 160):
            result = build_brands(major, f"{major}.0.100.1")
            brands, full = result["brands"], result["fullVersionList"]
            self.assertEqual(len(brands), 3)
            self.assertEqual(len(full), 3)
            self.assertTrue(any(b["brand"] == "Google Chrome" and b["version"] == str(major) for b in brands))
            self.assertTrue(any(b["brand"] == "Chromium" and b["version"] == str(major) for b in brands))
            self.assertTrue(any(b["brand"].startswith("Not") for b in brands))
            self.assertTrue(any(b["brand"] == "Google Chrome" and b["version"] == f"{major}.0.100.1" for b in full))
        brands = build_brands(159, "159.0.8154.108")["brands"]
        self.assertEqual([b["brand"] for b in brands], ["Google Chrome", "Not/A)Brand", "Chromium"])
        self.assertEqual(brands[1]["version"], "8")

    def test_generate_seed(self):
        seeds = {generate_seed() for _ in range(50)}
        self.assertEqual(len(seeds), 50)
        for seed in seeds:
            self.assertRegex(seed, r"^[0-9a-f]{32}$")

    def test_known_fingerprint_regression(self):
        # Valores de referencia compartidos con la implementación original: si cambian,
        # los perfiles existentes cambiarían de huella al actualizar Chrome.
        fp = generate_fingerprint(seed="semilla-fija-123", os="windows", locale="es-ES", browser_version="159.0.8154.108")
        self.assertEqual(fp["userAgent"], "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36")
        self.assertEqual(fp["platform"], "Win32")
        self.assertEqual(fp["uaCH"]["brands"], [
            {"brand": "Google Chrome", "version": "159"},
            {"brand": "Not/A)Brand", "version": "8"},
            {"brand": "Chromium", "version": "159"},
        ])
        self.assertEqual(fp["webgl"]["renderer"], "ANGLE (AMD, AMD Radeon RX 580 Direct3D11 vs_5_0 ps_5_0, D3D11)")
        self.assertEqual(fp["hardwareConcurrency"], 16)
        self.assertEqual(fp["deviceMemory"], 8)
        self.assertEqual(fp["screen"]["width"], 1600)
        self.assertEqual(fp["screen"]["height"], 900)
        self.assertEqual(fp["uaCH"]["platformVersion"], "15.0.0")
        self.assertEqual(fp["canvas"]["seed"], 3337991336)
        self.assertEqual(fp["audio"]["seed"], 888154757)


class ProxyAndApiCommonTests(unittest.TestCase):
    def test_parse_proxy(self):
        self.assertEqual(parse_proxy("http://user:pass@1.2.3.4:8080"), {"server": "http://1.2.3.4:8080", "username": "user", "password": "pass"})
        self.assertEqual(parse_proxy("1.2.3.4:8080"), {"server": "http://1.2.3.4:8080"})
        self.assertEqual(parse_proxy("socks5://host.example:1080"), {"server": "socks5://host.example:1080"})
        self.assertEqual(parse_proxy("http://us%40r:p%3Ass@host:3128"), {"server": "http://host:3128", "username": "us@r", "password": "p:ss"})
        self.assertIsNone(parse_proxy(""))
        self.assertIsNone(parse_proxy(None))
        with self.assertRaises(ProxyError):
            parse_proxy("http://host")
        with self.assertRaises(ProxyError):
            parse_proxy("ftp://host:21")

        proxy = parse_proxy("http://user:secret@host:8080")
        self.assertEqual(mask_proxy(proxy), "http://user:••••@host:8080")
        self.assertEqual(to_playwright_proxy(proxy), {"server": "http://host:8080", "username": "user", "password": "secret"})
        self.assertIsNone(to_playwright_proxy(None))

    def test_proxy_dict_input(self):
        self.assertEqual(
            proxy_to_url({"server": "http://host:8080", "username": "u@x", "password": "p:ss"}),
            "http://u%40x:p%3Ass@host:8080",
        )
        parsed = parse_proxy({"server": "host:8080", "username": "u", "password": "p"})
        self.assertEqual(parsed, {"server": "http://host:8080", "username": "u", "password": "p"})

    def test_cleanup_stale_ephemeral(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            old = root / "craxlynx-py-old"
            fresh = root / "craxlynx-py-new"
            other = root / "otra-cosa"
            for d in (old, fresh, other):
                d.mkdir()
                (d / "file.txt").write_text("x", encoding="utf-8")
            old_time = time.time() - 48 * 3600
            os.utime(old, (old_time, old_time))
            cleanup_stale_ephemeral(temp_root=str(root), max_age_hours=24)
            self.assertFalse(old.exists())
            self.assertTrue(fresh.exists())
            self.assertTrue(other.exists())

    def test_normalize_os(self):
        self.assertEqual(normalize_os("win"), "windows")
        self.assertEqual(normalize_os("Darwin"), "macos")
        self.assertEqual(normalize_os("LINUX"), "linux")
        self.assertIsNone(normalize_os(None))
        self.assertIsNone(normalize_os("random"))
        with self.assertRaises(ValueError):
            normalize_os("amiga")


class StoreTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_sync_fingerprint_version(self):
        fp = generate_fingerprint(seed="sync-test", os="windows", locale="es-ES", browser_version="158.0.100.1")
        profile = create_profile("sync", os="windows", locale="es-ES", seed="sync-test", browser_version="158.0.100.1", data_root=self.root)
        self.assertEqual(profile["fingerprint"], fp)

        # Misma versión: no cambia nada
        same = sync_fingerprint_version(profile, {"major": 158, "full": "158.0.100.1"}, data_root=self.root)
        self.assertIs(same, profile["fingerprint"])

        updated = sync_fingerprint_version(profile, {"major": 159, "full": "159.0.8154.108"}, data_root=self.root)
        self.assertEqual(updated["browser"]["major"], 159)
        self.assertEqual(updated["browser"]["fullVersion"], "159.0.8154.108")
        self.assertIn("Chrome/159.0.0.0", updated["userAgent"])
        self.assertEqual(updated["platform"], fp["platform"])
        self.assertEqual(updated["screen"], fp["screen"])
        self.assertEqual(updated["webgl"], fp["webgl"])
        self.assertEqual(updated["uaCH"]["brands"], build_brands(159, "159.0.8154.108")["brands"])
        self.assertEqual(profile["browser"]["major"], 159)

        reread = get_profile("sync", data_root=self.root)
        self.assertEqual(reread["fingerprint"]["browser"]["major"], 159)

    def test_store_crud(self):
        with self.assertRaises(ProfileError):
            create_profile("   ", browser_version="159.0.0.0", data_root=self.root)

        p1 = create_profile("Tienda ES", os="windows", locale="es-ES", seed="semilla-1", browser_version="159.0.0.0", notes="primera", data_root=self.root)
        self.assertRegex(p1["id"], r"^p_[0-9a-f]{8}$")
        self.assertEqual(p1["fingerprint"]["locale"], "es-ES")
        self.assertTrue(os.path.isdir(get_user_data_dir(p1, self.root)))

        with self.assertRaisesRegex(ProfileError, "Ya existe un perfil"):
            create_profile("tienda es", browser_version="159.0.0.0", data_root=self.root)
        with self.assertRaisesRegex(ProfileError, "falta el puerto"):
            create_profile("x", proxy="http://host", browser_version="159.0.0.0", data_root=self.root)

        p2 = create_profile("Shop US", os="macos", locale="en-US", seed="semilla-2", browser_version="159.0.0.0", proxy="http://u:p@1.2.3.4:8080", data_root=self.root)
        self.assertEqual(len(list_profiles(self.root)), 2)
        self.assertEqual(get_profile("Tienda ES", self.root)["id"], p1["id"])
        self.assertEqual(get_profile(p1["id"][:6], self.root)["id"], p1["id"])
        self.assertEqual(get_profile(p2["id"], self.root)["name"], "Shop US")
        with self.assertRaisesRegex(ProfileError, "No existe ningún perfil"):
            get_profile("no-existe", self.root)

        pub = public_profile(p2)
        self.assertEqual(pub["proxy"]["masked"], "http://u:••••@1.2.3.4:8080")
        self.assertNotIn('"password"', json.dumps(pub))
        self.assertNotIn('"p"', json.dumps(pub))

        upd = update_profile("Shop US", {"name": "Shop US 2", "notes": "editado", "proxy": None}, data_root=self.root)
        self.assertEqual(upd["name"], "Shop US 2")
        self.assertEqual(upd["notes"], "editado")
        self.assertIsNone(upd["proxy"])
        with self.assertRaisesRegex(ProfileError, "Ya existe un perfil"):
            update_profile(p1["id"], {"name": "shop us 2"}, data_root=self.root)

        upd2 = update_profile(p1["id"], {"proxy": "socks5://host:1080"}, self.root)
        self.assertEqual(upd2["proxy"]["server"], "socks5://host:1080")
        with self.assertRaises(ProfileError):
            update_profile(p1["id"], {"proxy": "http://nohost"}, data_root=self.root)

        reread = json.loads((self.root / "profiles" / p1["id"] / "profile.json").read_text(encoding="utf-8"))
        self.assertEqual(reread["name"], "Tienda ES")
        self.assertEqual(reread["proxy"]["server"], "socks5://host:1080")

        delete_profile(p1["id"], self.root)
        self.assertEqual(len(list_profiles(self.root)), 1)
        self.assertFalse((self.root / "profiles" / p1["id"]).exists())

    def test_data_dir_env_var_is_honored(self):
        with mock.patch.dict(os.environ, {"CRAXLYNX_DATA_DIR": str(self.root / "envdata")}):
            profile = create_profile("env-profile", os="linux", seed="env", browser_version="159.0.0.0")
            self.assertTrue((self.root / "envdata" / "profiles" / profile["id"] / "profile.json").is_file())
            self.assertEqual(len(list_profiles()), 1)

    def test_create_profile_errors(self):
        with self.assertRaises(ProfileError):
            create_profile("bad-os", os="amiga", browser_version="159.0.0.0", data_root=self.root)
        with self.assertRaises(ProfileError):
            create_profile("bad-locale", locale="no valido!!", browser_version="159.0.0.0", data_root=self.root)
        with self.assertRaises(ProfileError):
            create_profile("bad-tz", timezone="Marte/Olimpo", browser_version="159.0.0.0", data_root=self.root)
        with self.assertRaises(ProfileError):
            create_profile("bad-seed", seed="x" * 200, browser_version="159.0.0.0", data_root=self.root)


if __name__ == "__main__":
    unittest.main(verbosity=2)
