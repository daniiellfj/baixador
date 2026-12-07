"""Baixador YouTube — servidor local (yt-dlp + ffmpeg).

Roda só no seu computador (127.0.0.1). Liga sozinho com o Windows.
"""
import json
import re
import socket
import ssl
import urllib.request
import subprocess
import os
import sys
import threading
import time
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote

BASE = Path(__file__).resolve().parent

# Sem console (pythonw): manda as mensagens para um log
if sys.stdout is None or sys.stderr is None:
    _log = open(BASE / "log.txt", "a", encoding="utf-8", buffering=1)
    sys.stdout = sys.stderr = _log

try:
    import yt_dlp
except ImportError:
    print("yt-dlp não instalado. Rode o Instalar.bat de novo.")
    sys.exit(1)

import updater

try:
    import imageio_ffmpeg
    FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
except Exception:
    FFMPEG = None  # usa o ffmpeg do sistema, se houver

HOST, PORT = "127.0.0.1", 8765
CONFIG = BASE / "config.json"
COOKIES_DIR = BASE / "cookies"
IG_COOKIES = COOKIES_DIR / "instagram.txt"
DEFAULT_OUT = Path.home() / "Downloads" / "Baixador YouTube"


def load_config():
    try:
        return json.loads(CONFIG.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_config(**kw):
    cfg = load_config()
    cfg.update(kw)
    CONFIG.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")


OUT_DIR = Path(load_config().get("out_dir") or DEFAULT_OUT)
try:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
except OSError:
    OUT_DIR = DEFAULT_OUT
    OUT_DIR.mkdir(parents=True, exist_ok=True)


def is_instagram(url):
    return bool(re.search(r"instagram\.com|instagr\.am", url or "", re.I))


def ig_cookies_for(url):
    """Arquivo de sessão do Instagram (criado por "Conectar Instagram"), se houver."""
    if is_instagram(url) and IG_COOKIES.exists() and IG_COOKIES.stat().st_size > 0:
        return str(IG_COOKIES)
    return None

JOBS = {}
LOCK = threading.Lock()


def base_opts(url=None):
    o = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "windowsfilenames": True,
        "outtmpl": str(OUT_DIR / "%(title).150B [%(id)s].%(ext)s"),
    }
    if FFMPEG:
        o["ffmpeg_location"] = FFMPEG
    if ig_cookies_for(url):
        o["cookiefile"] = ig_cookies_for(url)
    return o


def video_info(url):
    with yt_dlp.YoutubeDL({**base_opts(url), "skip_download": True}) as ydl:
        info = ydl.extract_info(url, download=False)
    if info.get("_type") == "playlist" and info.get("entries"):
        info = next(e for e in info["entries"] if e)
    # qualidade = lado menor (um vertical 1080x1920 é "1080p")
    heights = sorted({min(f["height"], f.get("width") or f["height"]) for f in info.get("formats", [])
                      if f.get("height") and f.get("vcodec") not in (None, "none")}, reverse=True)
    return {
        "platform": PLATFORM_NAMES.get((info.get("extractor_key") or "").lower().split(":")[0],
                                       info.get("extractor_key")),
        "id": info.get("id"),
        "url": info.get("webpage_url") or url,
        "title": info.get("title"),
        "uploader": info.get("uploader") or info.get("channel"),
        "duration": info.get("duration"),
        "thumbnail": info.get("thumbnail"),
        "heights": [h for h in heights if h >= 144],
    }


IMG_EXT = {"jpg", "jpeg", "png", "webp", "gif", "heic", "avif"}
NO_WINDOW = 0x08000000 if os.name == "nt" else 0


