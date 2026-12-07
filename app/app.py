"""Baixador YouTube — janela do programa.

Abre a interface numa janela própria do Windows (WebView2, o motor do Edge).
Se o servidor ainda não estiver rodando, liga ele dentro deste processo.
Se o pywebview não funcionar, abre o Edge em modo aplicativo (janela sem barra
de endereço) como alternativa.
"""
import os
import subprocess
import sys
import threading
from pathlib import Path

import socket
import time

BASE = Path(__file__).resolve().parent
HOST, PORT = "127.0.0.1", 8765
URL = f"http://{HOST}:{PORT}"
NO_WINDOW = 0x08000000 if os.name == "nt" else 0
TITLE = "Baixador YouTube"
ICON = str(BASE / "icon.ico")


def server_up():
    try:
        with socket.create_connection((HOST, PORT), timeout=0.5):
            return True
    except OSError:
        return False


def start_server_process():
    flags = (0x00000008 | 0x00000200 | NO_WINDOW) if os.name == "nt" else 0
    subprocess.Popen([sys.executable, str(BASE / "server.py"), "--no-browser"],
                     creationflags=flags, close_fds=True, cwd=str(BASE))


def wait_server(seconds):
    end = time.time() + seconds
    while time.time() < end:
        if server_up():
            return True
        time.sleep(0.25)
    return False


def ensure_server():
    """Liga o servidor (processo separado, que se atualiza e reinicia sozinho)."""
    if server_up():
        return
    start_server_process()
    if wait_server(20):
        return
    # a versão nova não ligou: volta para a anterior e tenta de novo
    try:
        sys.path.insert(0, str(BASE))
        import updater
        if updater.restore_backup():
            start_server_process()
            wait_server(20)
    except Exception as e:  # noqa: BLE001
        print("Não consegui restaurar a versão anterior:", e)


APP_ID = "Ramater.BaixadorYouTube"   # o mesmo ID gravado nos atalhos (atalhos.ps1)
SHORTCUTS_VERSION = "2"              # suba este número para recriar os atalhos numa atualização


def set_app_id():
    # Faz o Windows tratar o programa como app próprio na barra de tarefas
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
        except Exception:
            pass


def refresh_shortcuts():
    """Recria os atalhos (com ícone e ID do Baixador) quando uma atualização pede."""
    marker = BASE / "atalhos_versao"
    try:
        if marker.exists() and marker.read_text().strip() == SHORTCUTS_VERSION:
            return
        subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                        "-WindowStyle", "Hidden", "-File", str(BASE / "atalhos.ps1"), "-App", str(BASE)],
                       creationflags=NO_WINDOW, timeout=60,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        marker.write_text(SHORTCUTS_VERSION)
    except Exception:
        pass


def apply_window_icon(hwnd):
    """Põe o ícone do Baixador na janela (título e barra de tarefas) via Win32."""
    import ctypes
    user32 = ctypes.windll.user32
    user32.LoadImageW.restype = ctypes.c_void_p
    user32.SendMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_void_p]
    IMAGE_ICON, LR_LOADFROMFILE, WM_SETICON = 1, 0x10, 0x80
    big = user32.LoadImageW(None, ICON, IMAGE_ICON, 48, 48, LR_LOADFROMFILE)
    small = user32.LoadImageW(None, ICON, IMAGE_ICON, 16, 16, LR_LOADFROMFILE)
    if big:
        user32.SendMessageW(hwnd, WM_SETICON, 1, big)    # ICON_BIG
    if small:
        user32.SendMessageW(hwnd, WM_SETICON, 0, small)  # ICON_SMALL


def find_hwnd(window):
    try:
        return int(window.native.Handle.ToInt64())
    except Exception:
        pass
    try:
        import ctypes
        ctypes.windll.user32.FindWindowW.restype = ctypes.c_void_p
        return ctypes.windll.user32.FindWindowW(None, TITLE)
    except Exception:
        return None


