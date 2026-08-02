"""Перевірка підключення до Mistral API (крок підготовки ДЗ1).

Запуск (після створення .env з ключем):
    .venv\\Scripts\\python.exe check_llm.py
"""

from __future__ import annotations

import os
import sys

from dotenv import load_dotenv

load_dotenv()


def main() -> int:
    api_key = os.getenv("MISTRAL_API_KEY", "").strip()
    if not api_key or api_key.startswith("your-"):
        print(
            "Помилка: не знайдено MISTRAL_API_KEY.\n"
            "1) Скопіюйте .env.example → .env\n"
            "2) Вставте ключ з https://console.mistral.ai/api-keys\n"
            "3) Запустіть скрипт знову."
        )
        return 1

    model_name = os.getenv("MISTRAL_MODEL", "mistral-small-latest")
    print(f"Модель: {model_name}")
    print("Надсилаю тестовий запит...")

    from langchain_mistralai import ChatMistralAI

    llm = ChatMistralAI(model=model_name, temperature=0.1)
    response = llm.invoke("Say hello in 3 words")
    print(f"Відповідь: {response.content}")
    print("OK — Mistral підключено.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
