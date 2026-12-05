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
source.showMaximized()
QTest.qWait(200)
if not args.live:
    server = HTTPServer(("127.0.0.1", 8010), Fixture)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    if not args.screen:
        patch.object(QScreen, "grabWindow", lambda *a: sample()).start()
    if sys.platform == "darwin" and not args.screen:
        patch("Quartz.CGPreflightScreenCaptureAccess", return_value=True).start()
# QSettings(organization, application) uses the native registry on Windows.
# Give each run its own settings file, including repeated runs on one runner.
with patch("overlay.QSettings", return_value=QSettings(str(Path(tmp.name) / "test.ini"), QSettings.IniFormat)):
    overlay = Overlay(app)
assert overlay.tray.isVisible() and not overlay.active
overlay.prompt.setText("Kitchen sink")
overlay.action.trigger()
def fixture_ready():
    found = {token for token in ("Garden", "Office", "Kitchen") for text in overlay.cache if token in text}
    return len(found) == 3 and overlay.layer.isVisible() and not overlay.settle.isActive()

wait_for(fixture_ready)
if not args.live:
    assert {label for _, label in overlay.layer.boxes} == set(RGB), (overlay.cache, overlay.label.text())
    frame = overlay.layer.grab().toImage()
    for rect, label in overlay.layer.boxes:
        point = rect.center() * frame.devicePixelRatio()
        color = frame.pixelColor(point)
        assert color.alpha() == 61 and all(abs(a-b) <= 3 for a,b in zip(color.getRgb()[:3], RGB[label]))
    if args.screen:
        # Check the OS-composited screen independently of the layer's own backing store.
        wait_for(lambda: overlay.layer.isVisible() and overlay.timer.remainingTime() > 300)
        QTest.qWait(100)
        from PIL import ImageGrab
        display = ImageGrab.grab(include_layered_windows=True).convert("RGB")
        screen = overlay.layer.screen().geometry()
        scale = display.width / screen.width()
        fixture_rects = [rect for text,rect in overlay.regions if
                         any(word in text for word in ("Garden", "Office", "Kitchen"))]
        for rect, label in overlay.layer.boxes:
            if rect not in fixture_rects:
                continue
            pixel_rect = QRect(rect.topLeft() * scale, rect.size() * scale)
            expected = [round(255*(1-61/255) + channel*61/255) for channel in RGB[label]]
            def blended(x, y):
                rgb = display.getpixel((x, y))
                return all(abs(a-b) <= 8 for a,b in zip(rgb, expected))
            assert any(blended(x, y) for y in range(pixel_rect.top(), pixel_rect.bottom(), 2)
                       for x in range(pixel_rect.left(), pixel_rect.right(), 2)), (label, rect, expected, display.crop((pixel_rect.left(), pixel_rect.top(), pixel_rect.right(), pixel_rect.bottom())).getcolors(10000)[:10])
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
