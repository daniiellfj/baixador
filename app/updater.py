"""Atualização automática do Baixador.

Lê o update.json publicado no GitHub. Se a versão de lá for mais nova que a
local, baixa os arquivos do app, confere o SHA-256 de cada um, guarda uma
cópia de segurança da versão atual, troca os arquivos e reinicia o servidor.
"""
import hashlib
import json
import os
import shutil
import ssl
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

BASE = Path(__file__).resolve().parent
BACKUP = BASE / "backup"
NO_WINDOW = 0x08000000 if os.name == "nt" else 0

STATE = {"state": "idle", "latest": None, "error": None, "checked": None}
_lock = threading.Lock()


def local_meta():
    try:
        return json.loads((BASE / "version.json").read_text(encoding="utf-8"))
    except Exception:
        return {"version": "0.0.0"}


VERSION = local_meta().get("version", "0.0.0")


def vtuple(v):
    try:
        return tuple(int(x) for x in str(v).split("."))
    except ValueError:
        return (0,)


def _ctx():
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


def _get(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": "Baixador-Updater",
                                               "Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=timeout, context=_ctx()) as r:
        return r.read()


def _set(**kw):
    with _lock:
        STATE.update(kw)


def check_and_update(is_busy, restart):
    """is_busy(): há downloads rodando?  restart(): reinicia o servidor."""
    with _lock:
        if STATE["state"] in ("checking", "downloading", "installing", "restarting"):
            return
        STATE.update(state="checking", error=None)
    meta = local_meta()
    base_url = meta.get("update_url")
    if not base_url:
        _set(state="idle")
        return
    try:
        manifest = json.loads(_get(f"{base_url}update.json?t={int(time.time())}", 15))
        latest = manifest.get("version", "0.0.0")
        _set(latest=latest, checked=time.time())
        skip = (BASE / "skip_version").read_text().strip() if (BASE / "skip_version").exists() else ""
        if vtuple(latest) <= vtuple(meta.get("version")) or latest == skip:
            _set(state="uptodate")
            return

        print(time.strftime("%Y-%m-%d %H:%M"), f"Atualizando {meta.get('version')} -> {latest}")
        _set(state="downloading")
        files = {}
        for f in manifest.get("files", []):
            rel = f["path"]
            if ".." in rel or rel.startswith(("/", "\\")):
                raise RuntimeError(f"Caminho inválido no update.json: {rel}")
            data = _get(base_url + manifest.get("dir", "app/") + rel + f"?v={latest}")
            if hashlib.sha256(data).hexdigest() != f["sha256"]:
                raise RuntimeError(f"Arquivo corrompido: {rel}")
            files[rel] = data

        _set(state="installing")
        pkgs = manifest.get("pip") or []
        if pkgs:
            subprocess.run([sys.executable, "-m", "pip", "install", "--upgrade", "--quiet",
                            "--disable-pip-version-check", *pkgs],
                           creationflags=NO_WINDOW, timeout=600,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        # cópia de segurança da versão atual (o app.py volta para ela se a nova não ligar)
        if BACKUP.exists():
            shutil.rmtree(BACKUP, ignore_errors=True)
        BACKUP.mkdir()
        for rel in files:
            if (BASE / rel).exists():
                (BACKUP / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(BASE / rel, BACKUP / rel)

        # version.json por último: se algo falhar antes, a versão antiga continua valendo
        for rel in sorted(files, key=lambda r: r == "version.json"):
            dest = BASE / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            tmp = dest.with_name(dest.name + ".novo")
            tmp.write_bytes(files[rel])
            os.replace(tmp, dest)

        _set(state="restarting")
        while is_busy():  # não interrompe downloads em andamento
            time.sleep(2)
        print(time.strftime("%Y-%m-%d %H:%M"), f"Versão {latest} instalada, reiniciando")
        restart()
    except Exception as e:  # noqa: BLE001
        print("Falha na atualização:", e)
        _set(state="error", error=str(e)[:300])


def restore_backup():
    """Volta para a versão anterior (usado quando a nova não liga)."""
    if not BACKUP.exists():
        return False
    bad = local_meta().get("version")
    if bad:  # não tenta instalar de novo a versão que falhou
        (BASE / "skip_version").write_text(bad)
    for p in BACKUP.rglob("*"):
        if p.is_file():
            dest = BASE / p.relative_to(BACKUP)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, dest)
    shutil.rmtree(BACKUP, ignore_errors=True)
    return True
