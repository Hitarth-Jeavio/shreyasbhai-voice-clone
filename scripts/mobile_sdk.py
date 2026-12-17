"""Download a pinned, local copy of the browser SDK once, without running npm scripts."""

import base64
import hashlib
import io
import json
import tarfile
from pathlib import Path
from urllib.request import urlopen

VERSION = "2.15.6"


def install():
    base = "https://registry.npmjs.org/livekit-client/"
    with urlopen(base + VERSION, timeout=45) as response:
        integrity = json.load(response)["dist"]["integrity"]
    with urlopen(base + f"-/livekit-client-{VERSION}.tgz", timeout=60) as response:
        data = response.read()
    actual = "sha512-" + base64.b64encode(hashlib.sha512(data).digest()).decode()
    if actual != integrity:
        raise ValueError("Browser SDK integrity check failed")
    folder = Path(".mobile")
    folder.mkdir(mode=0o700, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
        code = archive.extractfile("package/dist/livekit-client.umd.js").read()
    (folder / "livekit.js").write_bytes(code)


if __name__ == "__main__":
    install()
