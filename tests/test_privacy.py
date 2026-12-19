"""Privacy and local API regressions. No external requests, accounts or models."""
import io
import json
import os
import secrets
import tempfile
import unittest
import wave
import zipfile
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

import api
from core import downloader, store
from rebuild import credential


class PrivacyTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, MINGLE_BIND_PORT="18231"))
        self.enterContext(patch.object(credential, "_key", None))
        self.token = secrets.token_urlsafe()
        self.enterContext(patch.object(api.app.state, "session_token", self.token, create=True))
        self.headers = {"X-Mingle-Token": self.token}
        self.client = TestClient(api.app, base_url="http://127.0.0.1:18231")
        self.addCleanup(self.client.close)

    def test_cloud_requires_explicit_opt_in(self):
        value = secrets.token_urlsafe()
        os.environ["DASHSCOPE_API_KEY"] = value
        credential.configure_cloud(False)
        self.assertIsNone(credential.studio_key())
        self.assertNotIn("DASHSCOPE_API_KEY", os.environ)
        os.environ["DASHSCOPE_API_KEY"] = value
        credential.configure_cloud(True)
        self.assertEqual(credential.studio_key(), value)
        self.assertNotIn("DASHSCOPE_API_KEY", os.environ)
        response = self.client.get("/api/meta")
        self.assertTrue(response.json()["cloud_enabled"])
        self.assertNotIn(value, response.text)
        self.assertNotIn(self.token, response.text)

    def test_cloud_settings_are_session_only(self):
        path = "/api/settings/cloud"
        value = secrets.token_urlsafe()
        headers = {**self.headers, "Content-Type": "text/plain"}
        self.assertEqual(self.client.put(path, content=value).status_code, 403)
        for bad in (value + " invalid", value * 22, "非英文", ""):
            response = self.client.put(path, headers=headers, content=bad)
            self.assertIn(response.status_code, (400, 413))
            self.assertNotIn(value, response.text)
        self.assertIsNone(credential.studio_key())
        response = self.client.put(path, content=value, headers=headers)
        self.assertEqual(response.json(), {"cloud_enabled": True})
        self.assertEqual(credential.studio_key(), value)
        self.assertNotIn(value, self.client.get("/api/meta").text)
        self.assertEqual(self.client.delete(path, headers=headers).status_code, 200)
        self.assertIsNone(credential.studio_key())

    def test_origin_and_session_guard(self):
        self.assertEqual(self.client.get("/api/health").status_code, 200)
        for header in [{"Origin": "http://localhost:3000"}, {"Host": "example.org"},
                       {"Sec-Fetch-Site": "cross-site"}]:
            self.assertEqual(self.client.get("/api/media", headers=header).status_code, 403)
        self.assertEqual(self.client.post("/api/upload", params={"token": self.token}).status_code, 403)
        self.assertEqual(self.client.post("/api/upload", headers=self.headers).status_code, 422)
        api.app.state.session_token = ""
        self.assertEqual(self.client.post("/api/upload", headers=self.headers).status_code, 403)

    def test_no_browser_cookie_retry(self):
        with patch.object(downloader, "_extract", side_effect=RuntimeError("login required")) as extract:
            with self.assertRaises(RuntimeError):
                downloader.download("https://example.org/video")
            extract.assert_called_once()
            self.assertFalse(any("cookie" in k for k in extract.call_args.args[1]))

    def test_local_upload_to_zip(self):
        # Real WAV, FFmpeg, SQLite and HTTP. Only the speech recognition is stubbed.
        from rebuild import r1_pipeline
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(api, "MEDIA_DIR", folder))
        self.enterContext(patch.object(store, "DATABASE", folder / "test.db"))
        self.enterContext(patch.object(store, "PIPELINE_LOCK", str(folder / "test.lock")))
        self.enterContext(patch.object(r1_pipeline, "BASE_DIR", folder))
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wav:
            wav.setparams((1, 2, 16000, 0, "NONE", ""))
            wav.writeframes(bytes(16000 * 2 * 10))
        upload = self.client.post("/api/upload", headers=self.headers,
                                  files={"file": ("demo.wav", buf.getvalue(), "audio/wav")})
        upload.raise_for_status()
        task = {"source": upload.json()["filename"], "instruction": "找1段关于云计算的原声"}
        segments = [{"start": 0, "end": 9, "text": "云计算推动教育。", "words": []}]
        with patch.object(r1_pipeline, "transcribe_audio", return_value=segments):
            res = self.client.post("/api/studio/brief", json=task, headers=self.headers)
        res.raise_for_status()
        data = res.json()
        self.assertEqual(data["mode"], "local")
        self.assertTrue(data["candidates"])
        url = f"/api/studio/{data['id']}/0/bundle?original=true"
        result = self.client.get(url)
        result.raise_for_status()
        with zipfile.ZipFile(io.BytesIO(result.content)) as archive:
            self.assertGreater(len(archive.read("clip.m4a")), 1024)
            self.assertIn("云计算", archive.read("clip.srt").decode())
            self.assertNotIn(self.token, json.dumps(json.loads(archive.read("selection.json"))))
