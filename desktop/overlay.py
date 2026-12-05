"""Tray-controlled desktop overlay. All capture and classification is opt-in."""
import csv
import io
import json
import math
import os
import shutil
import struct
import sys
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice, QPoint, QProcess, QRect, QSettings, Qt, QTimer
from PySide6.QtGui import QColor, QCursor, QIcon, QPainter
from PySide6.QtWidgets import (QApplication, QHBoxLayout, QLabel, QLineEdit, QMenu, QPushButton,
                               QSlider, QSystemTrayIcon, QVBoxLayout, QWidget)

ROOT = Path(__file__).resolve().parents[1]
RGB = {"green": (66, 217, 130), "yellow": (255, 204, 71), "red": (255, 103, 108)}
FLOAT = Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint


def ocr_program():
    candidates = [shutil.which("tesseract"), "/opt/homebrew/bin/tesseract", "/usr/local/bin/tesseract"]
    if os.name == "nt":
        candidates.append(Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Tesseract-OCR/tesseract.exe")
    return next((str(p) for p in candidates if p and Path(p).is_file()), None)


def passages(data, size, bounds, excluded):
    groups = {}
    sx, sy = bounds.width() / size.width(), bounds.height() / size.height()
    # TSV's final column is free text, including literal quotation marks.
    for row in csv.DictReader(io.StringIO(data), delimiter="\t", quoting=csv.QUOTE_NONE):
        if row["level"] != "5" or not row["text"].strip() or float(row["conf"]) < 45:
            continue
        x, y, w, h = (int(row[k]) for k in ("left", "top", "width", "height"))
        rect = QRect(int(x*sx), int(y*sy), math.ceil(w*sx), math.ceil(h*sy))
        if rect.translated(bounds.topLeft()).intersects(excluded):
            continue
        key = (row["block_num"], row["par_num"])
        words, region = groups.get(key, ([], QRect()))
        words.append(row["text"])
        groups[key] = words, region.united(rect)
    return [(" ".join(words)[:2000], rect) for words, rect in groups.values()]


def mac_spaces(widget):
    if sys.platform == "darwin":
        import AppKit
        import objc
        window = objc.objc_object(c_void_p=int(widget.winId())).window()
        window.setCollectionBehavior_(AppKit.NSWindowCollectionBehaviorCanJoinAllSpaces |
                                      AppKit.NSWindowCollectionBehaviorFullScreenAuxiliary)
        window.setHidesOnDeactivate_(False)


class Layer(QWidget):
    def __init__(self):
        super().__init__(None, FLOAT | Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.boxes = []
        mac_spaces(self)

    def paintEvent(self, event):
        painter = QPainter(self)
        for rect, label in self.boxes:
            painter.fillRect(rect, QColor(*RGB[label], 61))
        painter.end()


class Panel(QWidget):
    def closeEvent(self, event):
        self.stop()
        event.accept()


class Overlay:
    def __init__(self, app):
        self.app = app
        self.settings = QSettings("JevLaya", "Desktop")
        self.layer = Layer()
        self.panel = Panel(None, FLOAT)
        self.panel.setWindowTitle("Laya overlay")
        self.panel.stop = self.stop
        layout = QVBoxLayout(self.panel)
        row = QHBoxLayout()
        self.prompt = QLineEdit(str(self.settings.value("criterion", "")))
        self.prompt.setPlaceholderText("What are you looking for?")
        self.prompt.setMaxLength(300)
        self.prompt.setAccessibleName("Relevance prompt")
        self.prompt.returnPressed.connect(self.apply)
        row.addWidget(self.prompt)
        apply_button = QPushButton("Apply")
        apply_button.clicked.connect(self.apply)
        row.addWidget(apply_button)
        self.close_button = QPushButton("×")
        self.close_button.setAccessibleName("Stop overlay")
        self.close_button.setToolTip("Stop scanning")
        self.close_button.clicked.connect(self.stop)
        row.addWidget(self.close_button)
        layout.addLayout(row)
        row = QHBoxLayout()
        self.label = QLabel()
        row.addWidget(self.label)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setAccessibleName("Green match cutoff")
        self.slider.setRange(1, 4)
        self.slider.setValue(int(self.settings.value("cutoff", 4)))
        self.slider.valueChanged.connect(self.recolor)
        row.addWidget(self.slider)
        layout.addLayout(row)
        self.status = QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.panel.setFixedWidth(360)
        mac_spaces(self.panel)
        self.tray = QSystemTrayIcon(QIcon(str(ROOT / "edge/icons/jev-32.png")), app)
        self.tray.setToolTip("Jev · local Laya")
        self.menu = QMenu()
        self.action = self.menu.addAction("Start overlay")
        self.action.triggered.connect(self.toggle)
        self.menu.addAction("Quit Jev", self.quit)
        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(self.tray_click)
        self.tray.show()
        self.timer = QTimer()
        self.timer.setInterval(1600)
        self.timer.timeout.connect(self.prepare_capture)
        self.settle = QTimer()
        self.settle.setSingleShot(True)
        self.settle.timeout.connect(self.capture)
        self.active = False
        self.process = None
        self.signature = None
        self.cache = {}
        self.regions = []
        self.recolor()
        app.aboutToQuit.connect(self.stop)

    def tray_click(self, reason):
        if sys.platform != "darwin" and reason == QSystemTrayIcon.Trigger:
            self.toggle()

    def toggle(self):
        if self.active:
            self.stop()
            return
        screen = self.app.screenAt(QCursor.pos()) or self.app.primaryScreen()
        self.panel.move(screen.availableGeometry().topLeft() + QPoint(18, 18))
        self.panel.show()
        self.active = True
        self.action.setText("Stop overlay")
        self.apply()

    def apply(self):
        if not self.active:
            return
        self.cancel()
        self.clear()
        self.criterion = self.prompt.text().strip()
        self.settings.setValue("criterion", self.criterion)
        self.ocr = ocr_program()
        if not self.ocr:
            self.status.setText("Install Tesseract OCR, then click Apply.")
            return
        if sys.platform == "darwin":
            from Quartz import CGPreflightScreenCaptureAccess, CGRequestScreenCaptureAccess
            if not CGPreflightScreenCaptureAccess() and not CGRequestScreenCaptureAccess():
                self.status.setText("Allow Screen Recording in System Settings and relaunch Jev.")
                return
        self.status.setText("Reading visible text…")
        self.timer.start()
        self.prepare_capture()

    def cancel(self):
        self.timer.stop()
        self.settle.stop()
        self.cancel_process()

    def cancel_process(self):
        proc, self.process = self.process, None
        if proc:
            proc.kill()

    def clear(self):
        self.cache.clear()
        self.regions = []
        self.signature = None
        self.layer.boxes = []
        self.layer.hide()

    def stop(self):
        self.active = False
        self.cancel()
        self.clear()
        self.panel.hide()
        self.action.setText("Start overlay")

    def quit(self):
        self.stop()
        self.app.quit()

    def prepare_capture(self):
        if self.active:
            self.layer.hide()
            self.settle.start(85)

    def capture(self):
        if not self.active:
            return
        screen = self.app.screenAt(QCursor.pos()) or self.app.primaryScreen()
        bounds = screen.geometry()
        image = screen.grabWindow(0).toImage()
        if image.isNull():
            self.cancel_process()
            self.clear()
            self.status.setText("Screen capture unavailable. Check screen recording permission.")
            return
        excluded = self.panel.frameGeometry().adjusted(-8, -8, 8, 8)
        # Mask our panel before OCR and change detection. QPainter uses logical pixels.
        painter = QPainter(image)
        painter.fillRect(excluded.translated(-bounds.topLeft()), Qt.white)
        painter.end()
        image.setDevicePixelRatio(1)
        thumbnail = image.scaledToWidth(360, Qt.SmoothTransformation)
        stamp = (bounds.getRect(), bytes(thumbnail.constBits()))
        if stamp == self.signature:
            self.recolor()
            return
        self.signature = stamp
        self.cancel_process()
        self.regions = []
        self.layer.boxes = []
        self.layer.setGeometry(bounds)
        buf = QBuffer()
        buf.open(QIODevice.WriteOnly)
        image.save(buf, "PNG")
        size = image.size()

        def recognized(data):
            self.regions = passages(data.decode("utf-8", "replace"), size, bounds, excluded)
            self.recolor()
            self.score_next()

        self.run(self.ocr, ["stdin", "stdout", "--psm", "3", "tsv"], bytes(buf.data()), recognized)

    def run(self, program, args, data, done):
        proc = QProcess(self.panel)
        self.process = proc

        def failure(message):
            if self.process is proc:
                self.process = None
                self.timer.stop()
                self.status.setText(message + " Click Apply to retry.")

        def finished(code, _status):
            if self.process is proc:
                if code:
                    failure("The local helper failed.")
                else:
                    self.process = None
                    try:
                        done(bytes(proc.readAllStandardOutput()))
                    except (ValueError, KeyError, struct.error, TypeError, IndexError):
                        self.timer.stop()
                        self.status.setText("Invalid helper response. Click Apply to retry.")
            proc.deleteLater()

        def error(kind):
            if kind == QProcess.FailedToStart:
                failure("Could not launch the local helper.")
                proc.deleteLater()

        proc.finished.connect(finished)
        proc.errorOccurred.connect(error)
        proc.start(program, args)
        proc.write(data)
        proc.closeWriteChannel()

    def score_next(self):
        missing = list(dict.fromkeys(t for t, _ in self.regions if t not in self.cache))[:5]
        if not missing:
            self.status.setText("Scanning visible text" if self.regions else "Waiting for readable text")
            return
        self.status.setText("Checking relevance…")
        items = [{"text": text, "role": "paragraph"} for text in missing]
        body = json.dumps({"criterion": self.criterion, "items": items}).encode()

        def scored(data):
            size, = struct.unpack("=I", data[:4])
            if size != len(data) - 4:
                raise ValueError("Invalid frame")
            reply = json.loads(data[4:])
            if "error" in reply:
                self.timer.stop()
                self.status.setText(reply["error"])
                return
            self.cache.update(zip(missing, reply["scores"], strict=True))
            if len(self.cache) > 2000:
                current = {text for text, _ in self.regions}
                self.cache = {t: s for t, s in self.cache.items() if t in current}
            self.recolor()
            self.score_next()

        self.run(sys.executable, [str(ROOT / "jev-host.py")], struct.pack("=I", len(body)) + body, scored)

    def recolor(self):
        cutoff = self.slider.value() * 25
        self.label.setText(f"Green cutoff · {cutoff}%")
        self.settings.setValue("cutoff", self.slider.value())
        boxes = []
        for text, rect in self.regions:
            score = self.cache.get(text)
            if score is not None:
                label = "green" if score >= cutoff else "yellow" if score > 0 else "red"
                boxes.append((rect, label))
        self.layer.boxes = boxes
        self.layer.update()
        if self.active and boxes and not self.settle.isActive():
            self.layer.show()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    if sys.platform == "darwin":
        import AppKit
        AppKit.NSApplication.sharedApplication().setActivationPolicy_(AppKit.NSApplicationActivationPolicyAccessory)
    overlay = Overlay(app)
    sys.exit(app.exec())
