"""Exercise the registered executable with Edge frames and a local score fixture."""
import json
import struct
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

name = "org.jevlaya.page_classifier"
if sys.platform == "win32":
    import winreg

    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, rf"Software\Microsoft\Edge\NativeMessagingHosts\{name}",
                        0, winreg.KEY_READ | winreg.KEY_WOW64_32KEY) as key:
        manifest = Path(winreg.QueryValueEx(key, "")[0])
elif sys.platform == "darwin":
    manifest = Path.home() / f"Library/Application Support/Microsoft Edge/NativeMessagingHosts/{name}.json"
else:
    manifest = Path.home() / f".config/microsoft-edge/NativeMessagingHosts/{name}.json"

registration = json.loads(manifest.read_text())
origin, = registration["allowed_origins"]
assert origin == "chrome-extension://pldebicihemankhahoaddfbonpoikjpa/"

class Fixture(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        assert self.path == "/v1/systemone" and body["state"]["reader_criterion"] == "test"
        score = {"red": 0, "yellow": 2, "green": 4}[body["state"]["passage"]]
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps({"answers": {"rating": {"score": score}}}).encode())

with HTTPServer(("127.0.0.1", 8010), Fixture) as server:
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    items = [{"text": text, "role": "paragraph"} for text in ("red", "yellow", "green")]
    payload = json.dumps({"criterion": "test", "items": items}).encode()
    result = subprocess.run([registration["path"], origin], input=struct.pack("=I", len(payload)) + payload,
                            stdout=subprocess.PIPE, check=True, timeout=60)
    size, = struct.unpack("=I", result.stdout[:4])
    assert len(result.stdout[4:]) == size
    assert json.loads(result.stdout[4:]) == {"scores": [0, 50, 100]}
    server.shutdown()