def gallery_info(url):
    """Lista as imagens de um post com o gallery-dl (sem baixar)."""
    cmd = [sys.executable, "-m", "gallery_dl", "-J", "--range", "1-60"]
    if ig_cookies_for(url):
        cmd += ["--cookies", ig_cookies_for(url)]
    p = subprocess.run(cmd + [url],
                       capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=90, creationflags=NO_WINDOW)
    try:
        msgs = json.loads(p.stdout or "[]")
    except ValueError:
        msgs = []
    images, meta, errors = [], {}, []
    for m in msgs:
        # erros do gallery-dl vêm dentro do JSON: [-1, {"error": ..., "message": ...}]
        if isinstance(m, list) and len(m) >= 2 and m[0] == -1 and isinstance(m[1], dict):
            errors.append(f"{m[1].get('error', 'Erro')}: {m[1].get('message', '')}")
            continue
        if isinstance(m, list) and len(m) >= 3 and m[0] == 3:
            u, md = m[1], m[2] if isinstance(m[2], dict) else {}
            ext = (md.get("extension") or u.split("?")[0].rsplit(".", 1)[-1]).lower()
            if ext in IMG_EXT:
                images.append({"url": u, "ext": "jpg" if ext == "jpeg" else ext,
                               "w": md.get("width"), "h": md.get("height")})
                meta = meta or md
    if not images:
        if errors:
            raise RuntimeError(errors[-1])
        err = (p.stderr or "").strip().splitlines()
        if err:
            raise RuntimeError(err[-1])
        if is_instagram(url) and not ig_cookies_for(url):
            # o Instagram costuma devolver vazio para quem não está logado
            raise RuntimeError("login required: Instagram returned no media")
        raise RuntimeError("Nenhuma imagem encontrada nesse link.")
    title = (meta.get("title") or meta.get("description") or meta.get("caption")
             or meta.get("desc") or "")
    title = re.sub(r"\s+", " ", str(title)).strip()[:120]
    owner = meta.get("username") or meta.get("fullname") or meta.get("author")
    if isinstance(owner, dict):
        owner = owner.get("username") or owner.get("name")
    cat = meta.get("category") or ""
    pid = str(meta.get("post_shortcode") or meta.get("shortcode") or meta.get("post_id")
              or meta.get("id") or "")
    return {
        "platform": PLATFORM_NAMES.get(cat, cat.title() or None),
        "id": pid, "url": url,
        "title": title or f"Imagens {PLATFORM_NAMES.get(cat, '')}".strip(),
        "uploader": owner, "duration": None,
        "thumbnail": images[0]["url"], "heights": [], "has_video": False,
        "images": images,
    }


def get_info(url):
    is_youtube = bool(re.search(r"(youtube\.com|youtu\.be)", url, re.I))
    gal = {}
    gal_thread = None
    if not is_youtube:  # fotos e carrosséis: lista em paralelo com o gallery-dl
        def run_gallery():
            try:
                gal["info"] = gallery_info(url)
            except Exception as e:  # noqa: BLE001
                gal["error"] = e
        gal_thread = threading.Thread(target=run_gallery, daemon=True)
        gal_thread.start()

    video, verr = None, None
    try:
        video = video_info(url)
        if not video["heights"]:
            video = None
    except Exception as e:  # noqa: BLE001
        verr = e
    if gal_thread:
        gal_thread.join(timeout=95)

    images = (gal.get("info") or {}).get("images") or []
    if video:
        video["has_video"] = True
        if not images and video.get("thumbnail"):
            images = [{"url": video["thumbnail"], "ext": "jpg", "cover": True}]
        video["images"] = images
        return video
    if gal.get("info"):
        return gal["info"]
    gerr = gal.get("error")
    if is_instagram(url):
        raw = " ".join(str(e) for e in (gerr, verr) if e).lower()
        if any(k in raw for k in ("login", "401", "403", "auth", "redirect", "cookie", "rate", "checkpoint")):
            raise InstagramLogin("connected" if ig_cookies_for(url) else "needs_login")
    # sem vídeo: o erro do gallery-dl (fotos) explica melhor que o do yt-dlp
    raise (gerr if gerr and not is_youtube else None) or verr or gerr or RuntimeError("Nada para baixar nesse link.")


class InstagramLogin(Exception):
    pass


PLATFORM_NAMES = {"youtube": "YouTube", "tiktok": "TikTok", "instagram": "Instagram",
                  "pinterest": "Pinterest"}


def friendly_error(e):
    msg = str(e).replace("\x1b[0;31mERROR:\x1b[0m ", "").replace("ERROR: ", "")
    low = msg.lower()
    if "unsupported url" in low:
        return "Esse link não é de uma plataforma suportada (YouTube, TikTok, Instagram ou Pinterest)."
    if "login" in low or "cookies" in low or "rate-limit" in low or "rate limit" in low:
        return ("A plataforma pediu login para esse conteúdo. O Baixador só pega posts públicos "
                "que abrem sem login. Se o post for público, tente de novo em alguns minutos.")
    if "private" in low:
        return "Esse conteúdo é privado."
    if "http error 403" in low or "forbidden" in low:
        return "A plataforma recusou o download (link expirado). Busque o link de novo e baixe."
    if "no video formats" in low or "no video could be found" in low or "there is no video" in low:
        return "Não encontrei vídeo nem imagem nesse link."
    if "unavailable" in low or "not available" in low:
        return "Esse conteúdo não está disponível (removido, privado ou bloqueado na região)."
    return msg[:400]


