<img src="app/panel/logo.svg" width="96" alt="">

# Lendpaw

**Your websites, borrowing a paw from your PC.**

Lendpaw is a small Windows tray app that lets *your own* websites use the computer you already have at home. A cheap server can hand over the heavy or awkward work, such as upscaling an image on a real graphics card, and get the result back. When the PC is off, the website simply waits or does it some other way.

*The name comes from "lend a paw", as in "lend a hand".*

- **One app, many websites.** Each website is a connection you can turn on, turn off or remove on its own.
- **No open ports.** The app only connects outwards, over HTTPS. Nothing to set up on the router.
- **Stays out of the way.** It runs at low priority, and graphics card work stops by itself when you open a game.
- **You see everything.** A list shows every connection with its status, website, IP address, version, uptime and usage. Click one for its full page: daily chart, history, data sent and received.
- **Extensions.** Lendpaw does nothing by itself. Each ability is a `.paw` file you load from the panel, and [making one](docs/EXTENSIONS.md) takes two small files.

The interface is in English, with Spanish available at the top of the panel.

## Install

You need Windows 10 or 11 (64-bit). Python is included.

1. Download `Lendpaw-X.Y.Z.zip` from [Releases](../../releases/latest).
2. Right click it, **Extract all**, to a short path such as `C:\Lendpaw-setup`.
3. Open `Install.bat`. It installs for your user only and does not need administrator rights.
4. Click the paw next to the clock to open the panel, and drop a `.paw` file anywhere in the window. If the file brings its website and key, that is all; if not, Lendpaw asks for them once.

The app is not code-signed, so Windows may show an "unknown publisher" warning. You can also [build it yourself](#build-from-source).

**Update:** Lendpaw asks GitHub for new versions twice a day. When there is one, it shows what changed and you choose to update or be reminded the next day. Click the version number in the panel to look right away. Connections, extensions and history are kept. Running `Install.bat` from a newer version also works.
**Remove:** run `Uninstall.bat`. It also deletes connections, extensions and history.

## Extensions

An **extension** is a program that knows how to do one kind of job, packed in a `.paw` file. Each one works for a website, which hands out the jobs: the **connection** is that website's address and key. The website can put them inside the `.paw`, so the user only drops the file. The same extension can also work for several websites.

| To… | Read |
|---|---|
| Make an extension and pack it as `.paw` | [docs/EXTENSIONS.md](docs/EXTENSIONS.md) |
| Make your website give work to the PC | [docs/PROTOCOL.md](docs/PROTOCOL.md) |
| See both halves working | [examples/](examples): a text counter and its website |

**Extensions update themselves** when their author has set where from: their own website or a GitHub repository. Lendpaw looks every 6 hours, waits until the extension is not working, and goes back to the previous version if the new one does not load. You can turn it off on each extension's page. Those with no source are updated by dropping the newer `.paw`.

The IP address in the list is the one the PC really connected to. If the website is behind a service such as Cloudflare, it is that service's address, not the server's.

## Security

- **An extension is a program with your user's permissions.** Lendpaw checks that the file is well formed, not that it is harmless. Load only extensions from people you trust.
- **An extension that updates itself can receive new code from its source.** It must be the website written in the extension, over HTTPS and with your key, or the GitHub repository written in it. Before installing, Lendpaw tells you which one it is.
- **A `.paw` that brings its key is a secret.** Do not publish or share it.
- **A website you connect can give this PC work.** It can only ask for what its extension does, but connect only websites you control or trust.
- Keys are stored as plain text in `%LOCALAPPDATA%\Lendpaw\data\config.json`, readable by your Windows user. Use a different key for each website.
- Addresses must be `https://`, except on this same PC.
- Updates of Lendpaw itself come from this repository's releases over HTTPS and are checked against the published SHA-256. Nothing is installed without your click.
- The panel listens on `127.0.0.1` only, and needs a random token that changes every time the app starts.

To report a vulnerability, use **Report a vulnerability** in the repository's Security tab.

## Files

Everything is in `%LOCALAPPDATA%\Lendpaw`. The `data` folder has the connections (`config.json`), the extensions (`extensions`), the history (`usage.db`) and the log (`log.txt`).

## Build from source

You need Python 3.12. Then, in PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File build.ps1
```

The package is left in `dist/`. Keep the repository in a short path: Windows fails to load some libraries when the full path is over 260 characters.

To publish a release, change `app/VERSION`, add its section to `CHANGELOG.md` (the app shows it to users), commit, and push a tag with the same number (`v2.0.1`). GitHub Actions builds the package and uploads it.

## License

[MIT](LICENSE). Bundled third-party components keep their own licenses: see [THIRD_PARTY.md](THIRD_PARTY.md).
