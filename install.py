"""Installs Lendpaw for the current user (no administrator needed). Run by Install.bat, Uninstall.bat and the updater.

    --yes: no questions   --update: replaces the running version and opens it again   --remove: uninstalls
"""
import json, os, shutil, subprocess, sys, time, winreg
from pathlib import Path

SOURCE = Path(__file__).resolve().parent
TARGET = Path(os.environ["LOCALAPPDATA"]) / "Lendpaw"
MENU = Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs/Lendpaw.lnk"
RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
sys.path.insert(0, str(SOURCE / "app"))
import lendpaw_sdk  # noqa: E402
from lendpaw_sdk import VERSION, tr  # noqa: E402

try: lendpaw_sdk.language(json.loads((TARGET / "data/config.json").read_text(encoding="utf-8")).get("language"))
except (OSError, ValueError, AttributeError): pass


def running():
    """The PID of the installed Lendpaw, if it is open: it must still be the Python in the install folder."""
    try: pid = int((TARGET / "data/pid.txt").read_text())
    except (OSError, ValueError): return None
    query = f"(Get-Process -Id {pid} -ErrorAction SilentlyContinue).Path"
    path = subprocess.run(["powershell", "-NoProfile", "-Command", query], capture_output=True, text=True, creationflags=0x08000000).stdout.strip()
    return pid if path and Path(path).parent == TARGET / "python" else None


def close_running(wait=0):
    end = time.time() + wait
    while (pid := running()) and time.time() < end: time.sleep(.5)
    if pid:      # an update is a child of the program it replaces: /T would close this installer too
        subprocess.run(["taskkill", "/F", *([] if wait else ["/T"]), "/PID", str(pid)], capture_output=True, creationflags=0x08000000); time.sleep(1.5)


def replace():
    """Copies everything first and swaps at the end, so a failure leaves the old version working."""
    parts = ("python", "app")
    for d in parts:
        shutil.rmtree(TARGET / f"{d}.new", ignore_errors=True); shutil.rmtree(TARGET / f"{d}.old", ignore_errors=True)
        shutil.copytree(SOURCE / d, TARGET / f"{d}.new", copy_function=shutil.copyfile)
    swapped = []
    try:
        for d in parts:
            if (TARGET / d).exists(): rename(TARGET / d, TARGET / f"{d}.old")
            swapped.append(d); rename(TARGET / f"{d}.new", TARGET / d)
    except OSError:
        for d in swapped:
            if (TARGET / f"{d}.old").exists():
                shutil.rmtree(TARGET / d, ignore_errors=True); rename(TARGET / f"{d}.old", TARGET / d)
        raise
    for d in parts: shutil.rmtree(TARGET / f"{d}.old", ignore_errors=True)
    shutil.copyfile(SOURCE / "install.py", TARGET / "install.py")


def rename(a, b):
    for k in range(20):      # an antivirus can hold a file for a moment
        try: return a.rename(b)
        except OSError:
            if k == 19: raise
            time.sleep(.5)


def launch(*args):
    subprocess.Popen([str(TARGET / "python/pythonw.exe"), str(TARGET / "app/lendpaw.py"), *args], cwd=TARGET, creationflags=0x00000008, close_fds=True,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def autostart(on):
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN) as k:
        if on:
            winreg.SetValueEx(k, "Lendpaw", 0, winreg.REG_SZ, f'"{TARGET / "python/pythonw.exe"}" "{TARGET / "app/lendpaw.py"}"')
        else:
            try: winreg.DeleteValue(k, "Lendpaw")
            except FileNotFoundError: pass


def shortcut():
    script = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:LP_LNK);$s.TargetPath=$env:LP_EXE;"
              "$s.Arguments='\"'+$env:LP_APP+'\"';$s.WorkingDirectory=$env:LP_DIR;$s.Save()")
    subprocess.run(["powershell", "-NoProfile", "-Command", script], check=True, env=os.environ | {
        "LP_LNK": str(MENU), "LP_EXE": str(TARGET / "python/pythonw.exe"), "LP_APP": str(TARGET / "app/lendpaw.py"), "LP_DIR": str(TARGET)})


def yes(question, default):
    return default if "--yes" in sys.argv else input(question).strip().lower()[:1] != "n"


def install():
    print(f"\n  Lendpaw {VERSION}\n")
    close_running()
    print(tr("  Copying files...", "  Copiando archivos..."))
    replace()
    shortcut()
    autostart(yes(tr("  Start with Windows? (Y/n): ", "  ¿Que arranque solo con Windows? (S/n): "), True))
    launch()
    print(tr("\n  Done. Look for the paw next to the clock; click it to open the panel.",
             "\n  Listo. Buscá la patita al lado del reloj: con un clic se abre el panel."))


def update():
    """The shortcut and starting with Windows stay as the user left them."""
    print("Updating to", VERSION, flush=True)
    close_running(wait=30)
    try: replace()
    except BaseException: launch("--update-failed"); raise      # the old version again
    launch("--updated"); print("Done", flush=True)


def uninstall():
    if not yes(tr("  This removes Lendpaw, its connections, extensions and history. Continue? (Y/n): ",
                  "  Esto borra Lendpaw, sus conexiones, extensiones e historial. ¿Seguir? (S/n): "), True):
        return
    close_running(); autostart(False); MENU.unlink(missing_ok=True)
    shutil.rmtree(TARGET, ignore_errors=True)
    print(tr("\n  Lendpaw was removed.", "\n  Lendpaw quedó desinstalado."))


if __name__ == "__main__":
    uninstall() if "--remove" in sys.argv else update() if "--update" in sys.argv else install()
