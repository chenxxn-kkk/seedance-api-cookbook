"""Offline contract tests: python -m unittest discover -s tests -v."""
import json
import tempfile
import unittest
from pathlib import Path

import cookbook as api


class Examples(unittest.TestCase):
    def setUp(self):
        self.template = lambda name: api.load_request(api.ROOT / "examples" / (name + ".json"))

    def test_estimates(self):
        self.assertEqual(api.estimate(self.template("text"))["estimated_credits"], 60)
        self.assertEqual(api.estimate(self.template("image"))["estimated_credits"], 60)
        self.assertEqual(api.estimate(self.template("reference-video"), 5)["estimated_credits"], 70)
        self.assertEqual(api.estimate(self.template("fast"))["estimated_credits"], 30)
        for model in api.RATES["models"]:
            request = {**self.template("text"), "model": model}
            self.assertGreater(api.estimate(request)["estimated_credits"], 0)
        with self.assertRaises(ValueError):
            api.estimate({**self.template("fast"), "duration_seconds": 30})
        with self.assertRaises(ValueError):
            api.estimate({**self.template("fast"), "resolution": "1080p"})
        with self.assertRaises(ValueError):
            api.estimate(self.template("reference-video"))
        with self.assertRaises(ValueError):
            api.estimate(self.template("text"), 5)

    def test_placeholder_refused_before_paid_call(self):
        for kind in ("image", "reference-video"):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "job.receipt"
                with self.assertRaisesRegex(ValueError, "placeholder"):
                    api.submit(self.template(kind), path, self.fail)
                self.assertFalse(path.exists())

    def test_submit_once_then_resume_get_only(self):
        calls = []
        statuses = iter(["running", "completed"])
        def request(method, path, body=None):
            calls.append((method, path))
            return {"job": {"id": "job-42", "status": "queued" if method == "POST" else next(statuses)}}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "job.receipt"
            api.submit(self.template("text"), path, request)
            self.assertEqual(path.read_text().splitlines()[-1], "job-42")
            with self.assertRaises(FileExistsError):
                api.submit(self.template("text"), path, request)
            self.assertEqual(api.poll("job-42", True, interval=0, request=request)["status"], "completed")
        self.assertEqual(calls, [("POST","/v1/videos"), ("GET","/v1/videos/job-42"), ("GET","/v1/videos/job-42")])

    def test_unknown_acceptance_blocks_second_submit(self):
        attempts = []
        def lose(*args):
            attempts.append(1)
            raise TimeoutError("connection lost")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "job.receipt"
            with self.assertRaisesRegex(ValueError, "Keep the receipt"):
                api.submit(self.template("text"), path, lose)
            with self.assertRaises(FileExistsError):
                api.submit(self.template("text"), path, lose)
            self.assertEqual(len(attempts), 1)

    def test_terminal_errors_and_timeout(self):
        def sample(status):
            return lambda *_: {"job": {"id": "a", "status": status}}
        for status in ("failed", "expired", "cancelled"):
            self.assertEqual(api.poll("a", True, request=sample(status))["status"], status)
        with self.assertRaises(TimeoutError):
            api.poll("a", True, timeout=0, request=sample("running"))
        with self.assertRaisesRegex(ValueError, "does not match"):
            api.poll("different", False, request=sample("completed"))


if __name__ == "__main__":
    unittest.main()
