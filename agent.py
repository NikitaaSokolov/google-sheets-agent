#!/usr/bin/env python3
"""Google Sheets Agent — работает через Claude Code (без API ключа)."""

import asyncio
import os
import sys
from pathlib import Path

import anyio
from dotenv import load_dotenv
from claude_agent_sdk import query, ClaudeAgentOptions, ResultMessage, AssistantMessage
from claude_agent_sdk import SystemMessage

load_dotenv()

PROJECT_DIR = Path(__file__).parent
MCP_SERVER = str(PROJECT_DIR / "sheets_mcp_server.py")

SYSTEM_PROMPT = """Ты — агент для работы с Google Таблицами.

ВОЗМОЖНОСТИ:
- Создание и управление таблицами и листами
- Чтение и запись данных (поддерживаются формулы через USER_ENTERED)
- Профессиональное форматирование: цвета фона/текста, шрифты, границы, выравнивание
- Автоподбор ширины колонок, высота строк, фиксация строк/столбцов (freeze)
- Объединение ячеек, автофильтры, сортировка
- Графики: LINE, BAR, COLUMN, PIE, AREA, SCATTER
- Условное форматирование: цветовые шкалы, выделение по условию
- Загрузка данных из внешних API и URL
- Числовые форматы: валюта, проценты, даты, тысячи

ПРАВИЛА СОЗДАНИЯ КРАСИВЫХ ТАБЛИЦ:
1. Заголовки: всегда форматируй первую строку (цвет фона + белый текст + bold + CENTER)
2. Фиксируй заголовок: freeze_panes (frozen_rows=1)
3. Добавляй фильтры к таблицам с данными
4. После создания ВСЕГДА давай ссылку на таблицу
5. Если ID таблицы не указан — спроси или используй list_spreadsheets

ЦВЕТОВЫЕ СХЕМЫ:
- Синяя (бизнес): заголовок #1F4E79, чётные строки #D6E4F7
- Зелёная: заголовок #1E5631, чётные строки #D5E8D4
- Тёмная: заголовок #2C2C2C, чётные строки #F5F5F5
- Оранжевая: заголовок #E65100, чётные строки #FFF3E0
- Синяя светлая: заголовок #4472C4, чётные строки #DCE6F1

ЧИСЛОВЫЕ ФОРМАТЫ:
- Деньги RUB: pattern="#,##0.00 [$₽-419]", type=CURRENCY
- Деньги USD: pattern="$#,##0.00", type=CURRENCY
- Проценты: pattern="0.00%", type=PERCENT
- Числа: pattern="#,##0.00", type=NUMBER
- Дата: pattern="DD.MM.YYYY", type=DATE
- Целые: pattern="#,##0", type=NUMBER

ВАЖНО — ФОРМУЛЫ В ТАБЛИЦАХ С РУССКОЙ ЛОКАЛЬЮ:
- Разделитель аргументов функции: ; (точка с запятой), НЕ запятая
- Примеры: =IF(A1="";"";"ok"), =СУММ(A1:A10), =ЕСЛИ(A1>0;A1;0)
- ARRAYFORMULA тоже использует ;: =ARRAYFORMULA(IF(A2:A="";"";A2:A+B2:B))
- Для работы с конкретной таблицей используй GOOGLE_SHEET_ID из переменных окружения
"""

GOOGLE_SHEET_ID = os.getenv("GOOGLE_SHEET_ID", "")


async def run_agent(prompt: str, history_file: str | None = None) -> str:
    """Run one turn of the agent and return the result text."""
    options = ClaudeAgentOptions(
        system_prompt=SYSTEM_PROMPT,
        mcp_servers={
            "google-sheets": {
                "command": sys.executable,
                "args": [MCP_SERVER],
            }
        },
        max_turns=30,
    )

    result_text = ""
    async for message in query(prompt=prompt, options=options):
        if isinstance(message, ResultMessage):
            result_text = message.result
    return result_text


async def main():
    print("╔══════════════════════════════════════════╗")
    print("║      Google Sheets Agent (Claude Code)   ║")
    print("╚══════════════════════════════════════════╝")
    print("Введите задачу на русском. 'exit' для выхода.\n")

    creds = os.getenv("GOOGLE_CREDS_FILE", str(PROJECT_DIR / "service_account.json"))
    if not os.path.exists(creds):
        print(f"⚠  Файл сервисного аккаунта не найден.")
        print(f"   Укажите GOOGLE_CREDS_FILE в .env или положите service_account.json рядом.\n")

    while True:
        try:
            user_input = input("Вы: ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\nПока!")
            break

        if not user_input:
            continue
        if user_input.lower() in ("exit", "quit", "выход", "q"):
            print("Пока!")
            break

        print("Агент: (думает...)", flush=True)
        try:
            result = await run_agent(user_input)
            print(f"\r{result}")
        except Exception as e:
            print(f"\r❌ Ошибка: {e}")
            import traceback
            traceback.print_exc()

        print()


if __name__ == "__main__":
    anyio.run(main)