def video_sort(height, h264):
    sort = []
    if h264:
        sort.append("vcodec:h264")
    if height:
        sort.append(f"res:{height}")  # res = lado menor; funciona para vertical
    if h264:
        sort.append("acodec:aac")
    return sort


REFERERS = {"tiktok": "https://www.tiktok.com/", "pinterest": "https://www.pinterest.com/",
            "pinimg": "https://www.pinterest.com/", "instagram": "https://www.instagram.com/",
            "cdninstagram": "https://www.instagram.com/", "fbcdn": "https://www.instagram.com/"}
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")


def ssl_ctx():
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


def safe_name(text, limit=80):
    text = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", str(text or "")).strip().rstrip(".")
    return re.sub(r"\s+", " ", text)[:limit] or "imagem"


def run_image_job(job_id, req):
    job = JOBS[job_id]
    imgs = req.get("images") or []
    base = safe_name(req.get("title"))
    if req.get("id"):
        base += f" [{safe_name(req['id'], 40)}]"
    target = OUT_DIR / base if len(imgs) > 1 else OUT_DIR
    target.mkdir(parents=True, exist_ok=True)
    ctx, saved = ssl_ctx(), []
    try:
        for n, img in enumerate(imgs, 1):
            with LOCK:
                job["stage"] = f"Baixando {n} de {len(imgs)}"
                job["progress"] = round((n - 1) / len(imgs) * 100, 1)
            url = img["url"] if isinstance(img, dict) else img
            ext = (img.get("ext") if isinstance(img, dict) else None) or "jpg"
            headers = {"User-Agent": UA}
            for key, ref in REFERERS.items():
                if key in url:
                    headers["Referer"] = ref
                    break
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers),
                                        timeout=60, context=ctx) as resp:
                data = resp.read()
                ctype = resp.headers.get("Content-Type", "")
            if "webp" in ctype or ext == "webp":
                ext = "webp"
            name = f"{n:02d}.{ext}" if len(imgs) > 1 else f"{base}.{ext}"
            path = target / name
            path.write_bytes(data)
            if ext == "webp" and req.get("to_jpg", True):  # WEBP -> JPG (abre em qualquer programa)
                try:
                    from PIL import Image
                    with Image.open(path) as im:
                        im.convert("RGB").save(path.with_suffix(".jpg"), quality=95)
                    path.unlink()
                    path = path.with_suffix(".jpg")
                except Exception:
                    pass
            saved.append(path)
        final = str(target) if len(imgs) > 1 else str(saved[0])
        with LOCK:
            job.update(status="done", stage="Pronto", progress=100, file=final,
                       filename=Path(final).name,
                       size=sum(p.stat().st_size for p in saved if p.exists()))
    except Exception as e:  # noqa: BLE001
        with LOCK:
            job.update(status="error", stage="Erro",
                       error=f"Parou na imagem {len(saved) + 1}: {friendly_error(e)}")


def run_job(job_id, req):
    if req["kind"] == "img":
        return run_image_job(job_id, req)
    job = JOBS[job_id]

    def hook(d):
        if d["status"] == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            done = d.get("downloaded_bytes") or 0
            with LOCK:
                job["stage"] = "Baixando"
                # vídeo+áudio baixam em duas partes; o progresso segue a parte atual
                job["progress"] = round(done / total * 100, 1) if total else job["progress"]
                job["speed"] = d.get("_speed_str", "").strip()
                job["eta"] = d.get("_eta_str", "").strip()
        elif d["status"] == "finished":
            with LOCK:
                job["stage"] = "Convertendo" if req["kind"] == "mp3" else "Juntando áudio e vídeo"
                job["progress"] = 100

    opts = base_opts(req["url"])
    opts["progress_hooks"] = [hook]
    if req["kind"] == "mp3":
        opts["format"] = "bestaudio/best"
        opts["postprocessors"] = [{
            "key": "FFmpegExtractAudio",
            "preferredcodec": "mp3",
            "preferredquality": str(req.get("bitrate") or 320),
        }]
    else:
        opts["format"] = "bv*+ba/b"
        opts["format_sort"] = video_sort(req.get("height"), req.get("h264", True))
        opts["merge_output_format"] = "mp4"

    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(req["url"], download=True)
            path = None
            for d in info.get("requested_downloads") or []:
                path = d.get("filepath") or path
            if not path:
                path = ydl.prepare_filename(info)
            if req["kind"] == "mp3":
                path = str(Path(path).with_suffix(".mp3"))
        with LOCK:
            job.update(status="done", stage="Pronto", progress=100,
                       file=path, filename=Path(path).name,
                       size=os.path.getsize(path) if os.path.exists(path) else None)
    except Exception as e:  # noqa: BLE001
        with LOCK:
            job.update(status="error", stage="Erro", error=friendly_error(e))


