"""
Закрытые галереи для клиентов.

  python manage.py add-client <slug> "<Название>" <пароль>   — создать (или сменить пароль)
  python manage.py list-clients

Фото клиента кладутся в clients/<slug>/ (обычные jpg/png). Ссылка для клиента: https://grimlya.org/client/<slug>
В Docker:  sudo docker exec portfolio python manage.py add-client smith-wedding "Smith Wedding" Pass123
"""
import json
import os
import re
import sys
from pathlib import Path

from werkzeug.security import generate_password_hash

CLIENTS = Path(os.getenv("CLIENTS_DIR", Path(__file__).resolve().parent / "clients"))


def add(slug: str, title: str, password: str):
    if not re.fullmatch(r"[a-z0-9-]{3,60}", slug):
        sys.exit("slug: 3–60 символов, только a-z, 0-9 и дефис (например smith-wedding)")
    if len(password) < 6:
        sys.exit("Пароль — минимум 6 символов")
    folder = CLIENTS / slug
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "meta.json").write_text(json.dumps(
        {"title": title, "password_hash": generate_password_hash(password)}, ensure_ascii=False, indent=2),
        encoding="utf-8")
    n = len([p for p in folder.iterdir() if p.suffix.lower() in (".jpg", ".jpeg", ".png")])
    print(f"Готово: {folder}  (фото сейчас: {n})")
    print(f"Ссылка: {os.getenv('SITE_URL', 'https://grimlya.org')}/client/{slug}")


def list_clients():
    for meta in sorted(CLIENTS.glob("*/meta.json")):
        folder = meta.parent
        n = len([p for p in folder.iterdir() if p.suffix.lower() in (".jpg", ".jpeg", ".png")])
        print(f"{folder.name:30} {json.loads(meta.read_text(encoding='utf-8')).get('title', '')}  — фото: {n}")


if __name__ == "__main__":
    if len(sys.argv) == 5 and sys.argv[1] == "add-client":
        add(*sys.argv[2:])
    elif len(sys.argv) == 2 and sys.argv[1] == "list-clients":
        list_clients()
    else:
        print(__doc__)
