# Lendpaw 🐾

**Your websites, borrowing a paw from your PC.**

Lendpaw is a small Windows tray app that lets *your own* websites use the computer you already have at home. A cheap server can hand over the heavy or awkward work, such as upscaling an image on a real graphics card, and get the result back. When the PC is off, the website simply waits or does it some other way.

*The name comes from "lend a paw", as in "lend a hand".*

- **One app, many websites.** Each website is a connection you can turn on, turn off or remove on its own.
- **No open ports.** The app only connects outwards, over HTTPS. Nothing to set up on the router.
- **Stays out of the way.** It runs at low priority, and graphics card work stops by itself when you open a game.
- **You see everything.** A local panel shows what is running, which website it is for and how many jobs were done.
- **Easy to extend.** A new ability is one folder with one Python file.

The interface is in English or Spanish, following the language of Windows.

## Install

You need Windows 10 or 11 (64-bit). Python is included.

1. Download `Lendpaw-X.Y.Z.zip` from [Releases](../../releases/latest).
2. Right click it, **Extract all**, to a short path such as `C:\Lendpaw-setup`.
3. Open `Install.bat`. It installs for your user only and does not need administrator rights.
4. Click the paw next to the clock to open the panel, press **Add a website**, and enter its address and key.

The app is not code-signed, so Windows may show an "unknown publisher" warning. You can also [build it yourself](#build-from-source).

**Update:** run `Install.bat` from the newer version. Connections and history are kept.
**Remove:** run `Uninstall.bat`. It also deletes connections and history.

## What it can do

| Module | What it does | Needs |
|---|---|---|
| `upscale` | Enlarges images x2 or x4 with Real-ESRGAN models | A graphics card with Vulkan |
| `mercadolibre` | Runs a Mercado Libre search and keeps only the listings whose title really has your words | Microsoft Edge WebView2 (already in Windows 11 and most Windows 10) |

Lendpaw is the PC half. The website half is yours: it has to offer a few HTTP routes, described in [docs/PROTOCOL.md](docs/PROTOCOL.md). [examples/server.py](examples/server.py) is a complete one in about 70 lines.

To teach it something new, read [docs/MODULES.md](docs/MODULES.md).

### About the Mercado Libre module

It opens the public results in a normal, visible Edge window (minimized), waits between pages and reads what is on screen. If Mercado Libre asks for a verification or a login, the job fails and says so; the module does not try to get around it. It can stop working when the site changes. Check that your use complies with Mercado Libre's terms, and keep it personal and light. This project is not affiliated with Mercado Libre.

The reader also works on its own, as a small search program: `app\modules\mercadolibre\reader\MLReader.exe`.

## Security

- **A website you add can give this PC work.** It can only ask for what the installed modules do, but add only websites you control or trust.
- Keys are stored as plain text in `%LOCALAPPDATA%\Lendpaw\data\config.json`, readable by your Windows user. Use a different key for each website.
- Addresses must be `https://`, except on this same PC.
- The panel listens on `127.0.0.1` only, and needs a random token that changes every time the app starts.

To report a vulnerability, use **Report a vulnerability** in the repository's Security tab.

## Files

Everything is in `%LOCALAPPDATA%\Lendpaw`. The `data` folder has the connections (`config.json`), the history (`usage.db`) and the log (`log.txt`).

## Build from source

You need Python 3.12 and the .NET SDK 8 or newer. Then, in PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File build.ps1
```

The package is left in `dist/`. Keep the repository in a short path: Windows fails to load some libraries when the full path is over 260 characters.

To publish a release, change `app/VERSION`, commit, and push a tag with the same number (`v1.0.1`). GitHub Actions builds the package and uploads it.

## License

[MIT](LICENSE). Bundled third-party components keep their own licenses: see [THIRD_PARTY.md](THIRD_PARTY.md).
