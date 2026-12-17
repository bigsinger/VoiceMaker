"""Offline regression tests for the first-run downloader."""
import hashlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import setup


class DownloadTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.target = Path(temp.name) / "test.gguf"
        self.part = self.target.with_suffix(".gguf.part")
        self.payload = b"verified"
        self.url = "https://example.invalid/test.gguf"

    def fetch(self, **kwargs):
        setup.fetch(self.target, self.url, len(self.payload),
                    hashlib.sha256(self.payload).hexdigest(), **kwargs)

    def response(self, data, status=200):
        response = io.BytesIO(data)
        response.status = status
        response.headers = {"Content-Length": str(len(data))}
        if status == 206:
            response.headers["Content-Range"] = "bytes 3-7/8"
        return response

    def test_manifest_and_shared_models(self):
        self.assertEqual(set(setup.MODELS), set(setup.model_hashes()))
        self.assertTrue(all(("B" in ids) == ("V" in ids) for ids, _, _ in setup.MODELS.values()))

    @patch.object(setup, "urlopen")
    def test_resume(self, request):
        self.part.write_bytes(self.payload[:3])
        request.return_value = self.response(self.payload[3:], 206)
        self.fetch()
        self.assertEqual(request.call_args.args[0].get_header("Range"), "bytes=3-")
        self.assertEqual(self.target.read_bytes(), self.payload)
        self.assertFalse(self.part.exists())

    @patch.object(setup, "urlopen")
    def test_mirror_returns_200_with_valid_range(self, request):
        self.part.write_bytes(self.payload[:3])
        response = self.response(self.payload[3:])
        response.headers["Content-Range"] = "bytes 3-7/8"
        request.return_value = response
        self.fetch()
        self.assertEqual(self.target.read_bytes(), self.payload)

    @patch.object(setup, "urlopen")
    def test_bad_range_or_length_preserves_partial(self, request):
        self.part.write_bytes(self.payload[:3])
        for status, headers in [
            (206, {"Content-Range": "bytes 2-7/8", "Content-Length": "6"}),
            (200, {"Content-Range": "bytes 3-7/8"}),
            (200, {"Content-Length": "5"}),
        ]:
            with self.subTest(status=status, headers=headers):
                response = self.response(self.payload[3:], status)
                response.headers = headers
                request.return_value = response
                with self.assertRaises(OSError):
                    setup.transfer(self.url, self.part, len(self.payload))
                self.assertEqual(self.part.read_bytes(), self.payload[:3])

    @patch.object(setup, "urlopen")
    def test_switch_source_after_interrupt_preserves_resume_point(self, request):
        self.url = setup.HF + "/org/model/resolve/revision/test.gguf"
        interrupted = self.response(self.payload[:3])
        interrupted.headers["Content-Length"] = str(len(self.payload))
        request.side_effect = [interrupted, self.response(self.payload[3:], 206)]
        self.fetch(mirrors={"huggingface": "https://mirror.invalid"})
        first, second = [call.args[0] for call in request.call_args_list]
        self.assertEqual(first.host, "mirror.invalid")
        self.assertEqual(second.full_url, self.url)
        self.assertEqual(second.get_header("Range"), "bytes=3-")
        self.assertEqual(self.target.read_bytes(), self.payload)

    @patch.object(setup, "urlopen")
    def test_mirror_html_does_not_truncate_partial(self, request):
        self.url = "https://github.com/owner/repo/releases/download/v1/sample.zip"
        self.part.write_bytes(self.payload[:3])
        html = self.response(b"<html>")
        html.headers["Content-Type"] = "text/html; charset=UTF-8"
        request.side_effect = [html, self.response(self.payload[3:], 206)]
        self.fetch(mirrors={"github": "https://proxy.invalid"})
        self.assertEqual(request.call_args.args[0].get_header("Range"), "bytes=3-")
        self.assertEqual(self.target.read_bytes(), self.payload)

    @patch.object(setup, "urlopen")
    def test_digest_failure_restarts_at_origin(self, request):
        self.url = "https://files.pythonhosted.org/packages/sub/file.whl"
        request.side_effect = [self.response(b"bad data"), self.response(self.payload)]
        self.fetch(mirrors={"pypi": "https://proxy.invalid/pypi"})
        first, second = [call.args[0] for call in request.call_args_list]
        self.assertEqual(first.full_url, "https://proxy.invalid/pypi/packages/sub/file.whl")
        self.assertEqual(second.full_url, self.url)
        self.assertIsNone(second.get_header("Range"))
        self.assertEqual(self.target.read_bytes(), self.payload)

    @patch.object(setup, "urlopen")
    def test_server_ignoring_range_restarts_file(self, request):
        self.part.write_bytes(b"old")
        request.return_value = self.response(self.payload)
        self.fetch()
        self.assertEqual(self.target.read_bytes(), self.payload)

    @patch.object(setup, "urlopen")
    def test_offline_check_and_repeat_run(self, request):
        with self.assertRaises(ValueError):
            self.fetch(check=True)
        self.target.write_bytes(self.payload)
        self.fetch(check=True)
        self.fetch()
        request.assert_not_called()

    @patch.object(setup.time, "sleep", return_value=None)
    @patch.object(setup, "urlopen")
    def test_invalid_download_preserves_original(self, request, _sleep):
        self.target.write_bytes(b"original")
        request.side_effect = lambda *a, **kw: self.response(b"bad data")
        with self.assertRaises(OSError):
            self.fetch()
        self.assertEqual(self.target.read_bytes(), b"original")
        self.assertFalse(self.part.exists())


