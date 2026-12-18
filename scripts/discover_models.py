#!/usr/bin/env python3
"""Fetch both EnMaaS inventories. Network access requires --live."""
import argparse
import datetime
import json
import os
import urllib.parse
import urllib.request
from pathlib import Path
from enmaas_keychain import read_key

BASE = "https://api.enmaas.devshift.net/v1"


def credential():
    return os.environ.get("ENMAAS_API_KEY") or read_key()


def discover(key):
    inventories = {}
    for protocol, headers in {
        "openai": {"Authorization": "Bearer " + key},
        "anthropic": {"x-api-key": key, "anthropic-version": "2023-06-01"},
    }.items():
        rows = []
        cursor = None
        for _ in range(20):
            query = "?" + urllib.parse.urlencode({"after_id": cursor}) if cursor else ""
            req = urllib.request.Request(BASE + "/models" + query, headers=headers)
            with urllib.request.urlopen(req, timeout=45) as response:
                body = json.load(response)
            rows.extend(body["data"])
            if not body.get("has_more"):
                break
            next_cursor = body.get("last_id")
            if not next_cursor or next_cursor == cursor:
                raise RuntimeError("Invalid model inventory pagination.")
            cursor = next_cursor
        else:
            raise RuntimeError("Model inventory pagination limit exceeded.")
        inventories[protocol] = rows
    return inventories


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--output", type=Path, default=Path(__file__).resolve().parents[1] / ".local/discovery.json")
    args = parser.parse_args()
    if not args.live:
        print("No network requests. Add --live to fetch the current model inventories.")
        return
    result = {"fetched_at": datetime.datetime.now(datetime.timezone.utc).isoformat(), "inventories": discover(credential())}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.chmod(args.output, 0o600)
    for protocol, rows in result["inventories"].items():
        print(protocol, len(rows))
        for row in rows:
            print(" ", row["id"])
    print("Output contains no key:", args.output)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError):
        # Do not expose request contents, response bodies, or the key in HTTP errors.
        raise SystemExit("Model discovery failed. Check the network, VPN, and key availability.")
