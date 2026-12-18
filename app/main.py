"""Private call host. No dispatch service, Pipecat, Ollama or LiveKit Cloud."""

import asyncio
import os
import secrets
import shutil
import ssl
import sys
from contextlib import AsyncExitStack
from dataclasses import replace
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic

import httpx
import uvicorn
from dotenv import load_dotenv

from app.agent import load_vad, mobile_call
from app.config import config
from app.host import (
    Server,
    check_children,
    ensure_route,
    listening,
    server_config,
    stop,
    tailnet,
    wait_port,
    wait_serve,
)
from app.lan import CA_NAME, CA_PORT, ca_download, ensure_certs, lan_address, tls_proxy
from app.live_debug import configure, duration, startup
from app.mini import MODEL, Mini, check_env_file, load_key
from app.mobile import Invite, RoomKeys, operator, phone
from app.speech import warm
from app.voice import load_voice


def network():
    """Tailscale when it is connected, otherwise the Mac's private Wi-Fi address."""
    mode = os.getenv("VT_NETWORK", "auto").lower()
    if mode not in ("auto", "tailscale", "local"):
        raise SystemExit("VT_NETWORK must be auto, tailscale or local.")
    if mode != "local":
        try:
            return tailnet()
        except SystemExit as exc:
            if mode == "tailscale":
                raise
            print(f"Tailscale not available ({exc}) Using local Wi-Fi mode.", flush=True)
    addr = lan_address()
    return None, str(addr), addr


async def verify_local(host, ca):
    context = ssl.create_default_context(cafile=str(ca))
    async with httpx.AsyncClient(verify=context, timeout=5) as client:
        for port in (8443, 9443):
            response = await client.get(f"https://{host}:{port}/")
            if response.status_code != 200:
                raise RuntimeError(f"Local HTTPS on {port} returned {response.status_code}.")


async def main(check=False):
    check_env_file(".env")
    load_dotenv(".env")
    configure()
    cfg = replace(
        config(),
        model=MODEL,
        mini=True,
        record_audio=not check and os.getenv("VT_RECORD_AUDIO") == "1",
    )
    missing = [
        p
        for p in (".venv-qwen/bin/python", "voices/reference.wav", ".mobile/livekit.js")
        if not Path(p).is_file()
    ]
    if missing or not shutil.which("livekit-server"):
        raise SystemExit("Requires the prepared Mac and local LiveKit server. Run Setup.command.")
    if "pipecat" in sys.modules:
        raise RuntimeError("Unexpected Pipecat import")
    vad = load_vad()
    from app.smoke import verify

    await verify(cfg, vad)
    if check:
        return
    started = monotonic()
    cli, host, addr = network()
    local = cli is None
    for port in (7861, 7862, 7880, 7881):
        if await listening(port):
            raise SystemExit(f"Port {port} is in use. Stop the other host first.")
    keys = RoomKeys("VT" + secrets.token_hex(8), secrets.token_hex(32))
    origin = f"https://{host}:8443"
    invite = Invite()
    children = []
    servers = []
    print(
        "LiveKit Agents V2 • paid OpenAI text • tell speakers about local transcripts before answering."
    )
    async with AsyncExitStack() as stack:

        async def launch(*args, quiet=False):
            out = asyncio.subprocess.DEVNULL if quiet else None
            proc = await asyncio.create_subprocess_exec(*args, stdout=out, stderr=out)
            stack.push_async_callback(stop, proc)
            children.append(proc)
            return proc

        cloud = Mini(load_key())
        stack.push_async_callback(cloud.client.aclose)
        startup("SESSION", "Warming local Whisper, Qwen and Mini opening")
        voice = await asyncio.to_thread(load_voice)
        stack.push_async_callback(asyncio.to_thread, voice.close)
        prepared = await warm(cfg, voice, cloud)
        run = partial(mobile_call, cfg, voice, prepared, cloud=cloud, vad=vad)
        folder = stack.enter_context(TemporaryDirectory())
        path = Path(folder) / "livekit.yaml"
        path.write_text(server_config(addr, keys))
        lk = await launch("livekit-server", "--config", str(path))
        await wait_port(7880, lk)
        startup("TRANSPORT", "Local LiveKit signaling socket is listening")
        ui = phone(
            origin,
            f"wss://{host}:9443",
            keys,
            invite,
            run,
            cfg.seconds,
            transcript=cfg.transcript,
            record_audio=cfg.record_audio,
            use_cloud=True,
        )
        ca_url = f"http://{host}:{CA_PORT}/{CA_NAME}" if local else None
        for app, port in ((ui, 7861), (operator(origin, invite, ca_url), 7862)):
            server = Server(
                uvicorn.Config(
                    app,
                    host="127.0.0.1",
                    port=port,
                    access_log=False,
                    log_level="warning",
                    proxy_headers=False,
                    ws_max_size=4096,
                    ws_max_queue=4,
                    timeout_graceful_shutdown=3,
                )
            )
            servers.append(server)
        tasks = [asyncio.create_task(s.serve()) for s in servers]
        try:
            await wait_port(7861)
            await wait_port(7862)
            managed = {}
            if local:
                ca, cert, key = await asyncio.to_thread(ensure_certs, addr)
                listeners = [
                    await tls_proxy(addr, public, private, cert, key)
                    for public, private in ((8443, 7861), (9443, 7880))
                ]
                listeners.append(await ca_download(addr, ca.parent / CA_NAME))
                for listener in listeners:
                    stack.callback(listener.close)
                await verify_local(host, ca)
                print(
                    f"Local Wi-Fi mode on {host}. The phone must be on the same Wi-Fi or hotspot "
                    "and trust the VoiceTwin certificate once (shown on the pairing page).",
                    flush=True,
                )
            else:
                print(
                    "Starting private HTTPS. If Tailscale prints a link below, open it on this Mac "
                    "and enable Serve. Keep Funnel off.",
                    flush=True,
                )
                for public, private in ((8443, 7861), (9443, 7880)):
                    proc = await ensure_route(cli, host, public, private, launch)
                    if proc is not None:
                        managed[proc] = (public, private)
                    await wait_serve(host, children, first_only=public == 8443, managed=managed)
            await check_children(children, managed, host)
            startup(
                "TRANSPORT",
                f"Private phone and signaling routes verified · startup {duration(started)} · waiting for pairing",
            )
            invite.rotate()
            print("Pair at http://127.0.0.1:7862 • Control-C to stop", flush=True)
            await asyncio.create_subprocess_exec("open", "http://127.0.0.1:7862")
            while True:
                done, _ = await asyncio.wait(tasks, timeout=1, return_when=asyncio.FIRST_COMPLETED)
                if done:
                    raise RuntimeError("A VoiceTwin web server stopped.")
                await check_children(children, managed, host)
        finally:
            startup(
                "SESSION", "Host shutdown · stopping servers and releasing managed child processes"
            )
            for server in servers:
                server.should_exit = True
            await asyncio.gather(*tasks, return_exceptions=True)


if __name__ == "__main__":
    try:
        asyncio.run(main("--check" in sys.argv))
    except KeyboardInterrupt:
        pass
    except httpx.HTTPStatusError as exc:
        raise SystemExit(f"Mini rejected startup (HTTP {exc.response.status_code}).") from None
    except httpx.HTTPError:
        raise SystemExit("Cannot reach Mini. Check connectivity.") from None