def public(job):
    return {k: v for k, v in job.items() if k != "file"}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send_json(self, data, code=200):
        body = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def read_json(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}")

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            body = (BASE / "index.html").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif self.path == "/api/jobs":
            with LOCK:
                self.send_json({"jobs": [public(j) for j in JOBS.values()],
                                "folder": str(OUT_DIR), "version": updater.VERSION,
                                "instagram": bool(IG_COOKIES.exists()),
                                "update": dict(updater.STATE)})
        elif self.path.startswith("/api/file/"):
            job = JOBS.get(self.path.rsplit("/", 1)[-1])
            if not job or job.get("status") != "done" or not os.path.exists(job["file"]):
                return self.send_json({"error": "Arquivo não encontrado"}, 404)
            size = os.path.getsize(job["file"])
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(size))
            self.send_header("Content-Disposition",
                             f"attachment; filename*=UTF-8''{quote(job['filename'])}")
            self.end_headers()
            with open(job["file"], "rb") as f:
                while chunk := f.read(1 << 20):
                    self.wfile.write(chunk)
        else:
            self.send_json({"error": "não encontrado"}, 404)

    def do_POST(self):
        try:
            data = self.read_json()
        except Exception:
            return self.send_json({"error": "Pedido inválido"}, 400)

        if self.path == "/api/check-update":
            start_update_check()
            return self.send_json({"ok": True, "version": updater.VERSION})

        if self.path == "/api/set-folder":
            global OUT_DIR
            path = (data.get("path") or "").strip()
            if not path:
                return self.send_json({"error": "Pasta inválida"}, 400)
            try:
                Path(path).mkdir(parents=True, exist_ok=True)
                test = Path(path) / ".baixador-teste"
                test.write_text("ok")
                test.unlink()
            except OSError:
                return self.send_json({"error": "Não consigo salvar nessa pasta. Escolha outra."}, 400)
            OUT_DIR = Path(path)
            save_config(out_dir=str(OUT_DIR))
            return self.send_json({"ok": True, "folder": str(OUT_DIR)})

        if self.path == "/api/instagram-disconnect":
            try:
                IG_COOKIES.unlink()
            except OSError:
                pass
            return self.send_json({"ok": True})

        if self.path == "/api/info":
            url = (data.get("url") or "").strip()
            if not url:
                return self.send_json({"error": "Cole um link de vídeo."}, 400)
            try:
                self.send_json(get_info(url))
            except InstagramLogin as e:
                if str(e) == "needs_login":
                    msg = ("O Instagram só mostra as fotos para quem está logado. "
                           "Clique em Conectar Instagram e entre na sua conta (uma vez só).")
                else:
                    msg = ("O Instagram recusou mesmo com a conta conectada. A sessão pode ter "
                           "expirado: conecte de novo. Se o post for de perfil privado, não dá para baixar.")
                self.send_json({"error": msg, "code": "instagram_login"}, 400)
            except Exception as e:  # noqa: BLE001
                self.send_json({"error": "Não consegui ler esse link. " + friendly_error(e)}, 400)

        elif self.path == "/api/download":
            if not data.get("url") or data.get("kind") not in ("mp4", "mp3", "img"):
                return self.send_json({"error": "Pedido inválido"}, 400)
            job_id = uuid.uuid4().hex[:10]
            with LOCK:
                JOBS[job_id] = {
                    "id": job_id, "kind": data["kind"], "title": data.get("title") or data["url"],
                    "thumbnail": data.get("thumbnail"),
                    "quality": (f"{data.get('bitrate', 320)} kbps" if data["kind"] == "mp3"
                                else (f"{len(data.get('images') or [])} "
                                      f"{'imagens' if len(data.get('images') or []) != 1 else 'imagem'}")
                                if data["kind"] == "img"
                                else (f"{data['height']}p" if data.get("height") else "Melhor")),
                    "status": "running", "stage": "Na fila", "progress": 0,
                    "speed": "", "eta": "", "created": time.time(),
                }
            threading.Thread(target=run_job, args=(job_id, data), daemon=True).start()
            self.send_json({"id": job_id})

        elif self.path == "/api/open-file":
            job = JOBS.get(data.get("id") or "")
            if not job or not job.get("file") or not os.path.exists(job["file"]):
                return self.send_json({"error": "Arquivo não encontrado"}, 404)
            if os.name == "nt":
                os.startfile(job["file"])  # type: ignore[attr-defined]
            else:
                subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", job["file"]])
            self.send_json({"ok": True})

        elif self.path == "/api/open-folder":
            target = OUT_DIR
            job = JOBS.get(data.get("id") or "")
            if job and job.get("file") and os.path.exists(job["file"]) and os.name == "nt":
                subprocess.Popen(["explorer", "/select,", job["file"]])
                return self.send_json({"ok": True})
            if os.name == "nt":
                os.startfile(target)  # type: ignore[attr-defined]
            else:
                subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(target)])
            self.send_json({"ok": True})
        else:
            self.send_json({"error": "não encontrado"}, 404)


