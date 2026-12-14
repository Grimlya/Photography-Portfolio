"""
Grimlya Photography — сайт-портфолио на Flask.

Скорость:
  • Все фото один раз пережимаются в static/images/_opt/ — WebP и JPEG нескольких ширин, без метаданных
    (в т.ч. без GPS), без увеличения маленьких фото. Готовые файлы повторно не делаются.
  • Список фото и их размеры читаются один раз при старте, а не на каждый запрос.
  • Браузер и Cloudflare кэшируют статику на год; при замене файла меняется ?v=..., кэш сбрасывается сам.
"""
import io
import json
import os
import re
import secrets
import sys
import threading
import time
import urllib.parse
import urllib.request
import zipfile
from collections import defaultdict, deque
from pathlib import Path

from flask import (Flask, Response, abort, redirect, render_template, request, send_from_directory,
                   session, url_for)
from PIL import Image, ImageOps
from werkzeug.security import check_password_hash

BASE = Path(__file__).resolve().parent
STATIC = BASE / "static"
IMAGES = STATIC / "images"
OPT = IMAGES / "_opt"                      # сюда кладутся пережатые копии

WIDTHS = (400, 800, 1200, 1600, 2400)      # ширины для srcset
FULL = 2400                                # ширина для просмотра на весь экран
OLD_SUFFIXES = ("_100w", "_300w", "_500w", "_750w", "_1000w", "_1500w", "_2500w")  # старые копии — пропускаем
EXTS = (".jpg", ".jpeg", ".png")

GALLERIES = {
    "automotive": ("Automotive", "images/automotive/photo"),
    "events": ("Events", "images/events/photo"),
    "realstate": ("Real Estate", "images/realstate/photo"),
}
SINGLE = ["images/main", "images/portfolio", "images/contact/photo"]

def _load_env(path: Path):
    """Мини-загрузчик .env для запуска без Docker (в Docker переменные даёт docker-compose)."""
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            k, _, v = line.partition("=")
            if k.strip() and not k.startswith("#") and k.strip() not in os.environ:
                os.environ[k.strip()] = v.strip().strip('"')


_load_env(BASE / ".env")

SITE_URL = os.getenv("SITE_URL", "https://grimlya.org").rstrip("/")
TG_TOKEN = os.getenv("TG_BOT_TOKEN", "")          # бот, который пришлёт сообщение с сайта
TG_CHAT = os.getenv("TG_CHAT_ID", "")             # куда (твой chat id)
CF_ANALYTICS = os.getenv("CF_ANALYTICS_TOKEN", "")
CLIENTS = Path(os.getenv("CLIENTS_DIR", BASE / "clients"))   # закрытые галереи (вне static!)
CONTENT = BASE / "content.json"

app = Flask(__name__)
app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 60 * 60 * 24 * 365   # год: адреса версионированы (?v=)
app.secret_key = os.getenv("SECRET_KEY") or secrets.token_hex(32)
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
                  SESSION_COOKIE_SECURE=SITE_URL.startswith("https"),
                  MAX_CONTENT_LENGTH=64 * 1024)


# ---------------------------------------------------------------------------
# Пережатие фото
# ---------------------------------------------------------------------------

def _sources(folder: Path):
    if not folder.is_dir():
        return []
    return sorted(p for p in folder.iterdir()
                  if p.suffix.lower() in EXTS and not p.stem.endswith(OLD_SUFFIXES))


def _optimize(src: Path) -> dict:
    """Сделать WebP/JPEG всех ширин для одного фото (то, что уже есть и новее оригинала, не трогаем)."""
    rel = src.relative_to(IMAGES)
    out_dir = OPT / rel.parent
    out_dir.mkdir(parents=True, exist_ok=True)
    mtime = int(src.stat().st_mtime)

    def out(w, ext):
        return out_dir / f"{src.stem}_{w}.{ext}"

    with Image.open(src) as im:
        im = ImageOps.exif_transpose(im)              # учесть поворот с камеры, потом метаданные выбросить
        if im.mode not in ("RGB", "L"):
            im = im.convert("RGB")
        w0, h0 = im.size
        for w in WIDTHS:
            files = (out(w, "webp"), out(w, "jpg"))
            if all(f.exists() and f.stat().st_mtime >= mtime for f in files):
                continue
            tw = min(w, w0)                            # маленькое фото не растягиваем
            img = im if tw == w0 else im.resize((tw, round(h0 * tw / w0)), Image.Resampling.LANCZOS)
            img.save(files[0], "WEBP", quality=80, method=5)
            img.save(files[1], "JPEG", quality=82, optimize=True, progressive=True)
    return {"w": w0, "h": h0, "v": mtime}


