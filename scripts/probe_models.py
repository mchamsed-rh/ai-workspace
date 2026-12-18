#!/usr/bin/env python3
"""Probe the correct API routes with short text requests. Network and paid inference require --live."""
import argparse
import concurrent.futures
import datetime
import json
import os
import urllib.error
import urllib.request
from pathlib import Path
from discover_models import BASE, credential

ROOT = Path(__file__).resolve().parents[1]
PROTOCOLS = {
    "@opencode/ai/providers/openai": "responses",
    "@opencode/ai/providers/openai-compatible": "chat",
    "@opencode/ai/providers/anthropic": "messages",
}


def payload(protocol, model):
    common = {"model": model, "stream": False}
    if protocol == "responses":
        return "/responses", {**common, "input": "Reply with exactly OK.", "max_output_tokens": 1024}
    content = [{"role": "user", "content": "Reply with exactly OK."}]
    route = "/messages" if protocol == "messages" else "/chat/completions"
    return route, {**common, "messages": content, "max_tokens": 1024}


def probe(protocol, model, key):
    route, body = payload(protocol, model)
    headers = {"Content-Type": "application/json"}
    if protocol == "messages":
        headers.update({"x-api-key": key, "anthropic-version": "2023-06-01"})
    else:
        headers["Authorization"] = "Bearer " + key
    request = urllib.request.Request(BASE + route, headers=headers, data=json.dumps(body).encode())
    result = {"model": model, "protocol": protocol, "ok": False}
    try:
        with urllib.request.urlopen(request, timeout=90) as response:
            data = json.load(response)
            result["http_status"] = response.status
        if protocol == "responses":
            text = "".join(c.get("text", "") for item in data.get("output", []) for c in item.get("content", []) if c.get("type") == "output_text")
        elif protocol == "messages":
            text = "".join(c.get("text", "") for c in data.get("content", []) if c.get("type") == "text")
        else:
            choices = data.get("choices", [])
            text = choices[0].get("message", {}).get("content", "") if choices else ""
        result["ok"] = bool(text and text.strip())
        if not result["ok"]:
            result["note"] = "HTTP response without visible text; the reasoning budget may have been exhausted."
    except urllib.error.HTTPError as error:
        result["http_status"] = error.code
        result["note"] = "HTTP error; this alone does not prove permanent incompatibility."
    except (OSError, ValueError):
        result["note"] = "Network error, timeout, or invalid response format."
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--protocol", choices=("all", "responses", "chat", "messages"), default="all")
    parser.add_argument("--output", type=Path, default=ROOT / ".local/probe-results.json")
    args = parser.parse_args()
    config = json.loads((ROOT / "configs/opencode/opencode.json").read_text(encoding="utf-8"))
    jobs = [(PROTOCOLS[p["package"]], model) for p in config["providers"].values() for model in p["models"]
            if args.protocol in ("all", PROTOCOLS[p["package"]])]
    print("Number of short requests:", len(jobs))
    if not args.live:
        print("Preview only. --live consumes API tokens. No configurations are hidden automatically.")
        return
    key = credential()
    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
        futures = [executor.submit(probe, protocol, model, key) for protocol, model in jobs]
        for future in concurrent.futures.as_completed(futures):
            result = future.result()
            results.append(result)
            print("OK" if result["ok"] else "UNVERIFIED", result["protocol"], result["model"], result.get("http_status"))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    report = {"verified_at": datetime.datetime.now(datetime.timezone.utc).isoformat(), "scope": "Short non-streaming text requests only; no tools, images or maximum-context test.", "models": results}
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.chmod(args.output, 0o600)
    if not all(r["ok"] for r in results):
        raise SystemExit(1)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError):
        raise SystemExit("The probe did not complete. Check key availability, VPN, and the network.")
