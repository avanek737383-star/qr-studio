#!/usr/bin/env python3
"""QR Studio tests: payload builders, privacy/static guarantees, server
smoke test, and a decode round-trip (generate -> render -> OpenCV decode
must return the exact payload). Run: python3 -m unittest discover tests
"""
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PUBLIC = os.path.join(ROOT, "public")


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as fh:
        return fh.read()


def node_payloads(cases):
    """Run payloads.js under Node: cases = [(type, fields), ...]."""
    script = (
        "const P=require(%s);const cases=JSON.parse(process.argv[1]);"
        "console.log(JSON.stringify(cases.map(c=>P.buildPayload(c[0],c[1]))));"
        % json.dumps(os.path.join(PUBLIC, "payloads.js"))
    )
    out = subprocess.run(
        ["node", "-e", script, json.dumps(cases)],
        capture_output=True, text=True, timeout=30, check=True,
    )
    return json.loads(out.stdout)


class PayloadTests(unittest.TestCase):
    def test_link_normalization(self):
        got = node_payloads([
            ("link", {"text": "example.com/page"}),
            ("link", {"text": "https://example.com/a?b=1"}),
            ("link", {"text": "just some words here"}),
            ("link", {"text": "  "}),
        ])
        self.assertEqual(got, [
            "https://example.com/page",
            "https://example.com/a?b=1",
            "just some words here",
            "",
        ])

    def test_wifi_escaping_and_variants(self):
        got = node_payloads([
            ("wifi", {"ssid": "Home;Net", "password": 'p@ss:word,"x"\\', "security": "WPA", "hidden": False}),
            ("wifi", {"ssid": "Cafe", "password": "", "security": "nopass", "hidden": True}),
            ("wifi", {"ssid": "", "password": "x", "security": "WPA"}),
        ])
        self.assertEqual(got[0], 'WIFI:T:WPA;S:Home\\;Net;P:p@ss\\:word\\,\\"x\\"\\\\;;')
        self.assertEqual(got[1], "WIFI:T:nopass;S:Cafe;H:true;;")
        self.assertEqual(got[2], "")

    def test_vcard(self):
        (got,) = node_payloads([("contact", {
            "name": "Andrew Van Ek", "phone": "+1 616 555 0100",
            "email": "a@example.com", "org": "GVSU, IT", "url": "example.com",
        })])
        self.assertTrue(got.startswith("BEGIN:VCARD\nVERSION:3.0\nFN:Andrew Van Ek\n"))
        self.assertIn("N:Ek;Andrew Van;;;\n", got)
        self.assertIn("ORG:GVSU\\, IT\n", got)
        self.assertIn("URL:https://example.com\n", got)
        self.assertTrue(got.endswith("END:VCARD"))

    def test_email_sms_tel(self):
        got = node_payloads([
            ("email", {"to": "a@example.com", "subject": "Hi there", "body": "Line 1\nLine 2"}),
            ("sms", {"number": "+1 (616) 555-0100", "message": "On my way"}),
            ("call", {"number": "+1 (616) 555-0100"}),
        ])
        self.assertEqual(got[0], "mailto:a@example.com?subject=Hi%20there&body=Line%201%0ALine%202")
        self.assertEqual(got[1], "SMSTO:+16165550100:On my way")
        self.assertEqual(got[2], "tel:+16165550100")

    def test_display_masks_wifi_password(self):
        script = (
            "const P=require(%s);"
            "console.log(P.displayPayload('wifi','WIFI:T:WPA;S:Home;P:secret123;;'));"
            % json.dumps(os.path.join(PUBLIC, "payloads.js"))
        )
        out = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=30, check=True)
        self.assertNotIn("secret123", out.stdout)
        self.assertIn("S:Home", out.stdout)


class StaticGuaranteeTests(unittest.TestCase):
    def test_version_consistent(self):
        version = read("VERSION").strip()
        self.assertEqual(version, "1.0.3")
        self.assertIn("v" + version, read("public", "index.html"))
        self.assertIn("qr-studio-v" + version, read("public", "sw.js"))

    def test_no_network_or_storage_in_app_code(self):
        # The privacy promise: app code must not send or persist input.
        for name in ("index.html", "payloads.js"):
            src = read("public", name)
            for banned in ("fetch(", "XMLHttpRequest", "sendBeacon",
                           "localStorage", "sessionStorage", "WebSocket"):
                self.assertNotIn(banned, src, f"{banned} found in {name}")

    def test_no_external_resources(self):
        src = read("public", "index.html")
        # Only allowed absolute URLs: the prefilled example link and the
        # SVG XML namespace identifier (never fetched).
        for line in src.splitlines():
            if "http://" in line or "https://" in line:
                self.assertTrue(
                    "andrewtvanekportfolio.online" in line
                    or "www.w3.org/2000/svg" in line
                    or "gets https:// added" in line,
                    f"unexpected external URL: {line.strip()}",
                )

    def test_vendored_library_license(self):
        src = read("public", "vendor", "qrcode.js")
        self.assertIn("Kazuhiko Arase", src)
        self.assertIn("MIT license", src)

    def test_no_wake_or_fullscreen_controls(self):
        # The launcher owns the master Awake toggle; services must not
        # add their own wake lock / fullscreen / open-full buttons.
        src = read("public", "index.html")
        for banned in ("wakeLock", "requestFullscreen", "WakeLock"):
            self.assertNotIn(banned, src)


class ServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.port = 18481
        env = dict(os.environ, QR_STUDIO_PORT=str(cls.port))
        cls.proc = subprocess.Popen(
            [sys.executable, os.path.join(ROOT, "server.py")],
            env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        )
        deadline = time.time() + 10
        while time.time() < deadline:
            try:
                cls.get("/api/health")
                return
            except OSError:
                time.sleep(0.1)
        raise RuntimeError("server did not start")

    @classmethod
    def tearDownClass(cls):
        cls.proc.terminate()
        cls.proc.wait(timeout=5)

    @classmethod
    def get(cls, path):
        with urllib.request.urlopen(f"http://127.0.0.1:{cls.port}{path}", timeout=5) as resp:
            return resp.status, resp.headers, resp.read().decode("utf-8", "replace")

    def test_health(self):
        status, _, body = self.get("/api/health")
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertTrue(data["ok"])
        self.assertEqual(data["version"], read("VERSION").strip())

    def test_index_and_assets(self):
        status, headers, body = self.get("/")
        self.assertEqual(status, 200)
        self.assertIn("QR Studio", body)
        self.assertEqual(headers.get("X-Content-Type-Options"), "nosniff")
        for path in ("/payloads.js", "/vendor/qrcode.js", "/icon.svg",
                     "/manifest.webmanifest", "/sw.js"):
            self.assertEqual(self.get(path)[0], 200, path)

    def test_post_rejected(self):
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/", data=b"ssid=secret", method="POST")
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(req, timeout=5)
        self.assertEqual(ctx.exception.code, 405)


def render_ppm(rows, scale=10, quiet=4):
    """Binary P6 PPM bytes (some OpenCV builds cannot read ASCII P3)."""
    n = len(rows)
    total = (n + quiet * 2) * scale
    black, white = b"\x00\x00\x00", b"\xff\xff\xff"
    out = [f"P6\n{total} {total}\n255\n".encode()]
    blank_row = white * total
    for _ in range(quiet * scale):
        out.append(blank_row)
    for r in range(n):
        row = white * (quiet * scale)
        for c in range(n):
            row += (black if rows[r][c] == "1" else white) * scale
        row += white * (quiet * scale)
        out.extend([row] * scale)
    for _ in range(quiet * scale):
        out.append(blank_row)
    return b"".join(out)


class DecodeRoundTripTests(unittest.TestCase):
    """Generate with the shipped library, decode with OpenCV, compare."""

    def decode(self, payload, ecc="M"):
        import cv2  # local import so the rest of the suite runs without it
        out = subprocess.run(
            ["node", os.path.join(ROOT, "tests", "make_matrix.js"), payload, ecc],
            capture_output=True, text=True, timeout=30, check=True,
        )
        rows = json.loads(out.stdout)
        with tempfile.NamedTemporaryFile("wb", suffix=".ppm", delete=False) as fh:
            fh.write(render_ppm(rows))
            path = fh.name
        try:
            img = cv2.imread(path)
            text, _, _ = cv2.QRCodeDetector().detectAndDecode(img)
            return text
        finally:
            os.unlink(path)

    def test_round_trips(self):
        try:
            import cv2  # noqa: F401
        except ImportError:
            self.skipTest("OpenCV not installed")
        cases = [
            ("https://andrewtvanekportfolio.online", "M"),
            ("WIFI:T:WPA;S:TestNet;P:correct horse battery;;", "M"),
            ("BEGIN:VCARD\nVERSION:3.0\nFN:Andrew Van Ek\nTEL;TYPE=CELL:+16165550100\nEND:VCARD", "Q"),
            ("héllo ☃ unicode text", "H"),
            ("SMSTO:+16165550100:On my way", "L"),
        ]
        for payload, ecc in cases:
            with self.subTest(payload=payload[:30], ecc=ecc):
                self.assertEqual(self.decode(payload, ecc), payload)


class CenteredLinkText(unittest.TestCase):
    def test_paste_from_clipboard_button(self):
        # Dec 17, 2026: Andrew asked for a paste-from-clipboard option.
        html = read("public", "index.html")
        self.assertIn('id="pasteClip"', html)
        self.assertIn("Paste from clipboard", html)
        self.assertIn("navigator.clipboard.readText", html)
        self.assertIn('id="pasteStatus"', html)
        # Blocked reads must fall back visibly, never fail silently.
        self.assertIn("long-press the box and tap Paste", html)
        self.assertIn("box.focus(); box.select();", html)

    def test_link_input_and_payload_caption_centered(self):
        # Dec 17, 2026: Andrew asked for the pasted link centered in
        # its box and the caption under the QR code centered too.
        html = read("public", "index.html")
        self.assertIn("#linkText{text-align:center}", html)
        payload_rule = [l for l in html.splitlines() if l.startswith("#payloadOut{")]
        self.assertEqual(len(payload_rule), 1)
        self.assertIn("text-align:center", payload_rule[0])
        self.assertNotIn("text-align:left", payload_rule[0])


class ScrollContainer(unittest.TestCase):
    def test_page_is_its_own_scroll_container(self):
        # Regression sweep (Dec 15, 2026): same iOS launcher-iframe scroll
        # refusal fixed in Subscription Tracker v1.0.1.
        html = (Path(__file__).parent.parent / 'public' / 'index.html').read_text()
        self.assertIn("overflow-y:auto", html)
        self.assertIn("-webkit-overflow-scrolling:touch", html)
        self.assertIn("overscroll-behavior:contain", html)

if __name__ == "__main__":
    unittest.main()
