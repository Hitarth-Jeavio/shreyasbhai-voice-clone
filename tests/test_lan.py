import asyncio
import os
import ssl
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx

from app.lan import CA_NAME, ca_download, ensure_certs, lan_address, private_ipv4, tls_proxy


class Address(unittest.TestCase):
    def test_only_private_ipv4(self):
        for good in ("10.238.10.36", "172.20.10.2", "192.168.1.20"):
            self.assertIsNotNone(private_ipv4(good))
        for bad in ("100.105.66.67", "8.8.8.8", "127.0.0.1", "fd7a::1", "", "nope"):
            self.assertIsNone(private_ipv4(bad))

    def test_override(self):
        with patch.dict(os.environ, {"VT_LAN_IP": "192.168.1.20"}):
            self.assertEqual(str(lan_address()), "192.168.1.20")
        with patch.dict(os.environ, {"VT_LAN_IP": "8.8.8.8"}), self.assertRaises(SystemExit):
            lan_address()


class LocalHttps(unittest.IsolatedAsyncioTestCase):
    """Real certificates and sockets on loopback. Loopback is outside the CA's allowed
    ranges, so the server certificate is checked separately against a private address."""

    def test_certificate_limited_to_private_addresses(self):
        with tempfile.TemporaryDirectory() as folder:
            ca, cert, key = ensure_certs(private_ipv4("192.168.1.20"), folder)
            again = ensure_certs(private_ipv4("192.168.1.20"), folder)
            self.assertEqual(again, (ca, cert, key))
            self.assertTrue((Path(folder) / CA_NAME).is_file())
            self.assertEqual(oct(Path(folder).stat().st_mode & 0o777), "0o700")
            self.assertEqual(oct(key.stat().st_mode & 0o777), "0o600")
            import subprocess

            ok = subprocess.run(
                ["openssl", "verify", "-CAfile", str(ca), str(cert)],
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertIn("OK", ok.stdout)
            text = subprocess.run(
                ["openssl", "x509", "-in", str(ca), "-noout", "-text"],
                check=False,
                capture_output=True,
                text=True,
            ).stdout
            self.assertIn("Name Constraints: critical", text)

    async def test_proxy_and_certificate_download(self):
        async def upstream(reader, writer):
            await reader.readuntil(b"\r\n\r\n")
            writer.write(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\nOK")
            await writer.drain()
            writer.close()

        backend = await asyncio.start_server(upstream, "127.0.0.1", 0)
        private = backend.sockets[0].getsockname()[1]
        with tempfile.TemporaryDirectory() as folder:
            addr = private_ipv4("10.0.0.1")
            ca, cert, key = ensure_certs(addr, folder)
            # Bind on loopback for the test; skip hostname checks since the cert names 10.0.0.1.
            proxy = await tls_proxy("127.0.0.1", 0, private, cert, key)
            public = proxy.sockets[0].getsockname()[1]
            context = ssl.create_default_context(cafile=str(ca))
            context.check_hostname = False
            async with httpx.AsyncClient(verify=context) as client:
                response = await client.get(f"https://127.0.0.1:{public}/")
            self.assertEqual(response.text, "OK")
            download = await ca_download("127.0.0.1", Path(folder) / CA_NAME, port=0)
            port = download.sockets[0].getsockname()[1]
            async with httpx.AsyncClient() as client:
                got = await client.get(f"http://127.0.0.1:{port}/{CA_NAME}")
                missing = await client.get(f"http://127.0.0.1:{port}/ca.key")
            self.assertEqual(got.content, (Path(folder) / CA_NAME).read_bytes())
            self.assertEqual(got.headers["content-type"], "application/x-x509-ca-cert")
            self.assertEqual(missing.status_code, 404)
            for server in (proxy, download, backend):
                server.close()
                await server.wait_closed()


if __name__ == "__main__":
    unittest.main()