def already_running():
    try:
        with socket.create_connection((HOST, PORT), timeout=0.5):
            return True
    except OSError:
        return False


def update_ytdlp():
    """Atualiza o yt-dlp em segundo plano; vale a partir da próxima vez que o servidor ligar."""
    try:
        flags = 0x08000000 if os.name == "nt" else 0  # CREATE_NO_WINDOW
        subprocess.run([sys.executable, "-m", "pip", "install", "--upgrade", "--quiet",
                        "--disable-pip-version-check", "yt-dlp", "gallery-dl"],
                       creationflags=flags, timeout=300,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        print(time.strftime("%Y-%m-%d %H:%M"), "yt-dlp e gallery-dl verificados/atualizados")
    except Exception as e:  # noqa: BLE001
        print("Falha ao atualizar yt-dlp:", e)


def is_busy():
    with LOCK:
        return any(j["status"] == "running" for j in JOBS.values())


SERVER = None


def restart():
    """Liga um servidor novo (com os arquivos atualizados) e encerra este."""
    flags = 0
    if os.name == "nt":
        flags = 0x00000008 | 0x00000200 | 0x08000000  # DETACHED | NEW_GROUP | NO_WINDOW
    subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--no-browser", "--wait-port"],
                     creationflags=flags, close_fds=True, cwd=str(BASE))
    if SERVER:
        threading.Thread(target=SERVER.shutdown, daemon=True).start()
    threading.Timer(0.5, lambda: os._exit(0)).start()


def start_update_check():
    threading.Thread(target=updater.check_and_update, args=(is_busy, restart), daemon=True).start()


def update_loop():
    while True:
        start_update_check()
        time.sleep(6 * 3600)  # confere de novo a cada 6 horas


class Server(ThreadingHTTPServer):
    # No Windows, SO_REUSEADDR deixaria dois servidores na mesma porta
    allow_reuse_address = os.name != "nt"


if __name__ == "__main__":
    url = f"http://{HOST}:{PORT}"
    open_browser = "--no-browser" not in sys.argv
    if "--wait-port" in sys.argv:  # reinício após atualização: espera a porta liberar
        srv = None
        for _ in range(60):
            try:
                srv = Server((HOST, PORT), Handler)
                break
            except OSError:
                time.sleep(0.5)
        if srv is None:
            sys.exit(1)
    else:
        if already_running():
            if open_browser:
                webbrowser.open(url)
            sys.exit(0)
        srv = Server((HOST, PORT), Handler)
    SERVER = srv
    threading.Thread(target=update_ytdlp, daemon=True).start()
    threading.Thread(target=update_loop, daemon=True).start()
    print(f"Baixador YouTube rodando em {url}")
    print(f"Arquivos salvos em: {OUT_DIR}")
    print("Feche esta janela para encerrar.")
    if open_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
