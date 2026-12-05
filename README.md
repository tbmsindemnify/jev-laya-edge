# Jev for local Laya

An unpacked Microsoft Edge extension for Linux that colors visible passages and product cards by relevance as you scroll. Enter a search criterion, or leave it blank to rate reading quality. Each box has a translucent fill that keeps the text readable.

## Setup

1. Install Python 3 with virtual environment support and Microsoft Edge Stable on Linux.
2. Start a local [Laya](https://github.com/NandhaKishorM/laya) inference server. From your checkout:

   ```sh
   python3 -m venv .venv
   .venv/bin/python -m pip install 'laya[serve]'
   LAYA_HOST=127.0.0.1 LAYA_PORT=8010 .venv/bin/laya-serve
   ```

   Leave the server running. The first inference may download the English model weights. You can check readiness with `curl --fail http://127.0.0.1:8010/health`.

3. In a second terminal, run `python3 install-host.py` from this checkout. Keep the checkout in place. The installer registers the Python helper in Edge Stable's per-user native messaging directory.
4. Open `edge://extensions`, turn on **Developer mode**, choose **Load unpacked**, and select the **edge** folder. Pin **Jev for local Laya** if you want a toolbar Stop button.

## Use

On a regular web page, press **Alt+Shift+J** to start or stop. If that shortcut is already taken, assign a free one at `edge://extensions/shortcuts`. A mouse button mapped to the assigned shortcut also works.

Enter what you want in **What are you looking for?**, then press **Enter** or **Apply**. **Green cutoff** offers 25%, 50%, 75%, and 100%. Green means the estimated match meets the cutoff, yellow means a positive match below it, and red means the lowest rating. Moving the slider recolors cached results. The percentage represents match strength, not statistical accuracy.

Scanning and settings follow the active tab. **Stop** clears the colors across tabs. The extension reads main-document text, skips editable fields, and groups recognized product cards. Image contents, embedded documents, and browser-internal pages are outside its scope.

## Data flow

While scanning, Edge sends visible or nearby text, element roles, and the applied criterion to the native helper. The helper sends these to the English model at the fixed loopback address `127.0.0.1:8010`. It bypasses HTTP proxies and refuses redirects. No inference API key is required. The manifest's `key` is a **public** extension-identity key used to match the native host registration.

Edge stores the criterion, enabled state, and slider setting in local extension storage. Passage scores are cached in memory while scanning. If the local service is unavailable, the panel shows an error and offers a retry.
