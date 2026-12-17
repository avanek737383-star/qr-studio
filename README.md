# QR Studio

Private QR code generator for Andrew's tailnet. Make QR codes for links/text,
Wi-Fi networks, contacts (vCard), email, SMS, and phone calls — with size and
error-correction options, PNG/SVG download, and copy-to-clipboard.

**Live:** https://nucwol3-ssd.taile72a68.ts.net:8481/ (tailnet only)
**Version:** 1.0.3 (see `VERSION`)

## Privacy model

Everything is generated **client-side, in the browser**, using a vendored
open-source QR library. The server only serves static files:

- Nothing typed into the page is ever sent to the server — there is no API
  that accepts input, and the server rejects non-GET requests (405).
- Wi-Fi passwords never leave the device; they exist only in the page's
  memory and inside the QR image you choose to save. The on-screen payload
  preview masks the password.
- No storage: inputs are not saved to localStorage, cookies, or disk.
- Request logging is disabled in `server.py`.
- Codes are plain static QR codes — no dynamic/redirect codes, no accounts,
  nothing that can expire or be tracked.

## Offline use

After the first load, a service worker caches the page and its library, so
QR Studio keeps working with no connection. Add it to the home screen
(Share → Add to Home Screen) for an app-like icon. Bump the cache name in
`public/sw.js` together with `VERSION` on each release so installed copies
refresh.

## How it runs (NUC)

- `server.py` — Python 3 stdlib static server on `127.0.0.1:8481`
  (`QR_STUDIO_PORT` overrides, used by tests). `GET /api/health` returns
  `{"ok": true, "name": "QR Studio", "version": "1.0.3"}`.
- Tailscale Serve proxies tailnet HTTPS `:8481` → `127.0.0.1:8481`:
  `tailscale serve --bg --https=8481 http://127.0.0.1:8481`
- OpenRC service `qr-studio` (source: `qr-studio.initd`), enabled in the
  default runlevel, supervise-daemon with respawn.
  Restart: `sudo rc-service qr-studio restart`
- Manual run: `cd ~/qr-studio && python3 server.py`

The page is mobile-friendly and, when embedded in the Service Launcher,
reserves the top strip so its header clears the launcher's Awake/✕ controls.
It intentionally has no fullscreen/open-full/wake controls of its own — the
launcher's master Awake toggle owns that.

## Layout

- `public/index.html` — UI + app logic
- `public/payloads.js` — pure payload builders (Wi-Fi/vCard/mailto/SMS/tel),
  shared with the Node-based tests
- `public/vendor/qrcode.js` — vendored QR library (see below)
- `public/icon.svg`, `public/manifest.webmanifest`, `public/sw.js` — PWA bits
- `server.py`, `qr-studio.initd`, `VERSION`, `tests/`

## Vendored library & license

QR generation uses **qrcode-generator** by Kazuhiko Arase, version 1.4.4,
bundled unmodified at `public/vendor/qrcode.js` (MIT license; the license
header is retained in the file). Source: https://github.com/kazuhikoarase/qrcode-generator
UTF-8 byte mode is enabled in the page so non-ASCII text encodes correctly.

## Tests

```sh
cd ~/qr-studio && python3 -m unittest discover tests -v
```

Covers payload building/escaping, the privacy guarantees (no network or
storage APIs in app code, no external resources, no wake/fullscreen
controls), a server smoke test, and a decode round-trip: codes generated
with the shipped library are rendered and decoded with OpenCV, and must
return the exact payload (URL, Wi-Fi, vCard, Unicode, SMS).

- v1.0.3 (Dec 17, 2026): "Paste from clipboard" button beside the Link/Text box reads the clipboard (trimmed) straight into the QR, with a visible status line; where iOS or the launcher frame blocks clipboard reads, it focuses/selects the box and tells Andrew to long-press → Paste instead of failing silently.
- v1.0.2 (Dec 17, 2026): pasted link/text is centered in its input box, and the payload caption under the QR code is centered too (Andrew's library test).
- v1.0.1 (Dec 15, 2026): page is its own momentum scroll container (`overflow-y:auto` + `-webkit-overflow-scrolling:touch` + `overscroll-behavior:contain`), so it scrolls inside the Service Launcher's fixed viewer frame on iOS (same fix as Subscription Tracker v1.0.1).
