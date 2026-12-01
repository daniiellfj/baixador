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


def set_app_id():
    # Faz o Windows tratar o programa como app próprio na barra de tarefas
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Ramater.BaixadorYouTube")
        except Exception:
            pass


def run_webview():
    import webview

    window = webview.create_window(
        TITLE, URL, width=1320, height=860, min_size=(960, 640),
        background_color="#E8E8E8", text_select=True,
    )

    def set_icon():
        try:  # ícone da janela/barra de tarefas no Windows (WinForms)
            from System import Action
            from System.Drawing import Icon
            form = window.native
            form.Invoke(Action(lambda: setattr(form, "Icon", Icon(ICON))))
        except Exception:
            pass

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
    ensure_server()
    try:
        run_webview()
    except Exception as e:  # noqa: BLE001
        print("pywebview indisponível, usando Edge em modo app:", e)
        run_edge_app()
