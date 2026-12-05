"""Exercise the tray action, OCR, helper, rendering, strictness and stop/restart."""
import argparse
import json
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "desktop"))
from overlay import Overlay, RGB
from PySide6.QtCore import QRect, QSettings, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPixmap, QScreen
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel

parser = argparse.ArgumentParser()
parser.add_argument("--live", action="store_true", help="Use the real screen and a running local Laya.")
parser.add_argument("--screen", action="store_true", help="Capture a fixture window on the real desktop.")
args = parser.parse_args()
app = QApplication([])
app.setQuitOnLastWindowClosed(False)
tmp = tempfile.TemporaryDirectory()
QSettings.setDefaultFormat(QSettings.IniFormat)
QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, tmp.name)

class Fixture(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        text = body["state"]["passage"]
        score = next((value for token, value in (("Garden", 0), ("Office", 2), ("Kitchen", 4))
                      if token in text), 0)
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps({"answers": {"rating": {"score": score}}}).encode())

def wait_for(predicate):
    end = time.monotonic() + 45
    while time.monotonic() < end and not predicate():
        QTest.qWait(40)
    assert predicate(), (overlay.status.text(), list(overlay.cache))

def sample():
    image = QImage(1000, 700, QImage.Format_RGB32)
    image.fill(Qt.white)
    painter = QPainter(image)
    painter.setFont(QFont("Arial", 24))
    for y, line in enumerate(("Garden seeds and flowers", "Office desk and chair", "Kitchen sink and faucet")):
        painter.drawText(60, 260 + y*135, line)
    painter.end()
    return QPixmap.fromImage(image)

source = QLabel()
source.setPixmap(sample())
source.showFullScreen()
QTest.qWait(200)
if not args.live:
    server = HTTPServer(("127.0.0.1", 8010), Fixture)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    if not args.screen:
        patch.object(QScreen, "grabWindow", lambda *a: sample()).start()
    if sys.platform == "darwin" and not args.screen:
        patch("Quartz.CGPreflightScreenCaptureAccess", return_value=True).start()
overlay = Overlay(app)
assert overlay.tray.isVisible() and not overlay.active
overlay.prompt.setText("Kitchen sink")
overlay.action.trigger()
wait_for(lambda: len(overlay.layer.boxes) >= 3 and overlay.layer.isVisible())
if not args.live:
    assert {label for _, label in overlay.layer.boxes} == set(RGB)
    frame = overlay.layer.grab().toImage()
    for rect, label in overlay.layer.boxes:
        point = rect.center() * frame.devicePixelRatio()
        color = frame.pixelColor(point)
        assert color.alpha() == 61 and all(abs(a-b) <= 3 for a,b in zip(color.getRgb()[:3], RGB[label]))
overlay.slider.setValue(2)
assert overlay.label.text().endswith("50%")
if not args.live:
    assert [c for _, c in overlay.layer.boxes].count("green") == 2
QTest.mouseClick(overlay.close_button, Qt.LeftButton)
assert not overlay.active and not overlay.layer.isVisible() and not overlay.timer.isActive()
assert not overlay.process and not overlay.cache and not overlay.panel.isVisible()
overlay.action.trigger()
assert overlay.active and overlay.slider.value() == 2 and overlay.criterion == "Kitchen sink"
QTest.mouseClick(overlay.close_button, Qt.LeftButton)
QTest.qWait(250)
assert not overlay.layer.isVisible() and not overlay.settle.isActive()
print("Activation, OCR, fills, slider, X and restart passed.")
