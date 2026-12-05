# Jev for local Laya

An unpacked Microsoft Edge extension for Windows, macOS, and Linux that colors visible passages and product cards by relevance as you scroll. Enter a search criterion, or leave it blank to rate reading quality. Each box has a translucent fill that keeps the text readable.

## Setup

Install Microsoft Edge Stable and Python 3.12, then download or clone this repository. Open a terminal in the checkout. These commands install the [Laya inference server](https://github.com/NandhaKishorM/laya) in a virtual environment and register the helper for the current user.

### Windows (PowerShell)

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install "laya[serve]" pyinstaller
.\.venv\Scripts\python.exe install-host.py
$env:LAYA_HOST = "127.0.0.1"
$env:LAYA_PORT = "8010"
.\.venv\Scripts\laya-serve.exe
```

The installer builds a native messaging executable under the current user's Local AppData and registers it with Edge in the current user's registry.

### macOS and Linux

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install 'laya[serve]'
.venv/bin/python install-host.py
LAYA_HOST=127.0.0.1 LAYA_PORT=8010 .venv/bin/laya-serve
```

### Load Jev in Edge

Leave the server running. The first inference may download the English model weights. Open `http://127.0.0.1:8010/health` to check readiness. In the Edge profile where you want Jev, open `edge://extensions`, turn on **Developer mode**, choose **Load unpacked**, and select this repository's **edge** folder. Keep the checkout and virtual environment in place. Pin **Jev for local Laya** for access to the toolbar control.

## Use

On a regular web page, press **Alt+Shift+J** (**Option+Shift+J** on Mac) to start or stop. If that shortcut is already taken, assign a free one at `edge://extensions/shortcuts`. A mouse button mapped to the assigned shortcut also works.

Enter what you want in **What are you looking for?**, then press **Enter** or **Apply**. **Green cutoff** offers 25%, 50%, 75%, and 100%. Green means the estimated match meets the cutoff, yellow means a positive match below it, and red means the lowest rating. Moving the slider recolors cached results. The percentage represents match strength, not statistical accuracy.

Scanning and settings follow the active tab. **Stop** clears the colors across tabs. The extension reads main-document text, skips editable fields, and groups recognized product cards. Image contents, embedded documents, and browser-internal pages are outside its scope.

## Data flow

While scanning, Edge sends visible or nearby text, element roles, and the applied criterion to the native helper. The helper sends these to the English model at the fixed loopback address `127.0.0.1:8010`. It bypasses HTTP proxies and refuses redirects. No inference API key is required. The manifest's `key` is a **public** extension-identity key used to match the native host registration.

Edge stores the criterion, enabled state, and slider setting in local extension storage. Passage scores are cached in memory while scanning. If the local service is unavailable, the panel shows an error and offers a retry.

## System-wide overlay on Windows and macOS

The desktop overlay uses **TypeSafe Jev** (`jev-latest`). It reads visible English text on the display under the pointer, including mail, chat, and other apps. Create a Python 3.12 virtual environment named `.venv` in the checkout. Set your own `TYPESAFE_API_KEY` in the launcher environment or save the key as a single line in `~/.config/typesafe/key` (Windows: `%USERPROFILE%\.config\typesafe\key`). Keep this file private. The desktop overlay works independently of Edge and its native host registration.

| Platform | One-time desktop setup, from the checkout | Launch |
| --- | --- | --- |
| Windows | Install Tesseract OCR with English data (`winget install --id UB-Mannheim.TesseractOCR -e`). Run `.\.venv\Scripts\python.exe -m pip install -r desktop/requirements.txt`. | Double-click **Start Jev.cmd** in the desktop folder. |
| macOS | Install Tesseract OCR (`brew install tesseract`). Run `.venv/bin/python -m pip install -r desktop/requirements.txt`. | Double-click **Start Jev.command** in the desktop folder. On first activation allow Screen Recording for the requesting process in System Settings, then relaunch if prompted. |

1. Choose **Start Jev · send text to TypeSafe** from the Jev tray or menu bar icon. Windows also supports a single left-click on the tray icon.
2. Enter your prompt and click **Apply**. A blank prompt rates reading quality. Move **Green cutoff** to 25%, 50%, 75%, or 100% to recolor existing boxes. Green meets the cutoff, yellow is a weaker positive match, and red is the lowest rating. You can click and scroll through the translucent fills.
3. Click **×** to clear the boxes and stop capture and classification. The icon stays available to start again. Choose **Quit Jev** to exit completely.

Screen images are processed in memory by local OCR. While scanning, the overlay sends recognized passages and the applied prompt to the hosted TypeSafe API. Use it on content you can share with TypeSafe. Jev saves the prompt and cutoff locally and clears the session's text cache when stopped. OCR depends on visible, legible text. Secure desktops, protected video, and content hidden from screen capture cannot be classified.
