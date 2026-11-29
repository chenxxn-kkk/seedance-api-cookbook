#!/usr/bin/env python3
"""Callirra video examples. See README.md for setup and the request format."""
import argparse
import json
import os
import sys
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

ROOT = Path(__file__).resolve().parent
RATES = json.loads((ROOT / "rates.json").read_text(encoding="utf-8"))
TERMINAL = {"completed", "failed", "cancelled", "expired"}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def api(method, path, body=None):
    key = os.environ.get("CALLIRRA_API_KEY")
    if not key:
        raise ValueError("Set CALLIRRA_API_KEY for network commands.")
    req = Request("https://api.callirra.com" + path,
                  data=json.dumps(body).encode() if body is not None else None,
                  headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"},
                  method=method)
    try:
        with build_opener(NoRedirect).open(req, timeout=30) as response:
            return json.load(response)
    except HTTPError as err:
        raise ValueError(f"Callirra returned HTTP {err.code}.") from err


def load_request(path):
    with open(path, encoding="utf-8") as stream:
        return json.load(stream)


def check_request(body, live=False):
    if not isinstance(body, dict) or body.get("model") not in RATES["models"]:
        raise ValueError("Use a documented Seedance 2.x model ID from rates.json.")
    spec = RATES["models"][body["model"]]
    if body.get("resolution") not in spec["output"]:
        raise ValueError("Output resolution is outside the published rate snapshot for this model.")
    seconds = body.get("duration_seconds")
    if type(seconds) is not int or not 4 <= seconds <= spec["max_seconds"]:
        raise ValueError(f"Use an integer output duration from 4 to {spec['max_seconds']}.")
    if not isinstance(body.get("prompt"), str) or not body["prompt"].strip():
        raise ValueError("Include a prompt.")
    if body.get("mode") not in ("text_to_video", "image_to_video", "video_to_video"):
        raise ValueError("Choose a documented video mode.")
    for field in ("input_images", "input_videos", "audio_input", "frame_images", "input_references"):
        urls = body.get(field, [])
        if not isinstance(urls, list):
            raise ValueError(f"{field} must be an array.")
        for url in urls:
            if not isinstance(url, str):
                raise ValueError(f"{field} requires HTTPS media URLs.")
            parsed = urlsplit(url)
            if parsed.scheme != "https" or not parsed.hostname:
                raise ValueError(f"{field} requires HTTPS media URLs.")
            if live and parsed.hostname.endswith(".invalid"):
                raise ValueError("Replace placeholder media URLs before submission.")


def estimate(body, ref_seconds=None):
    check_request(body)
    has_video = bool(body.get("input_videos"))
    maximum = RATES["models"][body["model"]]["max_seconds"]
    if has_video and (type(ref_seconds) is not int or not 2 <= ref_seconds <= maximum):
        raise ValueError(f"Pass the total whole seconds of reference video (2–{maximum}).")
    if not has_video and ref_seconds is not None:
        raise ValueError("Reference seconds require input_videos.")
    rates = RATES["models"][body["model"]]["video_input" if has_video else "output"]
    billed = body["duration_seconds"] + (ref_seconds or 0)
    credits = billed * rates[body["resolution"]]
    return {"estimated_credits": credits, "billed_seconds_estimate": billed,
            "settlement_reference_usd": round(credits * RATES["settlement_usd_per_credit"], 2),
            "rates_checked": RATES["checked"]}


def job_from(data):
    job = data.get("job") if isinstance(data, dict) else None
    if not isinstance(job, dict) or not all(isinstance(job.get(k), str) and job[k] for k in ("id", "status")):
        raise ValueError("Expected {job: {id, status}}.")
    return job


def summary(job):
    return {k: job[k] for k in ("id", "status", "credits_reserved", "error_message") if k in job}


def submit(body, receipt, request=api):
    check_request(body, live=True)
    if request is api and not os.environ.get("CALLIRRA_API_KEY"):
        raise ValueError("Set CALLIRRA_API_KEY first.")
    with open(receipt, "x", encoding="utf-8") as out:
        out.write("submission started\n")
        out.flush()
        os.fsync(out.fileno())
        try:
            job = job_from(request("POST", "/v1/videos", body))
            print("Accepted job ID:", job["id"], file=sys.stderr, flush=True)
            out.write(job["id"] + "\n")
            out.flush()
            os.fsync(out.fileno())
        except Exception as err:
            raise ValueError(f"Submission outcome needs review ({err}). Keep the receipt. "
                             "Check owned jobs with 'list' before any further submission.") from err
    return summary(job)


def poll(job_id, wait, timeout=900, interval=5, request=api):
    if not job_id or job_id in (".", ".."):
        raise ValueError("Use the accepted job ID.")
    path = "/v1/videos/" + quote(job_id, safe="")
    deadline = time.monotonic() + timeout
    while True:
        job = job_from(request("GET", path))
        if job["id"] != job_id:
            raise ValueError("Response job ID does not match.")
        if not wait or job["status"] in TERMINAL:
            return summary(job)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError(f"Polling timed out. Resume with the same ID: {job_id}")
        time.sleep(min(interval, remaining))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    est = sub.add_parser("estimate")
    est.add_argument("file")
    est.add_argument("reference_seconds", type=int, nargs="?")
    send = sub.add_parser("submit")
    send.add_argument("file")
    send.add_argument("receipt", help="a NEW local receipt path")
    for cmd in ("status", "resume"):
        sub.add_parser(cmd).add_argument("id")
    for cmd in ("models", "list", "usage"):
        sub.add_parser(cmd)
    args = parser.parse_args()
    if args.command == "estimate":
        result = estimate(load_request(args.file), args.reference_seconds)
    elif args.command == "submit":
        result = submit(load_request(args.file), args.receipt)
    elif args.command in ("status", "resume"):
        result = poll(args.id, args.command == "resume")
    else:
        result = api("GET", {"models": "/v1/models", "list": "/v1/videos?limit=20",
                             "usage": "/v1/usage?limit=20"}[args.command])
    print(json.dumps(result, indent=2))
    return 1 if isinstance(result, dict) and result.get("status") in TERMINAL - {"completed"} else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError) as exc:
        sys.exit(str(exc))
