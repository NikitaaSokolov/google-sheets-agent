"""
Reusable Google Sheets helper for any project.

Usage:
    from sheets_helper import SheetsClient

    sheets = SheetsClient()
    data = sheets.read_sheet('SPREADSHEET_ID', 'Sheet1')
    sheets.write_sheet('SPREADSHEET_ID', 'Sheet1', [['A', 'B'], [1, 2]])
"""

import os
import csv
import io
from pathlib import Path
from typing import Any

import gspread
from google.oauth2.service_account import Credentials
from dotenv import load_dotenv

_DIR = Path(__file__).parent
load_dotenv(_DIR / ".env")

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]


class SheetsClient:
    def __init__(self, creds_file: str | None = None):
        creds_path = creds_file or os.getenv("GOOGLE_CREDS_FILE", "service_account.json")
        if not Path(creds_path).is_absolute():
            creds_path = str(_DIR / creds_path)
        creds = Credentials.from_service_account_file(creds_path, scopes=SCOPES)
        self.gc = gspread.authorize(creds)

    def open(self, spreadsheet_id: str) -> gspread.Spreadsheet:
        return self.gc.open_by_key(spreadsheet_id)

    def read_sheet(
        self,
        spreadsheet_id: str,
        sheet_name: str | None = None,
        gid: int | None = None,
    ) -> list[list[str]]:
        sh = self.gc.open_by_key(spreadsheet_id)
        if gid is not None:
            ws = sh.get_worksheet_by_id(gid)
        elif sheet_name:
            ws = sh.worksheet(sheet_name)
        else:
            ws = sh.sheet1
        return ws.get_all_values()

    def read_as_dicts(
        self,
        spreadsheet_id: str,
        sheet_name: str | None = None,
        gid: int | None = None,
    ) -> list[dict[str, str]]:
        data = self.read_sheet(spreadsheet_id, sheet_name, gid)
        if len(data) < 2:
            return []
        header = data[0]
        return [
            {h: row[i] if i < len(row) else "" for i, h in enumerate(header)}
            for row in data[1:]
            if any(cell.strip() for cell in row)
        ]

    def write_sheet(
        self,
        spreadsheet_id: str,
        sheet_name: str,
        data: list[list[Any]],
        start_cell: str = "A1",
        clear_first: bool = True,
    ) -> int:
        sh = self.gc.open_by_key(spreadsheet_id)
        try:
            ws = sh.worksheet(sheet_name)
        except gspread.exceptions.WorksheetNotFound:
            ws = sh.add_worksheet(sheet_name, rows=len(data) + 10, cols=len(data[0]) + 5)
        if clear_first:
            ws.clear()
        ws.update(start_cell, data)
        return len(data)

    def append_rows(
        self,
        spreadsheet_id: str,
        sheet_name: str,
        rows: list[list[Any]],
    ) -> int:
        sh = self.gc.open_by_key(spreadsheet_id)
        ws = sh.worksheet(sheet_name)
        ws.append_rows(rows)
        return len(rows)

    def save_to_csv(
        self,
        spreadsheet_id: str,
        output_path: str,
        sheet_name: str | None = None,
        gid: int | None = None,
    ) -> int:
        data = self.read_sheet(spreadsheet_id, sheet_name, gid)
        with open(output_path, "w", newline="") as f:
            writer = csv.writer(f)
            for row in data:
                if any(cell.strip() for cell in row):
                    writer.writerow(row)
        return len(data)

    def list_sheets(self, spreadsheet_id: str) -> list[dict]:
        sh = self.gc.open_by_key(spreadsheet_id)
        return [{"title": ws.title, "id": ws.id, "rows": ws.row_count} for ws in sh.worksheets()]