def _info(src: Path) -> dict:
    with Image.open(src) as im:                    # читается только заголовок файла — быстро
        w, h = im.size
        if im.getexif().get(0x0112, 1) in (5, 6, 7, 8):   # снято «боком» — ширина и высота меняются местами
            w, h = h, w
    return {"w": w, "h": h, "v": int(src.stat().st_mtime)}


MANIFEST: dict[str, dict] = {}      # "images/automotive/photo/x.jpg" -> {w, h, v, ready}
READY = threading.Event()


def prepare_images():
    """Сначала быстро читаем размеры (сайт сразу работает на оригиналах), затем пережимаем в фоне."""
    folders = [v[1] for v in GALLERIES.values()] + SINGLE
    todo = []
    for folder in folders:
        for src in _sources(STATIC / folder):
            key = src.relative_to(STATIC).as_posix()
            MANIFEST[key] = {**_info(src), "ready": _is_ready(src)}
            if not MANIFEST[key]["ready"]:
                todo.append((key, src))

    def work():
        for key, src in todo:
            try:
                MANIFEST[key] = {**_optimize(src), "ready": True}
            except Exception as e:                    # битый файл не должен ронять сайт
                print(f"Не удалось обработать {src}: {e}")
        READY.set()
        if todo:
            print(f"Фото подготовлены: {len(todo)}")

    threading.Thread(target=work, daemon=True).start()


def _is_ready(src: Path) -> bool:
    rel = src.relative_to(IMAGES)
    mtime = src.stat().st_mtime
    return all((OPT / rel.parent / f"{src.stem}_{w}.{e}").exists()
               and (OPT / rel.parent / f"{src.stem}_{w}.{e}").stat().st_mtime >= mtime
               for w in WIDTHS for e in ("webp", "jpg"))


# ---------------------------------------------------------------------------
# Помощники для шаблонов
# ---------------------------------------------------------------------------

def _static_url(path: str, v) -> str:
    return f"/static/{path}?v={v}"


def photo(key: str) -> dict:
    """Всё, что нужно для <picture>: srcset WebP/JPEG, запасной src, размеры, адрес для полного экрана."""
    m = MANIFEST.get(key)
    if not m:
        return {}
    if not m.get("ready"):                         # копии ещё делаются — временно отдаём оригинал
        url = _static_url(key, m["v"])
        return {"webp": "", "jpg": f"{url} {m['w']}w", "src": url, "full": url, "w": m["w"], "h": m["h"]}
    rel = Path(key).relative_to("images")
    base = f"images/_opt/{rel.parent.as_posix()}/{rel.stem}"
    widths = [w for w in WIDTHS if w < m["w"]] + [min(m["w"], WIDTHS[-1])]
    names = [w for w in WIDTHS][:len(widths)]      # файл с шириной ≥ оригинала хранит оригинальный размер

    def srcset(ext):
        return ", ".join(f"{_static_url(f'{base}_{n}.{ext}', m['v'])} {w}w" for n, w in zip(names, widths))

    return {
        "webp": srcset("webp"), "jpg": srcset("jpg"),
        "src": _static_url(f"{base}_{names[min(1, len(names) - 1)]}.jpg", m["v"]),
        "full": _static_url(f"{base}_{FULL}.webp", m["v"]),
        "w": m["w"], "h": m["h"],
    }


