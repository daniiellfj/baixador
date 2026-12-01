"""Gera o update.json de uma versão nova.

Uso:  python publicar_versao.py 1.1.0
Depois faça commit e push de tudo para o GitHub: os Baixadores instalados
encontram a versão nova na próxima vez que abrirem (ou em até 6 horas).
"""
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
APP = ROOT / "app"
FILES = ["server.py", "updater.py", "app.py", "index.html", "icon.ico",
         "atalhos.ps1", "Desinstalar.bat", "version.json"]
PIP = ["yt-dlp", "gallery-dl", "imageio-ffmpeg", "pywebview", "pillow"]

if len(sys.argv) != 2:
    sys.exit("Uso: python publicar_versao.py 1.1.0")
version = sys.argv[1]
meta = json.loads((APP / "version.json").read_text(encoding="utf-8"))
meta["version"] = version
(APP / "version.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

manifest = {
    "version": version,
    "dir": "app/",
    "pip": PIP,
    "files": [{"path": f, "sha256": hashlib.sha256((APP / f).read_bytes()).hexdigest()} for f in FILES],
}
(ROOT / "update.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
print(f"update.json pronto para a versão {version} ({len(FILES)} arquivos)")
