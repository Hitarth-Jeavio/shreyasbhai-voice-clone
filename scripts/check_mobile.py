"""Read-only mobile connectivity checks. No hostnames, invite URLs or keys in output."""

import json
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


def status(*args):
    cli = shutil.which("tailscale") or "/Applications/Tailscale.app/Contents/MacOS/Tailscale"
    if not Path(cli).is_file():
        return {}
    try:
        raw = subprocess.check_output([cli, *args, "--json"], timeout=8, stderr=subprocess.DEVNULL)
        return json.loads(raw) or {}
    except (subprocess.SubprocessError, OSError, ValueError):
        return {}


def routes(data):
    found = set()
    for binding, web in (data.get("Web") or {}).items():
        target = (web.get("Handlers") or {}).get("/", {}).get("Proxy")
        if target:
            found.add((binding.rsplit(":", 1)[-1], target.rstrip("/")))
    for child in (data.get("Foreground") or {}).values():
        found.update(routes(child))
    return found


def probe(url):
    result = subprocess.run(
        [
            "/usr/bin/curl",
            "-q",
            "-s",
            "--noproxy",
            "*",
            "--max-time",
            "7",
            "-o",
            "/dev/null",
            "-w",
            "%{http_code}",
            url,
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if not result.returncode:
        return "HTTP " + result.stdout
    return {
        6: "DNS failed",
        7: "connection failed",
        28: "timeout",
        35: "TLS handshake failed",
        60: "certificate invalid",
    }.get(result.returncode, f"curl error {result.returncode}")


def main():
    local = {
        "Phone page": "http://127.0.0.1:7861/",
        "Pairing page": "http://127.0.0.1:7862/",
        "LiveKit": "http://127.0.0.1:7880/",
    }
    with ThreadPoolExecutor(max_workers=5) as pool:
        results = {label: pool.submit(probe, url) for label, url in local.items()}
        data = status("status")
        state = data.get("BackendState", "unavailable")
        print("Tailscale:", state)
        if state == "Running":
            peers = [
                p
                for p in (data.get("Peer") or {}).values()
                if p.get("OS", "").lower() in ("ios", "android")
            ]
            print("Online phone peers:", sum(bool(p.get("Online")) for p in peers))
            rules = routes(status("serve", "status"))
            host = data["Self"]["DNSName"].rstrip(".")
            for port, target in [(8443, 7861), (9443, 7880)]:
                ok = (str(port), f"http://127.0.0.1:{target}") in rules
                print(f"Serve {port}:", "configured" if ok else "not confirmed")
                results[f"Mac HTTPS {port}"] = pool.submit(probe, f"https://{host}:{port}/")
        for label, job in results.items():
            print(label + ":", job.result())


if __name__ == "__main__":
    main()