def content() -> dict:
    """Услуги, цены и отзывы — в content.json, правятся без кода."""
    try:
        data = json.loads(CONTENT.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    data.setdefault("services", [])
    data["reviews"] = [r for r in data.get("reviews", []) if r.get("text") and r.get("name")]
    return data


def og_image() -> str:
    """Картинка для превью ссылки: первый слайд главной, 1200 px JPEG."""
    key = next(iter(folder_keys("images/main")), None)
    if not key or not MANIFEST[key].get("ready"):
        return ""
    rel = Path(key).relative_to("images")
    return f"{SITE_URL}/static/images/_opt/{rel.parent.as_posix()}/{rel.stem}_1200.jpg?v={MANIFEST[key]['v']}"


@app.context_processor
def helpers():
    def asset(path):                               # css/js с версией по дате файла
        try:
            return _static_url(path, int((STATIC / path).stat().st_mtime))
        except OSError:
            return f"/static/{path}"
    return {"photo": photo, "asset": asset, "og_image": og_image(), "site_url": SITE_URL,
            "page_url": SITE_URL + request.path, "cf_analytics": CF_ANALYTICS,
            "has_services": bool(content()["services"])}


# ---------------------------------------------------------------------------
# Оригиналы фото наружу не отдаём (в них EXIF/GPS) — только пережатые копии из _opt
# ---------------------------------------------------------------------------

@app.before_request
def hide_originals():
    p = request.path
    if p.startswith("/static/images/") and not p.startswith("/static/images/_opt/"):
        key = urllib.parse.unquote(p[len("/static/"):])
        m = MANIFEST.get(key)
        if m is None or m.get("ready"):          # пока копии делаются — оригинал ещё можно
            abort(404)


# ---------------------------------------------------------------------------
# Страницы
# ---------------------------------------------------------------------------

def folder_keys(folder: str) -> list[str]:
    """Фото папки: новые (по дате файла) сверху. Копия списка — бот может менять MANIFEST параллельно."""
    items = [(k, m) for k, m in list(MANIFEST.items()) if k.rsplit("/", 1)[0] == folder]
    return [k for k, m in sorted(items, key=lambda km: (-km[1]["v"], km[0]))]


@app.route("/")
def home():
    return render_template("main.html", slides=folder_keys("images/main"))


@app.route("/Portfolio")
@app.route("/portfolio")
def menuportfolio():
    return render_template("portfolio.html")


def _gallery(name):
    title, folder = GALLERIES[name]
    return render_template("gallery.html", title=title, images=folder_keys(folder))


@app.route("/automotive")
def automotive_portfolio():
    return _gallery("automotive")


@app.route("/events")
def events_portfolio():
    return _gallery("events")


@app.route("/realstate")
def realstate_portfolio():
    return _gallery("realstate")


_recent = defaultdict(deque)          # ip -> время последних отправок (защита от спама)


def _too_many(ip: str, limit: int = 5, window: int = 3600) -> bool:
    q = _recent[ip]
    now = time.time()
    while q and now - q[0] > window:
        q.popleft()
    if len(q) >= limit:
        return True
    q.append(now)
    return False


def send_telegram(text: str) -> bool:
    if not (TG_TOKEN and TG_CHAT):
        print("Telegram не настроен (TG_BOT_TOKEN / TG_CHAT_ID):\n" + text)
        return False
    data = urllib.parse.urlencode({"chat_id": TG_CHAT, "text": text,
                                   "disable_web_page_preview": "true"}).encode()
    try:
        with urllib.request.urlopen(f"https://api.telegram.org/bot{TG_TOKEN}/sendMessage", data, timeout=10) as r:
            return r.status == 200
    except Exception as e:
        print(f"Не удалось отправить в Telegram: {e}")
        return False


@app.route("/contacts", methods=["GET", "POST"])
def contact_form():
    status = None
    form = {"name": "", "email": "", "message": "",
            "package": request.args.get("package", "")[:80]}
    if request.method == "POST":
        form = {k: request.form.get(k, "").strip()[:4000] for k in ("name", "email", "message", "package")}
        ip = request.headers.get("CF-Connecting-IP") or request.remote_addr or "?"
        if request.form.get("website"):                       # ловушка для ботов: поле скрыто от людей
            status = "sent"
        elif not (form["name"] and form["message"] and re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", form["email"])):
            status = "invalid"
        elif _too_many(ip):
            status = "limit"
        else:
            text = (f"📩 Сообщение с grimlya.org\n\n"
                    f"Имя: {form['name']}\nEmail: {form['email']}\n"
                    + (f"Услуга: {form['package']}\n" if form["package"] else "")
                    + f"\n{form['message']}")
            status = "sent" if send_telegram(text) else "error"
            if status == "sent":
                form = {"name": "", "email": "", "message": "", "package": ""}
    data = content()
    return render_template("contact.html", status=status, form=form, reviews=data["reviews"],
                           services=data["services"])


@app.route("/services")
def services():
    data = content()
    if not data["services"]:
        abort(404)
    return render_template("services.html", services=data["services"], reviews=data["reviews"])


# ---------------------------------------------------------------------------
# Закрытые галереи для клиентов: clients/<slug>/ — фото + meta.json {title, password_hash}
# ---------------------------------------------------------------------------

SLUG = re.compile(r"^[a-z0-9-]{3,60}$")


def _client(slug: str) -> tuple[Path, dict]:
    folder = CLIENTS / slug
    if not SLUG.match(slug) or not (folder / "meta.json").is_file():
        abort(404)
    return folder, json.loads((folder / "meta.json").read_text(encoding="utf-8"))


def _client_photos(folder: Path) -> list[str]:
    return sorted(p.name for p in folder.iterdir() if p.suffix.lower() in EXTS)


def _client_copy(folder: Path, name: str, width: int) -> Path:
    """Пережатая копия для просмотра (делается при первом запросе и сохраняется)."""
    src = folder / name
    out = folder / "_opt" / f"{src.stem}_{width}.webp"
    if not out.exists() or out.stat().st_mtime < src.stat().st_mtime:
        out.parent.mkdir(exist_ok=True)
        with Image.open(src) as im:
            im = ImageOps.exif_transpose(im).convert("RGB")
            if im.width > width:
                im = im.resize((width, round(im.height * width / im.width)), Image.Resampling.LANCZOS)
            im.save(out, "WEBP", quality=82, method=4)
    return out


def _authorized(slug: str) -> bool:
    return session.get(f"client:{slug}") is True


@app.route("/client/<slug>", methods=["GET", "POST"])
def client_gallery(slug):
    folder, meta = _client(slug)
    error = False
    if request.method == "POST":
        ip = request.headers.get("CF-Connecting-IP") or request.remote_addr or "?"
        if _too_many("login:" + ip, limit=10, window=900):
            abort(429)
        if check_password_hash(meta["password_hash"], request.form.get("password", "")):
            session[f"client:{slug}"] = True
            session.permanent = True
            return redirect(url_for("client_gallery", slug=slug))
        error = True
    if not _authorized(slug):
        return render_template("client_login.html", title=meta.get("title", slug), error=error)
    photos = _client_photos(folder)
    resp = Response(render_template("client_gallery.html", slug=slug, title=meta.get("title", slug), photos=photos))
    resp.headers["Cache-Control"] = "private, no-store"
    resp.headers["X-Robots-Tag"] = "noindex"
    return resp


@app.route("/client/<slug>/photo/<int:width>/<path:name>")
def client_photo(slug, width, name):
    folder, _ = _client(slug)
    if not _authorized(slug) or width not in (800, 2400) or name not in _client_photos(folder):
        abort(404)
    resp = send_from_directory(_client_copy(folder, name, width).parent, f"{Path(name).stem}_{width}.webp",
                               max_age=86400)
    resp.headers["Cache-Control"] = "private, max-age=86400"
    return resp


@app.route("/client/<slug>/download/<path:name>")
def client_download(slug, name):
    folder, _ = _client(slug)
    if not _authorized(slug) or name not in _client_photos(folder):
        abort(404)
    return send_from_directory(folder, name, as_attachment=True, max_age=0)


@app.route("/client/<slug>/download-all")
def client_download_all(slug):
    folder, meta = _client(slug)
    if not _authorized(slug):
        abort(404)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:      # jpg уже сжаты — не тратим время
        for name in _client_photos(folder):
            z.write(folder / name, name)
    buf.seek(0)
    fname = re.sub(r"[^A-Za-z0-9_-]+", "_", meta.get("title", slug)) + ".zip"
    return Response(buf.getvalue(), mimetype="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="{fname}"',
                             "Cache-Control": "private, no-store"})


@app.route("/sitemap.xml")
def sitemap():
    return send_from_directory(BASE, "sitemap.xml", mimetype="application/xml")


@app.route("/robots.txt")
def robots():
    return (f"User-agent: *\nAllow: /\nDisallow: /client/\nSitemap: {SITE_URL}/sitemap.xml\n",
            200, {"Content-Type": "text/plain"})


# ---------------------------------------------------------------------------
# Добавление и удаление фото (этим пользуется Telegram-бот сайта, site_bot.py)
# ---------------------------------------------------------------------------

EDITABLE = {k: v for k, v in GALLERIES.items()}
EDITABLE["main"] = ("Главная (слайды)", "images/main")
TRASH = IMAGES / "_trash"                       # удалённые оригиналы — можно вернуть руками
_edit_lock = threading.Lock()


try:                                            # фото с iPhone (HEIC), если библиотека есть
    from pillow_heif import register_heif_opener
    register_heif_opener()
except ImportError:
    pass


def add_photo(gallery: str, data: bytes) -> str:
    """Сохранить фото в галерею, сразу пережать и показать на сайте. Возвращает ключ фото."""
    from PIL import UnidentifiedImageError
    title, folder = EDITABLE[gallery]
    try:
        im = Image.open(io.BytesIO(data))
        im.load()
    except (UnidentifiedImageError, OSError):
        raise ValueError("это не фото, которое я умею читать — пришли JPEG, PNG или HEIC")
    fmt = (im.format or "").upper()
    dest = STATIC / folder
    dest.mkdir(parents=True, exist_ok=True)
    name = f"tg-{time.strftime('%Y%m%d-%H%M%S')}-{secrets.token_hex(3)}"
    if fmt in ("JPEG", "PNG"):
        path = dest / f"{name}.{'jpg' if fmt == 'JPEG' else 'png'}"
        path.write_bytes(data)                      # оригинал как есть
    else:                                           # HEIC, WebP и т.п. — в JPEG
        path = dest / f"{name}.jpg"
        ImageOps.exif_transpose(im).convert("RGB").save(path, "JPEG", quality=95)
    im.close()
    key = path.relative_to(STATIC).as_posix()
    with _edit_lock:
        MANIFEST[key] = {**_optimize(path), "ready": True}
    return key


def delete_photo(key: str) -> None:
    """Убрать фото с сайта: оригинал — в static/images/_trash/, пережатые копии — удалить."""
    if key not in MANIFEST:
        raise KeyError(key)
    src = STATIC / key
    rel = src.relative_to(IMAGES)
    with _edit_lock:
        MANIFEST.pop(key, None)
        if src.exists():
            (TRASH / rel.parent).mkdir(parents=True, exist_ok=True)
            src.replace(TRASH / rel.parent / f"{time.strftime('%Y%m%d-%H%M%S')}_{src.name}")
        for f in (OPT / rel.parent).glob(f"{src.stem}_*"):
            if f.stem.rsplit("_", 1)[-1].isdigit():
                f.unlink(missing_ok=True)


def thumb_path(key: str) -> Path:
    rel = Path(key).relative_to("images")
    return OPT / rel.parent / f"{rel.stem}_400.jpg"


prepare_images()

if TG_TOKEN and TG_CHAT and os.getenv("SITE_BOT", "1") != "0":
    import site_bot
    site_bot.start(TG_TOKEN, TG_CHAT, sys.modules[__name__])

if __name__ == "__main__":
    port = int(os.getenv("PORT", "5000"))
    try:
        from waitress import serve                 # нормальный сервер вместо отладочного
        print(f"Сайт: http://0.0.0.0:{port}")
        serve(app, host="0.0.0.0", port=port, threads=8)
    except ImportError:
        app.run(host="0.0.0.0", port=port)
