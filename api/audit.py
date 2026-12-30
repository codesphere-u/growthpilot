"""Vercel Python Serverless Function for GrowthPilot Live URL Scanner & Streamable MCP.

Deploy the entire repository to Vercel (`vercel --prod`):
- `website/` is served globally on Vercel's Edge Network.
- `/api/audit`, `/api/analyze-copy`, `/api/health`, and `/mcp` execute GrowthPilot's
  full zero-dependency SSRF-protected engine natively with zero CORS restrictions.
"""

from __future__ import annotations

import json
import sys
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = REPO_ROOT / "skills" / "growthpilot" / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import growthpilot  # noqa: E402

_STARTED_AT = time.monotonic()


class handler(BaseHTTPRequestHandler):  # noqa: N801
    """Vercel-compatible BaseHTTPRequestHandler entrypoint."""

    def _cors_headers(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.send_header("X-Content-Type-Options", "nosniff")

    def _send_json(self, status: int, payload: dict[str, Any], *, cache_s: int = 0) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self._cors_headers()
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        if cache_s > 0:
            self.send_header("Cache-Control", f"public, s-maxage={cache_s}, stale-while-revalidate=600")
        else:
            self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length < 0 or length > 256_000:
            raise ValueError("Request payload exceeds 256 KB limit")
        raw = self.rfile.read(length) if length > 0 else b"{}"
        data = json.loads(raw.decode("utf-8", errors="ignore") or "{}")
        if not isinstance(data, dict):
            raise ValueError("Expected JSON object")
        return data

    def do_OPTIONS(self) -> None:  # noqa: N802
        self.send_response(204)
        self._cors_headers()
        self.end_headers()

    def do_GET(self) -> None:  # noqa: N802
        parsed = urllib.parse.urlparse(self.path)
        qs = urllib.parse.parse_qs(parsed.query)
        action = (qs.get("action") or [""])[0]

        if parsed.path.endswith("/health") or action == "health":
            self._send_json(
                200,
                {
                    "status": "ok",
                    "tool": "growthpilot",
                    "version": growthpilot.VERSION,
                    "runtime": "vercel-python",
                    "uptime_s": round(time.monotonic() - _STARTED_AT, 1),
                },
            )
            return

        target = (qs.get("url") or qs.get("target") or [""])[0].strip()
        if not target:
            self._send_json(
                200,
                {
                    "status": "ready",
                    "version": growthpilot.VERSION,
                    "usage": "POST /api/audit with {\"target\": \"https://yoursite.com\"} or GET /api/audit?url=https://yoursite.com",
                },
            )
            return

        self._handle_audit({"target": target, "max_pages": 8, "include_html": False}, cache_s=300)

    def do_POST(self) -> None:  # noqa: N802
        try:
            body = self._read_json()
        except (ValueError, json.JSONDecodeError) as exc:
            self._send_json(400, {"error": str(exc)})
            return

        parsed = urllib.parse.urlparse(self.path)
        if parsed.path.endswith("/analyze-copy") or body.get("mode") == "analyze_copy":
            res = growthpilot.analyze_copy_cro(
                str(body.get("text") or ""),
                str(body.get("product_name") or "Your Product"),
                archetype=str(body.get("archetype") or "devtools"),
            )
            self._send_json(200, res)
            return

        if parsed.path.endswith("/mcp") or body.get("jsonrpc") == "2.0":
            mcp_resp = growthpilot.handle_mcp_request(body)
            if mcp_resp is None:
                self.send_response(204)
                self._cors_headers()
                self.end_headers()
            else:
                self._send_json(200, mcp_resp)
            return

        self._handle_audit(body, cache_s=0)

    def _handle_audit(self, body: dict[str, Any], *, cache_s: int) -> None:
        target = str(body.get("target") or "").strip()
        site_url = str(body["site_url"]).strip() if isinstance(body.get("site_url"), str) and body["site_url"].strip() else None
        max_pages = max(1, min(15, int(body.get("max_pages") or 8)))
        include_html = bool(body.get("include_html", False))

        if not target:
            self._send_json(400, {"error": "Provide a public https:// URL in `target`."})
            return

        try:
            if target == "--demo":
                prof = growthpilot.build_demo_profile()
            else:
                if not target.startswith(("http://", "https://")):
                    target = f"https://{target}"
                prof = growthpilot.scan_live_url(
                    target,
                    site_url_override=site_url,
                    max_pages=max_pages,
                    concurrency=4,
                    allow_private_net=False,
                )
            audit = growthpilot.evaluate_profile(prof)
            geo_pack = growthpilot.generate_geo_seo_pack(prof)
            payload: dict[str, Any] = dict(audit)
            payload["geo_pack"] = geo_pack
            payload["source"] = "vercel-edge-api"
            if include_html:
                launch_md = growthpilot.generate_launch_kit(prof)
                pseo_md = growthpilot.generate_programmatic_seo(prof)
                payload["html_report"] = growthpilot.render_html_dashboard(audit, prof, geo_pack, launch_md, pseo_md)
            self._send_json(200, payload, cache_s=cache_s)
        except ValueError as val_err:
            self._send_json(400, {"error": str(val_err)})
        except Exception as exc:
            self._send_json(502, {"error": f"Live scan failed: {exc}"})
