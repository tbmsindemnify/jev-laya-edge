#!/usr/bin/python3
"""Register this unpacked extension's local helper with Microsoft Edge Stable."""

import base64
import hashlib
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

project = Path(__file__).resolve().parent
host = project / "jev-host.py"
key = json.loads((project / "edge/manifest.json").read_text())["key"]
digest = hashlib.sha256(base64.b64decode(key)).hexdigest()[:32]
extension = digest.translate(str.maketrans("0123456789abcdef", "abcdefghijklmnop"))

name = "org.jevlaya.page_classifier"
if sys.platform == "win32":
    import winreg

    directory = Path(os.environ["LOCALAPPDATA"]) / "JevLaya"
    directory.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as build:
        subprocess.run([
            sys.executable, "-m", "PyInstaller", "--onefile", "--console",
            "--name", "jev-laya-host", "--distpath", build, "--workpath", str(Path(build) / "work"),
            "--specpath", build, str(host),
        ], check=True)
        host = directory / "jev-laya-host.exe"
        shutil.copy2(Path(build) / host.name, host)
elif sys.platform == "darwin":
    directory = Path.home() / "Library/Application Support/Microsoft Edge/NativeMessagingHosts"
    launcher = Path.home() / "Library/Application Support/JevLaya/jev-host"
    launcher.parent.mkdir(parents=True, exist_ok=True)
    launcher.write_text(f'#!/bin/sh\nexec {shlex.quote(sys.executable)} {shlex.quote(str(host))} "$@"\n')
    launcher.chmod(0o755)
    host = launcher
elif sys.platform.startswith("linux"):
    directory = Path.home() / ".config/microsoft-edge/NativeMessagingHosts"
    host.chmod(0o755)
else:
    sys.exit(f"Unsupported platform: {sys.platform}")

directory.mkdir(parents=True, exist_ok=True)
manifest = {
    "name": name,
    "description": "Jev page classifier for Edge",
    "path": str(host),
    "type": "stdio",
    "allowed_origins": [f"chrome-extension://{extension}/"],
}
path = directory / f"{name}.json"
path.write_text(json.dumps(manifest, indent=2) + "\n")
if sys.platform == "win32":
    registry_path = rf"Software\Microsoft\Edge\NativeMessagingHosts\{name}"
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, registry_path, 0,
                            winreg.KEY_WRITE | winreg.KEY_WOW64_32KEY) as registry_key:
        winreg.SetValueEx(registry_key, "", 0, winreg.REG_SZ, str(path))

print(f"Registered {name} for Edge extension {extension}.")
