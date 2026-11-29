#!/usr/bin/env python3
"""Download one completed job; authenticate only the first Callirra content request."""
import os
import shutil
import sys
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote, urljoin, urlsplit
from urllib.request import Request, build_opener

from cookbook import NoRedirect

REDIRECTS = {301, 302, 303, 307, 308}


def download(job_id, target, key, opener=None):
    if not key or not job_id or job_id in (".", ".."):
        raise ValueError("Provide CALLIRRA_API_KEY and an accepted job ID.")
    opener = opener or build_opener(NoRedirect)
    url = "https://api.callirra.com/v1/videos/" + quote(job_id, safe="") + "/content"
    target = Path(target)
    for hop in range(6):
        headers = {"Authorization": "Bearer " + key} if hop == 0 else {}
        try:
            response = opener.open(Request(url, headers=headers), timeout=60)
        except HTTPError as error:
            with error:
                location = error.headers.get("Location")
                if error.code not in REDIRECTS or not location:
                    raise ValueError(f"Download returned HTTP {error.code}.")
                url = urljoin(url, location)
                dest = urlsplit(url)
                if dest.scheme != "https" or not dest.hostname or dest.username or dest.password:
                    raise ValueError("Invalid HTTPS media redirect.")
            continue
        with response:
            with target.open("xb") as output:
                try:
                    shutil.copyfileobj(response, output)
                    output.flush()
                    headers = getattr(response, "headers", {})
                    declared_size = headers.get("Content-Length")
                    if declared_size and output.tell() != int(declared_size):
                        raise OSError("Incomplete media response.")
                except BaseException:
                    output.close()
                    target.unlink(missing_ok=True)
                    raise
        return
    raise ValueError("Too many media redirects.")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("Usage: python download.py JOB_ID NEW_FILE.mp4")
    try:
        download(sys.argv[1], sys.argv[2], os.environ.get("CALLIRRA_API_KEY"))
    except FileExistsError:
        sys.exit("Choose a new output path.")
    except ValueError as error:
        sys.exit(str(error))
    except OSError:
        sys.exit("Media transfer failed. Download the same job ID again.")
