#!/usr/bin/env python3
"""Run a single agent task, bypassing permission prompts for MCP tools."""
import sys
import os
import anyio
from pathlib import Path

PROJECT_DIR = Path(__file__).parent
MCP_SERVER = str(PROJECT_DIR / "sheets_mcp_server.py")

from claude_agent_sdk import query, ClaudeAgentOptions, ResultMessage

SYSTEM_PROMPT = """Ты — агент для работы с Google Таблицами.

ВОЗМОЖНОСТИ:
- Создание и управление таблицами и листами
- Чтение и запись данных (поддерживаются формулы через USER_ENTERED)
- Профессиональное форматирование: цвета фона/текста, шрифты, границы, выравнивание
- Автоподбор ширины колонок, высота строк, фиксация строк/столбцов (freeze)
- Объединение ячеек, автофильтры, сортировка
- Числовые форматы: валюта, проценты, даты, тысячи

ПРАВИЛА:
1. Выполняй задачу сразу без лишних вопросов
2. После создания ВСЕГДА давай ссылку на таблицу
3. Если не знаешь ID таблицы — используй list_spreadsheets

ЦВЕТОВЫЕ СХЕМЫ:
- Синяя (бизнес): заголовок #1F4E79, чётные строки #D6E4F7
- Зелёная: заголовок #1E5631, чётные строки #D5E8D4
- Коричневая: заголовок #B45309, тело #FEF3C7
"""

async def main():
    if len(sys.argv) > 1:
        prompt = sys.argv[1]
    else:
        prompt = sys.stdin.read()

    print("Агент думает...", flush=True)

    options = ClaudeAgentOptions(
        system_prompt=SYSTEM_PROMPT,
        mcp_servers={
            "google-sheets": {
                "command": sys.executable,
                "args": [MCP_SERVER],
            }
        },
        max_turns=30,
        permission_mode="bypassPermissions",
    )

    result_text = ""
    async for message in query(prompt=prompt, options=options):
        if isinstance(message, ResultMessage):
            result_text = message.result

    print(result_text)

anyio.run(main)
