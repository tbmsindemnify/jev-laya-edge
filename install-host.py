#!/usr/bin/python3
"""Register this unpacked extension's local helper with Edge on Linux."""

import base64
import hashlib
import json
from pathlib import Path

project = Path(__file__).resolve().parent
host = project / "jev-host.py"
key = json.loads((project / "edge/manifest.json").read_text())["key"]
digest = hashlib.sha256(base64.b64decode(key)).hexdigest()[:32]
extension = digest.translate(str.maketrans("0123456789abcdef", "abcdefghijklmnop"))

name = "org.jevlaya.page_classifier"
directory = Path.home() / ".config/microsoft-edge/NativeMessagingHosts"
directory.mkdir(parents=True, exist_ok=True)
host.chmod(0o755)
manifest = {
    "name": name,
    "description": "Jev page classifier for Edge",
    "path": str(host),
    "type": "stdio",
    "allowed_origins": [f"chrome-extension://{extension}/"],
}
path = directory / f"{name}.json"
path.write_text(json.dumps(manifest, indent=2) + "\n")
print(f"Registered {name} for Edge extension {extension}.")
