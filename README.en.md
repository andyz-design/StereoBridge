<div align="center">

# StereoBridge

**Turn the phones and tablets you already own into a real multi-channel surround system for your Windows PC.**

*Over Wi-Fi, in the browser, no app to install.*

[中文](README.md) · **English**

[![License: MIT](https://img.shields.io/badge/license-MIT-orange.svg)](LICENSE)
![Platform](https://img.shields.io/badge/platform-Windows%2010%20%2F%2011-2b2f36)
![Python](https://img.shields.io/badge/python-3.11%20%7C%203.12%20%7C%203.13-2b2f36)
![Clients](https://img.shields.io/badge/clients-iPhone%20%C2%B7%20Android%20%C2%B7%20iPad%20%C2%B7%20tablets-2b2f36)

[Download](../../releases/latest) · [Quick start](#quick-start) · [Design docs](docs/redesign)

<img src="docs/images/ex.gif" alt="StereoBridge control panel: live levels, volume, offsets and status for every channel" width="100%">

</div>

## What it does

StereoBridge captures the **real multi-channel audio** Windows is playing (4.0 / 5.1 / 7.1), splits it by channel and streams each channel over your LAN to a browser on a different device:

```
        iPhone  ──  FL front left           FR front right  ──  Android phone
                         ╲                 ╱
                         PC / centre FC (optional)
                                  you
                         ╱                 ╲
              tablet in landscape: SL rear left + SR rear right (one device, two channels)

             subwoofer LFE (optional): a device connected to a subwoofer / big Bluetooth speaker
```

- The rear channels only come from multi-channel audio Windows really outputs. **Surround is never faked** with L−R tricks or reverb; when the PC only plays stereo, the page tells you.
- The browser is the client: open one address on a phone or tablet, nothing to install.
- Two phones make a stereo pair; add a centre FC and a subwoofer LFE for full 5.1.
- English and Chinese UI: picked from the browser language, switchable at the top right; the PC console follows the Windows display language.

## Features

| | |
|---|---|
| **Scan to join** | The console and the control panel show a QR code; the phone camera opens the page with the pairing code filled in |
| **Multi-device sync** | One shared timeline and buffer; each device's own output latency (Bluetooth included) is measured and compensated; one-click auto calibration with the PC microphone |
| **Subwoofer** | Plays the LFE channel of 5.1 / 7.1; *bass management* also sends every channel's bass below 120 Hz to it (what an AV receiver does), so stereo music has bass too; 120 Hz Linkwitz-Riley low-pass on the PC |
| **Room view** | An isometric living room: connected devices appear at their positions as a phone / tablet / laptop model; drag a device to change its channel, tap it to swap left/right, locate it (flash + beep) or test it |
| **Front stereo** | One device plays front left + right (FL+FR), e.g. a laptop or TV speaker; the same for the rear (SL+SR) |
| **Control panel** | All six channels on one screen: live levels, device, status light, round trip / buffer / output delay; per-channel volume, mute, delay offset; master volume; test every channel; per-device diagnostics |
| **Adaptive buffer** | Raised automatically on dropouts, then glides back to your value once the network is stable - inaudibly |
| **No distortion** | Peak limiter + soft clipping on the PC and an output limiter on every device (never clips); *Speaker maximum* sets each speaker's own ceiling, with a test sound; speaker protection removes deep bass; real-time priority capture that rides out a busy PC |
| **Smooth** | Phones / tablets use the stable output mode and a bigger buffer that grows on dropouts; animations adapt to the device and pause while it plays |
| **Made for phones** | Plays with the iPhone silent switch on; lock-screen / notification controls; resumes after calls or other apps; duplicate-role warning; tablets remember left/right per orientation |
| **Honest signal status** | Always labelled "PCM channel-based (not Dolby Atmos)"; missing rear / centre / LFE signal is shown as such |
| **Bilingual** | English / Chinese page, server messages, calibration results and console output |
| **LAN only** | 6-digit pairing code with lockout; audio never leaves your local network |

## Quick start

### Option 1: release build (recommended)

1. Download `StereoBridge-v*-windows-x64.zip` from [Releases](../../releases/latest) and unzip it anywhere.
2. Double-click **`Start.cmd`** (English console) or `启动.cmd` (Chinese console). On the first run Windows Firewall asks: allow **Private networks** only.
3. Scan the QR code in the window with a phone camera, tap where the device stands on the room map (FL / FR / FL+FR / SL+SR / FC / LFE …) and tap **Start playing**.
4. Open the same address in the PC's browser and choose **Control panel**: drag a device in the room view to change its channel, tap it to swap left/right, locate or test it; set volumes and offsets and run auto calibration.
5. A device crackles or stutters: reload its page, then in *Advanced settings → Speaker maximum* tap *Test the maximum* and lower the limit until the test sounds clean.

> The release is an unsigned single-file program; Windows SmartScreen may say "Windows protected your PC" - choose *More info → Run anyway*, or run from source.

### Option 2: from source

Requires Windows 10 / 11 and Python 3.11–3.13.

```powershell
git clone https://github.com/pascal112711-max/StereoBridge.git
cd StereoBridge
.\run-stereo.ps1 --demo4 --host 0.0.0.0     # four test tones first, to check the devices connect
.\run-stereo.ps1 --host 0.0.0.0             # the real system sound
```

The first run creates `.venv` and installs the dependencies. Common options:

| Option | Effect |
|---|---|
| `--demo` / `--demo4` | Stereo / four-channel test tones (no multi-channel sound card needed) |
| `--probe` | List playback devices and channel counts: is real surround available? |
| `--play-test` | Play a tone on each physical channel of the default output |
| `--host IP` / `--port N` | Listen address, default `0.0.0.0:8765` |
| `--new-pin` / `--pin 123456` | New pairing code / fixed pairing code |
| `--lang en` / `--lang zh` | Console language (default: the Windows display language) |
| `--lfe-mix` | Fold LFE into FL/FR while no subwoofer device is connected |
| `--no-persist` | Do not read or write the local settings and pairing code files |

### Option 3: the Windows desktop client (control panel)

The PC side does not need a browser either: `client/` holds a desktop client (Tauri 2 + WebView2) that starts the audio service by itself and opens straight into the control panel; *Add a device* shows the QR code and the pairing code. Phones and tablets still join from their browser - nothing to install.

The installer carries the audio service, so the PC does not need Python. Building it needs Python 3.11–3.13, Node 20+, pnpm and Rust:

```powershell
.\build-release.ps1 -Desktop     # the release zip, plus release\StereoBridge-Desktop-v<version>-windows-x64-setup.exe
```

The script builds and smoke-tests `StereoBridge.exe` first, then puts that file into the desktop client's installer as its audio service. Run the installer and open StereoBridge from the Start menu; it installs for the current user into `%LOCALAPPDATA%\StereoBridge` (no administrator rights needed), and the pairing code and settings are kept in that folder too (uninstalling leaves those two files). The installer is unsigned as well: handle the SmartScreen and firewall prompts as in option 1.

To work on the client alone, build it by itself; the program and installer you get this way come without the audio service:

```powershell
pnpm --dir client install                      # needs Node 20+, pnpm and Rust
pnpm --dir client desktop:build                # client\src-tauri\target\release\StereoBridge-Desktop.exe and an installer
```

The client looks for the audio service in this order: the `STEREOBRIDGE_SERVER` environment variable (path of a `StereoBridge.exe` or a `server.py`) → `StereoBridge.exe` or `stereobridge-server.exe` next to the client (the installer ships the latter) → `server.py` in the source checkout it lives in (run with `.venv`, `py -3`, or the interpreter named by `STEREOBRIDGE_PYTHON`). If a StereoBridge service already answers on port 8765, it simply connects to that one.

### Getting multi-channel audio out of Windows

Run `--probe` to see how many channels the default playback device has. With only 2, configure it as Quadraphonic / 5.1 / 7.1 in *Sound settings → Configure speakers*, or use a multi-channel virtual sound card, and set the player's output to multi-channel too.

## How it works

```
Windows default output ──WASAPI loopback──▶ channel routing (4/6/8 → FL FR SL SR FC · LFE 120 Hz low-pass)
   ──▶ gain ramp · limiter · de-click ──▶ 20 ms PCM packets (frame index + PC clock)
   ──▶ WebSocket ──▶ each browser: clock sync · shared buffer · output latency compensation ──▶ speaker
```

- Protocol: 48 kHz / 16-bit PCM, 960 frames per packet; header `uint32 frame index + float64 PC clock ms`.
- Sync: every device measures its clock offset to the PC repeatedly and steers its playhead to "when this frame must leave the speaker"; small errors are corrected slowly, large ones by a jump.
- Calibration: a ~40 ms chirp is played on each channel in turn and recorded with the PC microphone; cross-correlation gives each device's real arrival time.

## Project layout

```
server.py           audio capture, HTTP/WebSocket server, adaptive buffer, calibration, CLI
surround.py         routing, packets, clock mapping, limiter/de-click, subwoofer low-pass, calibration maths (pure NumPy)
qr.py               pure-Python QR encoder (scan to join, no extra dependency)
client/             front-end source (React + TypeScript + Vite): device page, control panel, room view, English/Chinese; client/src-tauri is the Windows desktop client
web/                the built front end (generated from client/ and committed; server.py sends it to browsers, no Node needed to run)
tests/              unit tests and Playwright browser end-to-end tests
docs/redesign/      PRFAQ, PRD, design, backend iteration notes (Chinese)
build-release.ps1   builds the Windows release package
```

## Development and tests

```powershell
.\run-tests.ps1          # unit tests (installs pytest on first use)
.\run-tests.ps1 -E2E     # plus the browser end-to-end test (needs playwright==1.58.0 and Chromium)
.\build-release.ps1      # tests, then release\StereoBridge-v<version>-windows-x64.zip
.\build-release.ps1 -Desktop   # the same, plus the desktop client's installer (see option 3)
```

Node (20+) and pnpm are only needed to change the front end:

```powershell
pnpm --dir client install    # front-end dependencies
pnpm --dir client dev        # dev server (http://localhost:5173, proxied to a server.py running on port 8765)
pnpm --dir client build      # type-check and regenerate web/; build after changing client/, then run the tests above
```

## Known limitations

- Windows only (WASAPI loopback capture); without multi-channel output from the PC the rear channels are silent.
- The page runs over plain `http://` on the LAN, so it uses `ScriptProcessorNode` (audio computed on the page's main thread) and cannot keep the screen on; animations pause and buffers grow while a device plays to avoid dropouts; iOS may pause audio when locked.
- Sync is close alignment (a few to ~15 ms after calibration) with an overall buffer delay: fine for films and music, not for latency-sensitive games.
- A phone's own speaker cannot reproduce subwoofer bass: connect the LFE device to a subwoofer, amplifier or large Bluetooth speaker.
- No Dolby Atmos: Windows loopback only exposes the already-rendered speaker channels, without object metadata.
- The pairing code is a simple LAN pairing and the stream is not encrypted: do not use it on untrusted networks.

## License

[MIT](LICENSE) © 2026 pascal112711-max. Dependencies (aiohttp, NumPy, SoundCard, …) keep their own licences, which ship with the release package. Masthead images on the page come from [Lorem Picsum](https://picsum.photos) (Unsplash licence).