def write_netscape_cookies(cookies, path):
    """Salva os cookies do WebView2 no formato que o yt-dlp e o gallery-dl leem."""
    from email.utils import parsedate_to_datetime
    lines = ["# Netscape HTTP Cookie File", "# Instagram session saved by Baixador", ""]
    for jar in cookies:
        for name, m in jar.items():
            domain = m["domain"] or ".instagram.com"
            if "instagram.com" not in domain:
                continue
            domain = ".instagram.com"  # vale para www. e i. também
            try:
                exp = int(parsedate_to_datetime(m["expires"]).timestamp()) if m["expires"] else 0
            except Exception:
                exp = 0
            if exp <= time.time():  # cookie de sessão: guarda por 1 ano
                exp = int(time.time()) + 365 * 86400
            lines.append("\t".join([domain, "TRUE", m["path"] or "/",
                                     "TRUE" if m["secure"] else "FALSE", str(exp), name, m.value]))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


class Api:
    """Funções que a página chama pela janela (window.pywebview.api)."""

    def __init__(self):
        self.window = None

    def choose_folder(self, current=""):
        import webview
        try:
            res = self.window.create_file_dialog(webview.FOLDER_DIALOG, directory=current or "")
        except Exception:
            return None
        if not res:
            return None
        return res[0] if isinstance(res, (list, tuple)) else res

    def connect_instagram(self):
        """Abre o login do Instagram numa janela; quando a pessoa entra, guarda a sessão."""
        import webview
        closed = {"v": False}
        login = webview.create_window("Conectar Instagram", "https://www.instagram.com/accounts/login/",
                                      width=480, height=780, resizable=True)
        login.events.closed += lambda: closed.update(v=True)
        deadline = time.time() + 600
        while time.time() < deadline and not closed["v"]:
            time.sleep(1.5)
            try:
                cookies = login.get_cookies() or []
            except Exception:
                continue
            names = {n for jar in cookies for n in jar.keys()}
            if "sessionid" in names:
                time.sleep(2)  # deixa o Instagram terminar de gravar os demais cookies
                try:
                    cookies = login.get_cookies() or cookies
                except Exception:
                    pass
                write_netscape_cookies(cookies, BASE / "cookies" / "instagram.txt")
                try:
                    login.destroy()
                except Exception:
                    pass
                return {"ok": True}
        if not closed["v"]:
            try:
                login.destroy()
            except Exception:
                pass
        return {"ok": False}


def run_webview():
    import webview

    api = Api()
    window = webview.create_window(
        TITLE, URL, width=1320, height=860, min_size=(960, 640),
        background_color="#E8E8E8", text_select=True, js_api=api,
    )
    api.window = window

    def set_icon():
        if os.name != "nt":
            return
        for _ in range(20):  # a janela pode levar um instante para existir
            hwnd = find_hwnd(window)
            if hwnd:
                try:
                    apply_window_icon(hwnd)
                except Exception:
                    pass
                return
            time.sleep(0.1)

    window.events.shown += set_icon
    webview.start(private_mode=False, storage_path=str(BASE / "webview-data"))


def run_edge_app():
    candidates = [
        Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Microsoft/Edge/Application/msedge.exe",
        Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Microsoft/Edge/Application/msedge.exe",
    ]
    edge = next((str(c) for c in candidates if c.exists()), None)
    if not edge:
        import webbrowser
        webbrowser.open(URL)
        return
    proc = subprocess.Popen([
        edge, f"--app={URL}", "--window-size=1320,860",
        f"--user-data-dir={BASE / 'edge-app-data'}", "--no-first-run",
    ])
    proc.wait()  # mantém o servidor vivo enquanto a janela estiver aberta


if __name__ == "__main__":
    set_app_id()
    if os.name == "nt":
        threading.Thread(target=refresh_shortcuts, daemon=True).start()
    ensure_server()
    try:
        run_webview()
    except Exception as e:  # noqa: BLE001
        print("pywebview indisponível, usando Edge em modo app:", e)
        run_edge_app()
