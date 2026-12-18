"""Call-only ASGI app. The desktop preview and voice files are never mounted here."""

import asyncio
import re
import secrets
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from time import monotonic

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, Response

from app.live_debug import Trace, enabled

HEADERS = {
    "Cross-Origin-Resource-Policy": "same-origin",
    "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": "default-src 'self'; connect-src 'self' wss:; "
    "media-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'",
    "Permissions-Policy": "camera=(), microphone=(self), screen-wake-lock=(self)",
}
# Answering on the host Mac itself: plain loopback HTTP is a secure context for the
# microphone, so it needs no certificate. LiveKit already listens on 127.0.0.1:7880.
DESKTOP = "http://127.0.0.1:7861"
DESKTOP_SIGNAL = "ws://127.0.0.1:7880"
DESKTOP_HEADERS = HEADERS | {
    "Content-Security-Policy": HEADERS["Content-Security-Policy"].replace(
        "connect-src 'self' wss:;",
        "connect-src 'self' wss: ws://127.0.0.1:7861 ws://127.0.0.1:7880 http://127.0.0.1:7880;",
    )
}


def page_headers(request):
    return DESKTOP_HEADERS if request.headers.get("host") == DESKTOP[7:] else HEADERS


class Invite:
    def __init__(self):
        self.busy = False
        self.rotate()

    def rotate(self):
        self.code = secrets.token_urlsafe(24)
        self.expires = monotonic() + 180

    def claim(self, code):
        if (
            self.busy
            or monotonic() >= self.expires
            or not code.isascii()
            or not secrets.compare_digest(code, self.code)
        ):
            return False
        self.busy = True
        self.rotate()
        return True

    def release(self):
        self.rotate()
        self.busy = False


@dataclass(frozen=True)
class RoomKeys:
    key: str
    secret: str

    def token(self, name, identity):
        from livekit import api

        grants = api.VideoGrants(
            room_join=True,
            room=name,
            can_subscribe=True,
            can_publish=True,
            can_publish_data=False,
            can_publish_sources=["microphone"],
        )
        return (
            api.AccessToken(self.key, self.secret)
            .with_identity(identity)
            .with_ttl(timedelta(minutes=2))
            .with_grants(grants)
            .to_jwt()
        )


def operator(origin, invite, ca_url=None):
    from starlette.middleware.trustedhost import TrustedHostMiddleware

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1"])

    @app.get("/")
    async def home(setup: str = ""):
        if invite.busy:
            return FileResponse("app/web/active.html", headers=HEADERS)
        if monotonic() >= invite.expires:
            invite.rotate()
        page = Path("app/web/operator.html").read_text()
        page = page.replace(
            "<!--desktop-->",
            f'<a class="answer-here" href="{DESKTOP}/#{invite.code}" target="_blank" '
            'rel="noreferrer">Or answer on this Mac</a>',
        )
        if ca_url:
            page = page.replace(
                "Connect your phone to the same Tailscale network.",
                "Put your phone on the same Wi-Fi or hotspot as this Mac.",
            )
            # One code by default. The certificate code opens behind a link, and the link
            # keeps it open across the page's 12 s reload.
            if setup == "1":
                page = page.replace(
                    "<section><h1>Scan to call</h1>", LOCAL_SETUP + "<section><h1>Scan to call</h1>"
                ).replace("<!--setup-link-->", '<a class="setup-link" href="/">Hide setup code</a>')
            else:
                page = page.replace(
                    "<!--setup-link-->",
                    '<a class="setup-link" href="/?setup=1">First time on this phone? Show setup code</a>',
                )
        page = page.replace("<!--setup-link-->", "")
        return Response(page, media_type="text/html", headers=HEADERS)

    @app.get("/operator.css")
    async def style():
        return FileResponse("app/web/call.css", headers=HEADERS)

    @app.get("/certificate")
    async def certificate_qr():
        if not ca_url:
            return Response(status_code=404)
        return Response(qr_png(ca_url), media_type="image/png", headers=HEADERS)

    @app.get("/invite")
    async def qr():
        if invite.busy:
            return Response(status_code=409)
        if monotonic() >= invite.expires:
            invite.rotate()
        return Response(qr_png(f"{origin}/#{invite.code}"), media_type="image/png", headers=HEADERS)

    return app


LOCAL_SETUP = """<section><h1>First time on this phone</h1>
<p>Scan, download the VoiceTwin certificate and trust it. iPhone: Settings, Profile Downloaded,
Install, then General, About, Certificate Trust Settings, turn it on. Android: Settings, Security,
Install a certificate, CA certificate. Remove it after the event.</p>
<img src="/certificate" width="200" height="200" alt="Certificate download code">
</section>
"""


def qr_png(text):
    import io

    import qrcode

    out = io.BytesIO()
    qrcode.make(text).save(out, format="PNG")
    return out.getvalue()


class PhonePlayback(asyncio.Event):
    """Audio readiness and optional anonymous counters for this call only."""

    note = None
    last_stats = None

    def report(self, data):
        if not self.note:
            return
        now = monotonic()
        if self.last_stats is not None and now - self.last_stats < 1:
            return
        match = re.fullmatch(
            r"stats:([0-9]{1,9}):(-?[0-9]{1,8}|na):([0-9]{1,9}|na):([0-9]{1,6}|na):(on|off|hidden)",
            data,
        )
        if match:
            self.last_stats = now
            received, lost, concealed, jitter, screen = match.groups()
            self.note(
                "Phone playback",
                f"received={received} lost={lost} concealed_samples={concealed} jitter_ms={jitter} screen={screen}",
            )


