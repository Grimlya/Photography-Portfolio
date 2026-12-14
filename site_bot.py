"""
Telegram-бот сайта: добавлять и удалять фото в галереях прямо из Telegram.

Работает в фоне внутри сайта (long polling, без сторонних библиотек).
Слушается только владельца (TG_CHAT_ID) — остальным молчит.

  /start — меню
  📤 Добавить → выбрать галерею → прислать фото (лучше «файлом», без сжатия) → ✅ Готово
  🗑 Удалить  → выбрать галерею → бот показывает фото по 10 → нажать номер → подтвердить
  Можно сразу прислать фото без меню — бот спросит, в какую галерею.

Удалённое не пропадает навсегда: оригинал лежит в static/images/_trash/.
Важно: токен должен быть у отдельного бота — один токен не могут слушать две программы
(например stock-бот и сайт одновременно).
"""
import hashlib
import json
import threading
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
import uuid

MAX_FILE = 20 * 1024 * 1024        # Bot API отдаёт ботам файлы до 20 МБ
PAGE = 10


class Bot:
    def __init__(self, token: str, admin: str, site):
        self.api = f"https://api.telegram.org/bot{token}/"
        self.files = f"https://api.telegram.org/file/bot{token}/"
        self.admin = str(admin)
        self.site = site                    # модуль app: EDITABLE, folder_keys, add_photo, delete_photo, thumb_path
        self.mode: dict | None = None       # {"gallery": key} — режим добавления
        self.pending: list[dict] = []       # фото, присланные до выбора галереи
        self.tip_shown = False

    # ------------------------------------------------------------------ Telegram API
    def call(self, method: str, http_timeout: int = 30, **params):
        data = urllib.parse.urlencode({k: json.dumps(v) if isinstance(v, (dict, list)) else v
                                       for k, v in params.items() if v is not None}).encode()
        with urllib.request.urlopen(self.api + method, data, timeout=http_timeout) as r:
            res = json.loads(r.read())
        if not res.get("ok"):
            raise RuntimeError(res.get("description", "ошибка Telegram"))
        return res["result"]

    def call_files(self, method: str, params: dict, files: dict[str, tuple[str, bytes]]):
        """multipart/form-data — чтобы прислать картинки-превью."""
        boundary = uuid.uuid4().hex
        body = bytearray()
        for k, v in params.items():
            v = json.dumps(v) if isinstance(v, (dict, list)) else str(v)
            body += f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
        for k, (fname, blob) in files.items():
            body += (f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"; filename="{fname}"\r\n'
                     f'Content-Type: image/jpeg\r\n\r\n').encode() + blob + b"\r\n"
        body += f"--{boundary}--\r\n".encode()
        req = urllib.request.Request(self.api + method, bytes(body),
                                     {"Content-Type": f"multipart/form-data; boundary={boundary}"})
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read())["result"]

    def send(self, text: str, buttons=None, edit: int | None = None):
        markup = {"inline_keyboard": buttons} if buttons else None
        if edit:
            try:
                return self.call("editMessageText", chat_id=self.admin, message_id=edit, text=text,
                                 reply_markup=markup)
            except Exception:
                pass                         # старое сообщение не редактируется — шлём новое
        return self.call("sendMessage", chat_id=self.admin, text=text, reply_markup=markup)

    def download(self, file_id: str) -> bytes:
        info = self.call("getFile", file_id=file_id)
        with urllib.request.urlopen(self.files + info["file_path"], timeout=120) as r:
            return r.read()

    # ------------------------------------------------------------------ помощники
    def galleries(self):
        return self.site.EDITABLE

    def keys(self, g: str) -> list[str]:
        return self.site.folder_keys(self.site.EDITABLE[g][1])

    @staticmethod
    def h(key: str) -> str:
        return hashlib.sha1(key.encode()).hexdigest()[:10]

    def by_hash(self, g: str, hh: str) -> tuple[int, str] | tuple[None, None]:
        for i, k in enumerate(self.keys(g)):
            if self.h(k) == hh:
                return i, k
        return None, None

    def gallery_buttons(self, prefix: str):
        return [[{"text": f"{t} ({len(self.keys(g))})", "callback_data": f"{prefix}:{g}"}]
                for g, (t, _) in self.galleries().items()]

    def menu(self, edit=None):
        self.mode = None
        self.send("📷 Сайт grimlya.org — что делаем?",
                  [[{"text": "📤 Добавить фото", "callback_data": "add"},
                    {"text": "🗑 Удалить фото", "callback_data": "del"}]], edit)

    # ------------------------------------------------------------------ добавление
    def take_file(self, msg: dict) -> dict | None:
        if msg.get("document"):
            d = msg["document"]
            if not (d.get("mime_type") or "").startswith("image/"):
                self.send("Это не картинка. Пришли фото JPEG, PNG или HEIC.")
                return None
            return {"id": d["file_id"], "size": d.get("file_size", 0), "compressed": False}
        if msg.get("photo"):
            p = msg["photo"][-1]             # самый большой вариант
            return {"id": p["file_id"], "size": p.get("file_size", 0), "compressed": True}
        return None

    def save(self, g: str, f: dict) -> str:
        if f["size"] > MAX_FILE:
            return "⚠️ Файл больше 20 МБ — Telegram не даёт ботам такие скачивать. Уменьши и пришли снова."
        try:
            key = self.site.add_photo(g, self.download(f["id"]))
        except Exception as e:
            return f"❌ Не получилось: {e}"
        title = self.galleries()[g][0]
        note = ""
        if f["compressed"] and not self.tip_shown:
            self.tip_shown = True
            note = ("\n\n💡 Совет: отправляй фото «файлом» (📎 → Файл) — так Telegram не сжимает его "
                    "и на сайте будет полное качество.")
        return f"✅ Добавлено в «{title}» — на сайте уже видно (фото в галерее: {len(self.keys(g))}).{note}"

    def on_file(self, msg: dict):
        f = self.take_file(msg)
        if not f:
            return
        if self.mode and self.mode.get("gallery"):
            self.send(self.save(self.mode["gallery"], f), [[{"text": "✅ Готово", "callback_data": "done"}]])
            return
        self.pending.append(f)
        if len(self.pending) == 1:           # альбом приходит пачкой — спрашиваем один раз
            self.send("Куда добавить фото?", self.gallery_buttons("up") +
                      [[{"text": "✖️ Отмена", "callback_data": "cancel"}]])

    def start_upload(self, g: str, msg_id: int):
        self.mode = {"gallery": g}
        title = self.galleries()[g][0]
        if self.pending:
            files, self.pending = self.pending, []
            self.send(f"Добавляю {len(files)} фото в «{title}»…", edit=msg_id)
            for f in files:
                self.send(self.save(g, f))
            self.send("Можно присылать ещё в эту же галерею.", [[{"text": "✅ Готово", "callback_data": "done"}]])
        else:
            self.send(f"Присылай фото для «{title}» — можно сразу несколько.\n"
                      "Лучше «файлом» (📎 → Файл), чтобы не терялось качество.",
                      [[{"text": "✅ Готово", "callback_data": "done"}]], msg_id)

    # ------------------------------------------------------------------ удаление
    def show_page(self, g: str, page: int, msg_id: int | None = None):
        keys = self.keys(g)
        title = self.galleries()[g][0]
        if not keys:
            self.send(f"В «{title}» пока нет фото.", [[{"text": "↩️ Меню", "callback_data": "menu"}]], msg_id)
            return
        pages = (len(keys) + PAGE - 1) // PAGE
        page = max(0, min(page, pages - 1))
        chunk = keys[page * PAGE:(page + 1) * PAGE]
        start = page * PAGE

        files, media = {}, []
        for i, k in enumerate(chunk):
            path = self.site.thumb_path(k)
            if path.exists():
                files[f"f{i}"] = (path.name, path.read_bytes())
                media.append({"type": "photo", "media": f"attach://f{i}", "caption": f"№{start + i + 1}"})
        try:
            if len(media) >= 2:
                self.call_files("sendMediaGroup", {"chat_id": self.admin, "media": media}, files)
            elif media:
                name, blob = files["f0"]
                self.call_files("sendPhoto", {"chat_id": self.admin, "caption": media[0]["caption"]},
                                {"photo": (name, blob)})
        except Exception as e:
            self.send(f"Не смог показать превью: {e}")

        nums = [{"text": f"🗑 {start + i + 1}", "callback_data": f"rm:{g}:{self.h(k)}"} for i, k in enumerate(chunk)]
        rows = [nums[i:i + 5] for i in range(0, len(nums), 5)]
        nav = []
        if page > 0:
            nav.append({"text": "◀️ Новее", "callback_data": f"pg:{g}:{page - 1}"})
        if page < pages - 1:
            nav.append({"text": "Старее ▶️", "callback_data": f"pg:{g}:{page + 1}"})
        rows += [nav] if nav else []
        rows.append([{"text": "↩️ Меню", "callback_data": "menu"}])
        self.send(f"«{title}»: фото {start + 1}–{start + len(chunk)} из {len(keys)} (новые первыми).\n"
                  "Какое удалить?", rows)

    def confirm(self, g: str, hh: str, msg_id: int):
        i, k = self.by_hash(g, hh)
        if k is None:
            self.send("Этого фото уже нет.", edit=msg_id)
            return
        self.send(f"Удалить фото №{i + 1} из «{self.galleries()[g][0]}»?",
                  [[{"text": "🗑 Да, удалить", "callback_data": f"rmy:{g}:{hh}"},
                    {"text": "Нет", "callback_data": f"pg:{g}:{i // PAGE}"}]], msg_id)

    def remove(self, g: str, hh: str, msg_id: int):
        i, k = self.by_hash(g, hh)
        if k is None:
            self.send("Этого фото уже нет.", edit=msg_id)
            return
        self.site.delete_photo(k)
        self.send(f"🗑 Удалено фото №{i + 1}. С сайта пропало сразу; оригинал лежит в _trash, "
                  f"если передумаешь.", [[{"text": "Удалить ещё", "callback_data": f"pg:{g}:{i // PAGE}"},
                                         {"text": "↩️ Меню", "callback_data": "menu"}]], msg_id)

    # ------------------------------------------------------------------ обработка
    def handle(self, u: dict):
        if "callback_query" in u:
            q = u["callback_query"]
            if str(q["from"]["id"]) != self.admin:
                return
            self.call("answerCallbackQuery", callback_query_id=q["id"])
            data, msg_id = q.get("data", ""), q["message"]["message_id"]
            cmd, *args = data.split(":")
            if cmd == "menu" or cmd == "done":
                if cmd == "done" and self.mode:
                    g = self.mode["gallery"]
                    self.send(f"Готово. В «{self.galleries()[g][0]}» сейчас {len(self.keys(g))} фото.")
                self.menu()
            elif cmd == "cancel":
                self.pending = []
                self.menu(msg_id)
            elif cmd == "add":
                self.send("В какую галерею добавить?", self.gallery_buttons("up"), msg_id)
            elif cmd == "del":
                self.mode = None
                self.send("Из какой галереи удалить?", self.gallery_buttons("dg"), msg_id)
            elif cmd == "up" and args and args[0] in self.galleries():
                self.start_upload(args[0], msg_id)
            elif cmd == "dg" and args and args[0] in self.galleries():
                self.show_page(args[0], 0, msg_id)
            elif cmd == "pg" and len(args) == 2 and args[0] in self.galleries():
                self.show_page(args[0], int(args[1]))
            elif cmd == "rm" and len(args) == 2 and args[0] in self.galleries():
                self.confirm(args[0], args[1], msg_id)
            elif cmd == "rmy" and len(args) == 2 and args[0] in self.galleries():
                self.remove(args[0], args[1], msg_id)
            return

        msg = u.get("message") or {}
        if str(msg.get("chat", {}).get("id")) != self.admin:
            return                           # чужим — молчим
        if msg.get("photo") or msg.get("document"):
            self.on_file(msg)
        elif (msg.get("text") or "").startswith("/"):
            self.menu()
        else:
            self.send("Пришли фото — добавлю на сайт, или нажми /start для меню.")

    def run(self):
        offset = None
        try:
            self.call("deleteWebhook")
        except Exception:
            pass
        while True:
            try:
                updates = self.call("getUpdates", http_timeout=70, offset=offset, timeout=50,
                                    allowed_updates=["message", "callback_query"])
            except urllib.error.HTTPError as e:
                if e.code == 409:
                    print("Telegram-бот сайта выключен: этот токен уже слушает другая программа "
                          "(нужен отдельный бот для сайта). Уведомления с формы при этом работают.")
                    return
                time.sleep(10)
                continue
            except Exception:
                time.sleep(10)
                continue
            for u in updates:
                offset = u["update_id"] + 1
                try:
                    self.handle(u)
                except Exception:
                    traceback.print_exc()
                    try:
                        self.send("❌ Что-то пошло не так, попробуй ещё раз.")
                    except Exception:
                        pass


def start(token: str, admin: str, site) -> Bot:
    bot = Bot(token, admin, site)
    threading.Thread(target=bot.run, daemon=True, name="site-bot").start()
    return bot
