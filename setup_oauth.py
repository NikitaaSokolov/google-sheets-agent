#!/usr/bin/env python3
"""One-time OAuth2 setup. Run once to authorize the agent to act as your Google account."""
import json
import webbrowser
from pathlib import Path
from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]

PROJECT_DIR = Path(__file__).parent
CLIENT_FILE = PROJECT_DIR / "oauth_client.json"
TOKEN_FILE = PROJECT_DIR / "oauth_token.json"

if not CLIENT_FILE.exists():
    print("❌ Файл oauth_client.json не найден!")
    print()
    print("Создайте OAuth Client ID:")
    print("1. Откройте: https://console.cloud.google.com/apis/credentials?project=your-project-id")
    print("2. Нажмите '+ CREATE CREDENTIALS' → 'OAuth client ID'")
    print("3. Application type: Desktop app")
    print("4. Скачайте JSON и сохраните как:")
    print(f"   {CLIENT_FILE}")
    print()
    print("Затем запустите этот скрипт снова.")
    exit(1)

print("Открываю браузер для авторизации Google...")
flow = InstalledAppFlow.from_client_secrets_file(str(CLIENT_FILE), SCOPES)
creds = flow.run_local_server(port=0)

TOKEN_FILE.write_text(json.dumps({
    "token": creds.token,
    "refresh_token": creds.refresh_token,
}))

print(f"✅ Авторизация успешна! Токен сохранён в {TOKEN_FILE}")
print("Теперь агент будет создавать таблицы от вашего имени.")