class MirrorTests(unittest.TestCase):
    def test_pinned_model_routes_and_official_mode(self):
        mirrors = {"modelscope": "https://ms.invalid/models", "huggingface": "https://hf.invalid"}
        for name, (_, _, folder) in setup.MODELS.items():
            url = f"{setup.HF}/{folder}/{name}"
            self.assertEqual(setup.download_urls(url, {}), [url])
            urls = setup.download_urls(url, mirrors)
            self.assertEqual(urls[-1], url)
            self.assertEqual(urls[-2], f"https://hf.invalid/{folder}/{name}")
            if folder.startswith(setup.AUDIO) or folder == setup.ASR:
                self.assertTrue(urls[0].startswith("https://ms.invalid/models/"))
                self.assertRegex(urls[0], r"/resolve/[a-f0-9]{40}/")
                self.assertTrue(urls[0].endswith("/" + name))
            else:
                self.assertEqual(len(urls), 2)

    def test_github_prefix_preserves_encoded_filenames(self):
        url = "https://github.com/a/b/releases/download/v1/a%2Bb.tar.gz"
        self.assertEqual(setup.download_urls(url, {"github": "https://proxy.invalid"}),
                         ["https://proxy.invalid/" + url, url])

    @patch.dict(os.environ, {"HF_ENDPOINT": "https://custom.invalid/"})
    def test_custom_endpoint_and_disabled_config(self):
        with tempfile.TemporaryDirectory() as folder:
            cfg = Path(folder) / "mirrors.json"
            with patch.object(setup, "SOURCES", cfg):
                cfg.write_text(json.dumps({"enabled": True, "modelscope": "https://ms.invalid"}))
                self.assertEqual(setup.load_mirrors(), {"huggingface": "https://custom.invalid"})
                cfg.write_text(json.dumps({"enabled": False}))
                self.assertEqual(setup.load_mirrors(), {})
                cfg.write_text(json.dumps({"enabled": True, "github": "http://proxy.invalid"}))
                with self.assertRaises(ValueError):
                    setup.load_mirrors()

    @patch.object(setup, "load_mirrors", side_effect=AssertionError("should not read config"))
    @patch.object(setup, "fetch")
    def test_cli_bypass(self, fetch, _load):
        for mode in ("--official", "--check"):
            with patch.object(setup.sys, "argv", ["setup.py", "--models-only", "--engine", "B", mode]):
                setup.main()
            self.assertEqual(fetch.call_count, 5)
            for call in fetch.call_args_list:
                self.assertEqual(call.kwargs["mirrors"], {})
                self.assertEqual(call.args[4], mode == "--check")
            fetch.reset_mock()


if __name__ == "__main__":
    unittest.main()