def phone(
    origin,
    signal,
    keys,
    invite,
    run_call,
    limit=300,
    *,
    transcript=False,
    record_audio=False,
    use_cloud=False,
):
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    @app.get("/")
    async def home(request: Request):
        headers = page_headers(request)
        page = Path("app/web/index.html").read_text()
        if headers is DESKTOP_HEADERS:
            page = page.replace('<body class="phone">', '<body class="phone desktop">')
        if transcript:
            # Diagnostics only switch on playback stats. Nothing extra is shown on screen.
            page = page.replace('<html lang="en">', '<html lang="en" data-diagnostics="on">')
        return Response(page, media_type="text/html", headers=headers)

    @app.get("/call.js")
    async def script(request: Request):
        headers = page_headers(request)
        if use_cloud:
            js = (
                Path("app/web/call.js").read_text()
                + "\n"
                + Path("app/realtime/probe.js").read_text()
            )
            return Response(js, media_type="text/javascript", headers=headers)
        return FileResponse("app/web/call.js", media_type="text/javascript", headers=headers)

    @app.get("/ring.mp3")
    async def ring(request: Request):
        # Optional recorded ring. Without the file the page falls back to a synthesized bell.
        path = Path("app/web/ring.mp3")
        if not path.is_file():
            return Response(status_code=404)
        return FileResponse(path, media_type="audio/mpeg", headers=page_headers(request))

    @app.get("/call.css")
    async def style(request: Request):
        return FileResponse("app/web/call.css", headers=page_headers(request))

    @app.get("/sdk.js")
    async def sdk(request: Request):
        return FileResponse(
            ".mobile/livekit.js", media_type="text/javascript", headers=page_headers(request)
        )

    @app.websocket("/call")
    async def call(ws: WebSocket):
        desktop = ws.headers.get("origin") == DESKTOP
        if not desktop and ws.headers.get("origin") != origin:
            await ws.close(code=1008)
            return
        await ws.accept()
        trace = None
        claimed = False
        jobs = []
        result = 1000
        try:
            code = await asyncio.wait_for(ws.receive_text(), 8)
            claimed = invite.claim(code)
            if not claimed:
                result = 1008
                return
            if enabled():
                trace = Trace()
                trace.mini = use_cloud
                trace.log(
                    "TRANSPORT",
                    "Control socket accepted · invite redeemed · creating room and issuing scoped token"
                    + (" · answered on this Mac" if desktop else ""),
                )
            name = secrets.token_hex(16)
            url = DESKTOP_SIGNAL if desktop else signal
            await ws.send_json({"url": url, "token": keys.token(name, "presenter")})
            if await asyncio.wait_for(ws.receive_text(), 35) != "joined":
                result = 1008
                return
            audible = PhonePlayback()
            if trace:
                audible.trace = trace
                trace.log(
                    "TRANSPORT",
                    "Phone reported room joined and microphone published · starting agent",
                )

            async def monitor():
                while True:
                    msg = await ws.receive_text()
                    if msg == "audio":
                        if trace:
                            trace.log(
                                "TRANSPORT",
                                "Phone sent audio-ready after browser playback permission",
                            )
                        audible.set()
                    elif use_cloud and re.fullmatch(r"probe:(?:unavailable|ready|[0-9]{1,4})", msg):
                        value = msg.split(":")[1]
                        label = (
                            f"Browser overlap → remote quiet {value}ms (track estimate, not acoustic)"
                            if value.isdigit()
                            else "Browser track probe " + value
                        )
                        if trace:
                            if value.isdigit() and len(trace.probe_samples) < 300:
                                trace.probe_samples.append(int(value))
                            trace.log("BARGE-IN", label)
                        if audible.note:
                            audible.note("Barge-in probe", label)
                    elif transcript and msg.startswith("stats:"):
                        audible.report(msg)
                    else:
                        if trace:
                            trace.log("TRANSPORT", "Phone ended control session")
                        return

            jobs = [
                asyncio.create_task(monitor()),
                asyncio.create_task(run_call(name, keys.token(name, "twin"), audible)),
            ]
            done, _ = await asyncio.wait(jobs, timeout=limit, return_when=asyncio.FIRST_COMPLETED)
            if trace:
                trace.log(
                    "SESSION",
                    "Call deadline reached"
                    if not done
                    else "Control or pipeline task ended · stopping peers",
                )
            for job in done:
                job.result()
        except WebSocketDisconnect:
            if trace:
                trace.log("TRANSPORT", "Call control socket disconnected")
        except TimeoutError:
            if trace:
                trace.log("WARN", "Join or control handshake timed out")
            result = 1013
        except Exception as exc:  # noqa: BLE001 - redact SDK exceptions before closing
            if trace:
                trace.log("ERROR", "Call failed · " + type(exc).__name__)
            else:
                print("Call failed:", type(exc).__name__, flush=True)
            result = 1011
        finally:
            for job in jobs:
                job.cancel()
            await asyncio.gather(*jobs, return_exceptions=True)
            if claimed:
                invite.release()
            if trace:
                trace.log(
                    "TRANSPORT",
                    f"Session tasks released · invite rotated · closing control socket ({result})",
                )
                trace.close()
                if use_cloud:
                    from app.realtime.context import save_report

                    await asyncio.to_thread(save_report, trace)
            try:
                await ws.close(code=result)
            except (RuntimeError, OSError):
                pass

    return app
