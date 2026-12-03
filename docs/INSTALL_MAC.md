# Install on your Mac (step by step, no coding needed)

⏱️ About 10 minutes the first time. You'll install two free tools, download the project and run one command.

**Requirements:** macOS 13 or newer · about 1 GB free space · internet connection.

---

## 1. Install Python (free)

1. Open **https://www.python.org/downloads/macos/**.
2. Under *Stable Releases*, click the newest **Python 3.12** (or 3.13) → **macOS 64-bit universal2 installer**.
3. Open the downloaded `.pkg` from Downloads and click **Continue → Agree → Install** (enter your Mac password).
4. When it finishes, a Finder window opens. Double-click **Install Certificates.command** (this lets Python use
   secure internet connections). You can close everything after that.

## 2. Install Node.js (free)

1. Open **https://nodejs.org**.
2. Click the big **LTS** download button (macOS installer).
3. Open the `.pkg` and click **Continue → Agree → Install**.

> Node.js is only needed once, to build the app's screens. The app itself doesn't keep it running.

## 3. Download Market Intelligence Terminal

**Easiest:** on the project's GitHub page click the green **Code** button → **Download ZIP**. Then double-click the
ZIP in your Downloads folder to unzip it. You'll get a folder like `market-intelligence-terminal-main`.

*Tip:* move that folder somewhere permanent first (e.g. your home folder or Documents). The Desktop icon points to
it, so don't delete or rename it later.

**If you know git:**
```bash
git clone https://github.com/heysanjeevv/market-intelligence-terminal.git
```

## 4. Run the installer

1. Open **Terminal**: press **⌘ Space**, type `Terminal`, press **Enter**.
2. Type `cd` followed by a **space** (don't press Enter yet).
3. **Drag the project folder** from Finder into the Terminal window. Its path appears after `cd `.
4. Press **Enter**.
5. Type this and press **Enter**:
   ```bash
   bash install.sh
   ```
6. Wait 2–4 minutes. You'll see green `==>` steps, ending with **Done!**

What the installer does: creates a private Python environment inside the folder (`backend/.venv`), downloads the
libraries it needs, builds the screens (`desktop/dist`), and adds a **Market Terminal** shortcut to your Desktop.
It doesn't change system settings and needs no admin password.

> **A box pops up asking to install “command line developer tools”?** Click **Cancel**. They aren't needed.

## 5. Start the app

Double-click **Market Terminal** on your Desktop.

- The ticker appears at the bottom of your screen within a few seconds, and a 📈 icon appears in the menu bar.
- On the first launch a welcome guide opens. Read it, then close it.
- **“Market Terminal can't be opened because it is from an unidentified developer”:** right-click the icon →
  **Open** → **Open**. Only needed once. (If you downloaded the ZIP and it still refuses, run
  `xattr -dr com.apple.quarantine .` inside the project folder in Terminal, then try again.)

It starts with **free delayed prices**. For real-time prices, follow
**[Connect Angel One](ANGEL_ONE_SETUP.md)**.

## Start automatically when you log in

Right-click the ticker → **Settings → Appearance → Start at login**.

## Update to a newer version

Download the new ZIP (or `git pull`), then run `bash install.sh` again in the folder. Your settings, alerts and
saved API details are kept (they live in `~/.market-terminal` and your Keychain, not in the project folder).

## Uninstall

1. Settings → Data source → Angel One → **Remove saved** (deletes your keys from Keychain).
2. Settings → Appearance → turn **off** *Start at login*.
3. 📈 menu bar icon → **Quit Market Terminal**.
4. Delete the project folder, the **Market Terminal** shortcut on the Desktop, and the folder `~/.market-terminal`
   (in Finder: Go → Go to Folder → `~/.market-terminal`).

## Problems?

See the [FAQ in the README](../README.md#faq--troubleshooting) or [open an issue](https://github.com/heysanjeevv/market-intelligence-terminal/issues).
