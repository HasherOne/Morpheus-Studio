"""RunPod worker entrypoint.

Fetches the latest handler.py from the repo at every cold start, so handler
fixes ship with a plain `git push` — no image rebuild needed. Falls back to
the baked copy when the fetch fails (offline, rate limits, private fork).
"""
import os
import runpy
import sys
import urllib.request

URL = os.environ.get(
    "HANDLER_URL",
    "https://raw.githubusercontent.com/HasherOne/Morpheus-Studio/main/handler.py")
LATEST, BAKED = "/tmp/handler_latest.py", "/app/handler.py"

src = BAKED
try:
    urllib.request.urlretrieve(URL, LATEST)
    src = LATEST
    print(f"[bootstrap] handler aggiornato da git ({os.path.getsize(LATEST)} B)", flush=True)
except Exception as exc:
    print(f"[bootstrap] fetch fallito ({exc}); uso handler baked", flush=True)

sys.argv[0] = src
runpy.run_path(src, run_name="__main__")
