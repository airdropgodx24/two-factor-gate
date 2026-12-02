#!/usr/bin/env python3
"""Auto-refresh the Two-Factor Gate demo bench ledger table.

Regenerates ledger.json from the paper ledger, compares a hash of
ledger.json + template.html against the last deployed state, and only
rebuilds + redeploys when something changed.

Usage: refresh_bench.py [--force]
  --force  rebuild and deploy even if the hash is unchanged (pipeline test)

Logs every run to refresh-log.txt in this folder.
Exit codes: 0 = ok (deployed or no change), 1 = failure.
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import urllib.request
from datetime import datetime, timezone, timedelta

HERE = "/home/hatch/workspace/xlayer-tapeout/demo-bench"
SITE_ID = "9fdf6ac3-83ac-4a06-99bf-9aa3343f012e"
LIVE_URL = "https://two-factor-gate-bench.netlify.app/"
DEPLOY_HELPER = "/home/hatch/workspace/custom-connectors/custom.netlify-b/bin/netlify_b_deploy_folder.py"
STATE_FILE = os.path.join(HERE, "refresh-state.json")
LOG_FILE = os.path.join(HERE, "refresh-log.txt")
DIST_DIR = "/tmp/two-factor-gate-bench-dist"
WAT = timezone(timedelta(hours=1))


def log(msg):
    ts = datetime.now(WAT).strftime("%Y-%m-%d %H:%M:%S WAT")
    line = f"[{ts}] {msg}"
    print(line)
    with open(LOG_FILE, "a") as fh:
        fh.write(line + "\n")


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.stdout.strip():
        for ln in r.stdout.strip().splitlines():
            log(f"  {ln}")
    if r.returncode != 0:
        if r.stderr.strip():
            for ln in r.stderr.strip().splitlines()[-10:]:
                log(f"  stderr: {ln}")
        raise RuntimeError(f"command failed ({r.returncode}): {' '.join(cmd)}")
    return r.stdout


def content_hash():
    h = hashlib.sha256()
    for name in ("ledger.json", "template.html"):
        with open(os.path.join(HERE, name), "rb") as fh:
            h.update(fh.read())
    return h.hexdigest()


def load_state():
    try:
        with open(STATE_FILE) as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def save_state(state):
    with open(STATE_FILE, "w") as fh:
        json.dump(state, fh, indent=2)


def verify_live():
    """Fetch the live page and confirm it serves the current ledger."""
    with open(os.path.join(HERE, "ledger.json")) as fh:
        ledger = json.load(fh)
    entries = ledger.get("entries", [])
    marker = entries[0]["question"][:40] if entries else "Two-Factor Gate"
    req = urllib.request.Request(LIVE_URL, headers={"User-Agent": "two-factor-gate-refresh/1.0"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        html = resp.read().decode("utf-8", "replace")
    if marker not in html:
        raise RuntimeError(f"live page does not contain expected ledger marker: {marker!r}")
    log(f"live check ok: page contains ledger marker ({len(entries)} entries)")


def main():
    force = "--force" in sys.argv
    log("refresh run started" + (" (forced)" if force else ""))

    # 1. regenerate ledger.json from the paper ledger
    run([sys.executable, os.path.join(HERE, "gen_ledger_json.py")])

    # 2. compare hash with last deployed state
    new_hash = content_hash()
    state = load_state()
    if not force and state.get("hash") == new_hash:
        log(f"no change (hash {new_hash[:12]} matches deployed state); nothing to do")
        return 0

    if state.get("hash") == new_hash:
        log("hash unchanged but --force given; rebuilding and redeploying")
    else:
        log(f"change detected (hash {new_hash[:12]} vs deployed {str(state.get('hash'))[:12]}); rebuilding")

    # 3. rebuild (encoder checks vs cast run inside build_bench.py)
    run([sys.executable, os.path.join(HERE, "build_bench.py")])

    # 4. stage exactly index.html + logo.png and deploy
    if os.path.isdir(DIST_DIR):
        shutil.rmtree(DIST_DIR)
    os.makedirs(DIST_DIR)
    shutil.copy(os.path.join(HERE, "index.html"), DIST_DIR)
    shutil.copy(os.path.join(HERE, "logo.png"), DIST_DIR)
    out = run([sys.executable, DEPLOY_HELPER, SITE_ID, DIST_DIR])

    deploy_id = None
    for ln in out.splitlines():
        ln = ln.strip()
        if ln.startswith("{") and "deploy_id" in ln:
            try:
                deploy_id = json.loads(ln).get("deploy_id")
            except ValueError:
                pass
    if not deploy_id:
        raise RuntimeError("deploy helper did not report a deploy id")
    log(f"deployed: {deploy_id}")

    # 5. verify the live page serves the new build
    verify_live()

    save_state({
        "hash": new_hash,
        "deploy_id": deploy_id,
        "updated": datetime.now(WAT).isoformat(),
    })
    log("refresh complete: new build live")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        log(f"FAILED: {exc}")
        sys.exit(1)
