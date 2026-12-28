"""Installs Lendpaw for the current user (no administrator needed). Run by Install.bat and Uninstall.bat."""
import os, shutil, subprocess, sys, time, winreg
from pathlib import Path

SOURCE = Path(__file__).resolve().parent
TARGET = Path(os.environ["LOCALAPPDATA"]) / "Lendpaw"
MENU = Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs/Lendpaw.lnk"
RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
sys.path.insert(0, str(SOURCE / "app"))
from lendpaw_sdk import VERSION, tr  # noqa: E402


def close_running():
    """Closes only our own process: the PID must still be the Python in the install folder."""
    try: pid = int((TARGET / "data/pid.txt").read_text())
    except (OSError, ValueError): return
    query = f"(Get-Process -Id {pid} -ErrorAction SilentlyContinue).Path"
    path = subprocess.run(["powershell", "-NoProfile", "-Command", query], capture_output=True, text=True).stdout.strip()
    if path and Path(path).parent == TARGET / "python":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], capture_output=True); time.sleep(1.5)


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
    for d in ("python", "app"):      # data/ (connections, extensions and history) is kept
        shutil.rmtree(TARGET / d, ignore_errors=True)
        shutil.copytree(SOURCE / d, TARGET / d, copy_function=shutil.copyfile, dirs_exist_ok=True)
    shutil.copyfile(SOURCE / "install.py", TARGET / "install.py")
    shortcut()
    autostart(yes(tr("  Start with Windows? (Y/n): ", "  ¿Que arranque solo con Windows? (S/n): "), True))
    subprocess.Popen([str(TARGET / "python/pythonw.exe"), str(TARGET / "app/lendpaw.py")], cwd=TARGET, creationflags=0x00000008, close_fds=True)
    print(tr("\n  Done. Look for the paw next to the clock; click it to open the panel.",
             "\n  Listo. Buscá la patita al lado del reloj: con un clic se abre el panel."))


def uninstall():
    if not yes(tr("  This removes Lendpaw, its connections, extensions and history. Continue? (Y/n): ",
                  "  Esto borra Lendpaw, sus conexiones, extensiones e historial. ¿Seguir? (S/n): "), True):
        return
    close_running(); autostart(False); MENU.unlink(missing_ok=True)
    shutil.rmtree(TARGET, ignore_errors=True)
    print(tr("\n  Lendpaw was removed.", "\n  Lendpaw quedó desinstalado."))


if __name__ == "__main__":
    uninstall() if "--remove" in sys.argv else install()
