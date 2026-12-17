"""Local network mode: HTTPS on the Mac's private Wi-Fi address without Tailscale.

The phone trusts a small local certificate authority once. It is limited by name
constraints to private IPv4 addresses, so it cannot vouch for any public website.
Its key stays in .mobile/tls (owner-only) and the server certificate is renewed
whenever the Wi-Fi address changes.
"""

import asyncio
import ipaddress
import os
import ssl
import subprocess
from pathlib import Path

TLS = Path(".mobile/tls")
CA_NAME = "voicetwin-ca.crt"
CA_PORT = 8080
PRIVATE = [ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")]
CA_CONFIG = """[req]
distinguished_name = dn
prompt = no
x509_extensions = v3
[dn]
CN = VoiceTwin local CA
[v3]
basicConstraints = critical, CA:TRUE, pathlen:0
keyUsage = critical, keyCertSign, cRLSign
subjectKeyIdentifier = hash
nameConstraints = critical, permitted;IP:10.0.0.0/255.0.0.0, \
permitted;IP:172.16.0.0/255.240.0.0, permitted;IP:192.168.0.0/255.255.0.0
"""


def private_ipv4(text):
    try:
        addr = ipaddress.ip_address(text.strip())
    except ValueError:
        return None
    if addr.version == 4 and any(addr in net for net in PRIVATE):
        return addr
    return None


def lan_address():
    """The private IPv4 address of the default route, or VT_LAN_IP if set."""
    if override := os.getenv("VT_LAN_IP"):
        addr = private_ipv4(override)
        if addr is None:
            raise SystemExit("VT_LAN_IP must be a private IPv4 address such as 192.168.1.20.")
        return addr
    out = subprocess.run(
        ["route", "-n", "get", "default"], check=False, capture_output=True, text=True, timeout=5
    ).stdout
    iface = next(
        (line.split(":", 1)[1].strip() for line in out.splitlines() if "interface:" in line), ""
    )
    found = ""
    if iface:
        found = subprocess.run(
            ["ipconfig", "getifaddr", iface], check=False, capture_output=True, text=True, timeout=5
        ).stdout
    addr = private_ipv4(found)
    if addr is None:
        raise SystemExit(
            "No private Wi-Fi address found. Join the same Wi-Fi or phone hotspot as the phone, "
            "or set VT_LAN_IP."
        )
    return addr


def _openssl(*args, cwd):
    subprocess.run(["openssl", *args], cwd=cwd, check=True, capture_output=True, timeout=60)


def _valid_for(cert, seconds):
    return (
        subprocess.run(
            ["openssl", "x509", "-checkend", str(seconds), "-noout", "-in", str(cert)],
            check=False,
            capture_output=True,
            timeout=10,
        ).returncode
        == 0
    )


def ensure_certs(addr, folder=TLS):
    """Create the local CA once, and a server certificate for this address."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    folder.chmod(0o700)
    ca, ca_key = folder / "ca.pem", folder / "ca.key"
    week = 7 * 24 * 3600
    if not (ca.is_file() and ca_key.is_file() and _valid_for(ca, 30 * 24 * 3600)):
        (folder / "ca.cnf").write_text(CA_CONFIG)
        _openssl(
            "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", "ca.key",
            "-out", "ca.pem", "-days", "397", "-sha256", "-config", "ca.cnf", cwd=folder,
        )  # fmt: skip
        _openssl("x509", "-in", "ca.pem", "-outform", "der", "-out", CA_NAME, cwd=folder)
        for stale in folder.glob("server-*"):
            stale.unlink()
    cert, key = folder / f"server-{addr}.pem", folder / f"server-{addr}.key"
    if not (cert.is_file() and key.is_file() and _valid_for(cert, week)):
        (folder / "server.ext").write_text(
            "basicConstraints=CA:FALSE\n"
            "keyUsage=critical,digitalSignature,keyEncipherment\n"
            "extendedKeyUsage=serverAuth\n"
            f"subjectAltName=IP:{addr}\n"
            "authorityKeyIdentifier=keyid\n"
        )
        _openssl(
            "req", "-newkey", "rsa:2048", "-nodes", "-keyout", key.name, "-out", "server.csr",
            "-subj", f"/CN={addr}", cwd=folder,
        )  # fmt: skip
        _openssl(
            "x509", "-req", "-in", "server.csr", "-CA", "ca.pem", "-CAkey", "ca.key",
            "-CAcreateserial", "-out", cert.name, "-days", "90", "-sha256",
            "-extfile", "server.ext", cwd=folder,
        )  # fmt: skip
    for path in folder.iterdir():
        path.chmod(0o600)
    return ca, cert, key


async def _pipe(reader, writer):
    try:
        while data := await reader.read(65536):
            writer.write(data)
            await writer.drain()
    except (ConnectionError, OSError):
        pass
    finally:
        writer.close()


async def tls_proxy(addr, public, private, cert, key):
    """Terminate HTTPS on addr:public and pass bytes to 127.0.0.1:private (like Serve)."""
    context = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
    context.load_cert_chain(cert, key)

    async def handle(reader, writer):
        try:
            up_reader, up_writer = await asyncio.open_connection("127.0.0.1", private)
        except OSError:
            writer.close()
            return
        await asyncio.gather(_pipe(reader, up_writer), _pipe(up_reader, writer))

    return await asyncio.start_server(handle, str(addr), public, ssl=context)


async def ca_download(addr, ca_der, port=CA_PORT):
    """Plain HTTP on the Wi-Fi address that serves only the public CA certificate."""
    body = Path(ca_der).read_bytes()

    async def handle(reader, writer):
        try:
            line = await asyncio.wait_for(reader.readline(), 5)
            while (await asyncio.wait_for(reader.readline(), 5)) not in (b"\r\n", b"\n", b""):
                pass
            if line.split()[:2] == [b"GET", f"/{CA_NAME}".encode()]:
                head = (
                    "HTTP/1.1 200 OK\r\nContent-Type: application/x-x509-ca-cert\r\n"
                    f'Content-Disposition: attachment; filename="{CA_NAME}"\r\n'
                    f"Content-Length: {len(body)}\r\nConnection: close\r\n\r\n"
                )
                writer.write(head.encode() + body)
            else:
                writer.write(
                    b"HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"
                )
            await writer.drain()
        except (TimeoutError, ConnectionError, OSError, IndexError):
            pass
        finally:
            writer.close()

    return await asyncio.start_server(handle, str(addr), port)
