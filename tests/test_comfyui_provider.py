"""Unit & loopback HTTP integration tests for ComfyUILocalProvider."""
from __future__ import annotations

import json
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools" / "asset-tools"))

from ngs_graphics import ImageGenerationRequest  # noqa: E402
from ngs_graphics.comfyui_provider import (  # noqa: E402
    ComfyUILocalProvider,
    STATE_AVAILABLE,
    STATE_NOT_CONFIGURED,
    STATE_UNAVAILABLE,
)

FAKE_PNG = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01"


class _FakeComfyHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args) -> None:  # noqa: A002
        return

    def do_GET(self) -> None:  # noqa: N802
        if self.path == "/system_stats":
            body = json.dumps({"system": {"os": "win32"}, "devices": [{"name": "Mock GTX 1650"}]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body)
        elif self.path.startswith("/history/p123"):
            body = json.dumps({"p123": {"outputs": {"9": {"images": [{"filename": "out.png", "subfolder": "", "type": "output"}]}}}}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body)
        elif self.path.startswith("/view?"):
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.end_headers()
            self.wfile.write(FAKE_PNG)
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self) -> None:  # noqa: N802
        if self.path == "/prompt":
            length = int(self.headers.get("Content-Length", "0"))
            _ = self.rfile.read(length)
            body = json.dumps({"prompt_id": "p123"}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_response(404)
            self.end_headers()


class TestComfyUILocalProvider(unittest.TestCase):
    def test_truthful_not_configured_and_unavailable_states(self) -> None:
        unconf = ComfyUILocalProvider(base_url="")
        self.assertEqual(unconf.probe_status()["state"], STATE_NOT_CONFIGURED)
        self.assertFalse(unconf.is_available())

        down = ComfyUILocalProvider(base_url="http://127.0.0.1:1", checkpoint_name="sd15.safetensors")
        st = down.probe_status(timeout_s=0.5)
        self.assertEqual(st["state"], STATE_UNAVAILABLE)
        res = down.generate(ImageGenerationRequest(asset_id="CRT-006", prompt="charizard"))
        self.assertFalse(res.available)
        self.assertFalse(res.succeeded)

    def test_generate_roundtrip_against_mock_comfyui(self) -> None:
        server = HTTPServer(("127.0.0.1", 0), _FakeComfyHandler)
        port = server.server_address[1]
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                prov = ComfyUILocalProvider(
                    base_url=f"http://127.0.0.1:{port}",
                    checkpoint_name="anime_sd15.safetensors",
                    poll_interval_s=0.05,
                    output_dir=tmp,
                )
                self.assertEqual(prov.probe_status()["state"], STATE_AVAILABLE)
                res = prov.generate(ImageGenerationRequest(asset_id="CREATURE-006_CHARIZARD", prompt="cel shaded dragon", width=512, height=768))
                self.assertTrue(res.available)
                self.assertTrue(res.succeeded)
                self.assertTrue(Path(res.output_path).is_file())
                self.assertEqual(Path(res.output_path).read_bytes(), FAKE_PNG)
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
