"""Один раз создаёт локальный .env, сохраняя уже заданные настройки."""

import secrets
from pathlib import Path


def main() -> None:
    target = Path(".env")
    if target.exists():
        print(".env уже существует. Оставляю его без изменений.")
        return
    template = Path(".env.example").read_text(encoding="utf-8")
    for key in ("POSTGRES_PASSWORD", "JWT_SECRET"):
        template = template.replace(f"{key}=\n", f"{key}={secrets.token_hex(32)}\n")
    target.touch(mode=0o600, exist_ok=False)
    target.write_text(template, encoding="utf-8")
    print("Создан .env")


if __name__ == "__main__":
    main()
