"""Offline regression tests for the first-run downloader."""
import hashlib
import io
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
        response.headers = {"Content-Range": "bytes 3-7/8"}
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


if __name__ == "__main__":
    unittest.main()
