"""Shared Tailscale, LiveKit server and route helpers for the V2 host."""

import asyncio
import ipaddress
import json
import re
import shutil
import subprocess
from contextlib import nullcontext
from pathlib import Path

import uvicorn

from scripts.check_mobile import probe, status


def tailnet():
    # Start the app executable directly so shutdown reaches Serve, not a shell wrapper.
    binary = "/Applications/Tailscale.app/Contents/MacOS/Tailscale"
    cli = binary if Path(binary).is_file() else shutil.which("tailscale") or binary
    if not Path(cli).is_file():
        raise SystemExit("Install Tailscale on both devices and sign in to the same tailnet.")
    data = json.loads(subprocess.check_output([cli, "status", "--json"], timeout=10))
    if data.get("BackendState") != "Running":
        raise SystemExit("Connect Tailscale before launching VoiceTwin.")
    host = data["Self"]["DNSName"].rstrip(".")
    addr = next(ipaddress.ip_address(ip) for ip in data["Self"]["TailscaleIPs"] if ":" not in ip)
    if not re.fullmatch(r"[a-zA-Z0-9.-]+\.ts\.net", host) or addr not in ipaddress.ip_network(
        "100.64.0.0/10"
    ):
        raise SystemExit("Expected a Tailscale IPv4 address and MagicDNS name.")
    return cli, host, addr


def server_config(addr, keys):
    return f"""port: 7880
bind_addresses: ["127.0.0.1"]
rtc:
  node_ip: "{addr}"
  use_external_ip: false
  udp_port: 7882
  tcp_port: 7881
keys:
  {keys.key}: {keys.secret}
logging:
  level: warn
"""


async def stop(proc):
    if proc.returncode is None:
        try:
            proc.terminate()
            await asyncio.wait_for(proc.wait(), 5)
        except TimeoutError:
            proc.kill()
            await proc.wait()
        except ProcessLookupError:
            pass


async def listening(port):
    try:
        _, writer = await asyncio.wait_for(asyncio.open_connection("127.0.0.1", port), 1)
    except (OSError, TimeoutError):
        return False
    writer.close()
    await writer.wait_closed()
    return True


async def wait_port(port, proc=None):
    for _ in range(100):
        if proc and proc.returncode is not None:
            raise RuntimeError(f"Service on port {port} exited during startup")
        if await listening(port):
            return
        await asyncio.sleep(0.15)
    raise RuntimeError(f"Service on port {port} did not start")


def matching_route(data, host, port, target):
    binding = f"{host}:{port}"
    configs = [data, *(data.get("Foreground") or {}).values()]
    match = False
    for conf in configs:
        if (conf.get("AllowFunnel") or {}).get(binding):
            raise RuntimeError(f"Port {port} is public. VoiceTwin requires private Serve.")
        web = (conf.get("Web") or {}).get(binding)
        if web is not None:
            handler = (web.get("Handlers") or {}).get("/", {})
            if handler.get("Proxy", "").rstrip("/") != target:
                raise RuntimeError(f"Port {port} belongs to another route. Left it unchanged.")
            match = True
        tcp = (conf.get("TCP") or {}).get(str(port))
        if tcp and not tcp.get("HTTPS"):
            raise RuntimeError(f"Port {port} already has a different listener.")
    return match


async def ensure_route(cli, host, public, private, launch):
    target = f"http://127.0.0.1:{private}"
    data = await asyncio.to_thread(status, "serve", "status")
    if matching_route(data, host, public, target):
        print(f"Reusing private Serve on {public}.", flush=True)
        return None
    print(f"Starting Tailscale Serve on {public}…", flush=True)
    return await launch(cli, "serve", f"--https={public}", target)


async def check_children(children, managed, host):
    for proc in list(children):
        if proc.returncode is None:
            continue
        if proc in managed:
            public, private = managed[proc]
            data = await asyncio.to_thread(status, "serve", "status")
            if matching_route(data, host, public, f"http://127.0.0.1:{private}"):
                print(f"Existing route on {public} is active. Reusing it.", flush=True)
                children.remove(proc)
                continue
            raise RuntimeError(f"Tailscale Serve stopped on {public} (exit {proc.returncode}).")
        raise RuntimeError(f"Local service stopped (exit {proc.returncode}).")


async def wait_serve(host, children, *, first_only=False, managed=None):
    expected = {("8443", "http://127.0.0.1:7861"), ("9443", "http://127.0.0.1:7880")}
    if first_only:
        expected = {("8443", "http://127.0.0.1:7861")}
    for attempt in range(90):
        await check_children(children, managed or {}, host)
        data = await asyncio.to_thread(status, "serve", "status")
        if all(matching_route(data, host, port, target) for port, target in expected):
            print(
                "Private Serve configured on", ", ".join(sorted(p for p, _ in expected)), flush=True
            )
            return
        if attempt % 5 == 0:
            results = await asyncio.gather(
                *(
                    asyncio.to_thread(probe, f"https://{host}:{port}/")
                    for port, _ in sorted(expected)
                )
            )
            if results == ["HTTP 200"] * len(expected):
                return
            print(
                "Waiting for private HTTPS. Check the Tailscale approval link above.",
                ", ".join(
                    f"{port} {result}"
                    for (port, _), result in zip(sorted(expected), results, strict=True)
                ),
                flush=True,
            )
        await asyncio.sleep(2)
    raise RuntimeError(
        "Private routes not confirmed. Enable Tailscale Serve, then restart your call launcher."
    )


class Server(uvicorn.Server):
    def capture_signals(self):
        return nullcontext()
