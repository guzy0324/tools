#!/usr/bin/python3
import json
import re
import sqlite3
import subprocess
import sys
import urllib.request
from contextlib import closing
from pathlib import Path

OFFICIAL_PROVIDER = "codex-official"
PROXY = None  # Use system settings, or set to "http://10.177.35.40:7890"

home = Path.home()
state = home / ".cc-switch"


def provider(*args):
    return subprocess.check_output(
        ["cc-switch", "--app", "codex", "provider", *args],
        text=True, encoding="utf-8", stderr=subprocess.PIPE, timeout=30,
    )


def current():
    return re.search(r"^\s*ID:\s*(\S+)\s*$", provider("current"), re.M).group(1)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def quota():
    with closing(sqlite3.connect(f"file:{state}/cc-switch.db?mode=ro", uri=True)) as db:
        row = db.execute(
            "SELECT settings_config FROM providers WHERE app_type='codex' AND id=?",
            (OFFICIAL_PROVIDER,),
        ).fetchone()
    auth = json.loads(row[0])["auth"]
    if auth["auth_mode"] != "chatgpt":
        raise ValueError("Expected ChatGPT login")
    tokens = auth["tokens"]
    request = urllib.request.Request("https://chatgpt.com/backend-api/wham/usage", headers={
        "Authorization": "Bearer " + tokens["access_token"],
        "ChatGPT-Account-Id": tokens["account_id"],
    })
    proxy = urllib.request.ProxyHandler({"https": PROXY} if PROXY else None)
    with urllib.request.build_opener(NoRedirect, proxy).open(request, timeout=20) as response:
        data = json.load(response)
    if data["account_id"] != tokens["account_id"]:
        raise ValueError("Account mismatch")
    return data["rate_limit"]


def main():
    before = current()
    if before == OFFICIAL_PROVIDER:
        return
    limits = quota()
    if limits["allowed"] is not True or limits["limit_reached"] is not False:
        return
    for key in ("primary_window", "secondary_window"):
        used = limits[key]["used_percent"]
        if type(used) not in (float, int) or not 0 <= used < 100:
            return
    if current() != before:
        return
    provider("switch", OFFICIAL_PROVIDER)
    if current() == OFFICIAL_PROVIDER:
        (state / "codex-switched").touch()


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        sys.exit(f"Codex provider check failed ({type(error).__name__})")
