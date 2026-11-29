import io
import tempfile
import unittest
from pathlib import Path
from urllib.error import HTTPError
from download import download


class DownloadTests(unittest.TestCase):
    def test_signed_redirect_gets_no_key(self):
        calls = []
        class Client:
            def open(self, req, timeout):
                calls.append((req.full_url, req.get_header("Authorization")))
                if len(calls) == 1:
                    raise HTTPError(req.full_url, 302, "Found", {"Location": "https://cdn.example/asset?signature=mock"}, None)
                return io.BytesIO(b"mock-video")
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "clip.mp4"
            download("job-id", target, "test-only", Client())
            self.assertEqual(target.read_bytes(), b"mock-video")
        self.assertEqual(calls[0], ("https://api.callirra.com/v1/videos/job-id/content", "Bearer test-only"))
        self.assertIsNone(calls[1][1])

    def test_https_only(self):
        class Client:
            def open(self, req, timeout):
                raise HTTPError(req.full_url, 302, "Found", {"Location": "http://cdn.example/video"}, None)
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError, "HTTPS"):
                download("job-id", Path(tmp) / "clip.mp4", "test-only", Client())

    def test_incomplete_download_removes_only_its_partial_file(self):
        class Client:
            def open(self, req, timeout):
                response = io.BytesIO(b"short")
                response.headers = {"Content-Length": "100"}
                return response
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "clip.mp4"
            with self.assertRaisesRegex(OSError, "Incomplete"):
                download("job-id", target, "test-only", Client())
            self.assertFalse(target.exists())
            target.write_bytes(b"keep")
            with self.assertRaises(FileExistsError):
                download("job-id", target, "test-only", Client())
            self.assertEqual(target.read_bytes(), b"keep")
