"""Google Sheets tools for the Claude agent."""

import os
import re
import json
import requests as http_requests
from typing import Any
from pathlib import Path
import gspread
from google.oauth2.service_account import Credentials
from dotenv import load_dotenv

load_dotenv()

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]

PROJECT_DIR = Path(__file__).parent
OAUTH_TOKEN_FILE = PROJECT_DIR / "oauth_token.json"
OAUTH_CLIENT_FILE = PROJECT_DIR / "oauth_client.json"

_gc: gspread.Client | None = None


def get_gc() -> gspread.Client:
    global _gc
    if _gc is None:
        # Prefer OAuth user credentials (allows creating files using user's quota)
        if OAUTH_TOKEN_FILE.exists() and OAUTH_CLIENT_FILE.exists():
            from google.oauth2.credentials import Credentials as OAuthCreds
            from google.auth.transport.requests import Request
            import json as _json
            token_data = _json.loads(OAUTH_TOKEN_FILE.read_text())
            client_data = _json.loads(OAUTH_CLIENT_FILE.read_text())
            web = client_data.get("web") or client_data.get("installed", {})
            creds = OAuthCreds(
                token=token_data.get("token"),
                refresh_token=token_data.get("refresh_token"),
                token_uri="https://oauth2.googleapis.com/token",
                client_id=web.get("client_id"),
                client_secret=web.get("client_secret"),
                scopes=SCOPES,
            )
            if creds.expired and creds.refresh_token:
                creds.refresh(Request())
                OAUTH_TOKEN_FILE.write_text(_json.dumps({
                    "token": creds.token,
                    "refresh_token": creds.refresh_token,
                }))
            _gc = gspread.authorize(creds)
        else:
            # Fall back to service account
            creds_file = os.getenv("GOOGLE_CREDS_FILE", "service_account.json")
            creds = Credentials.from_service_account_file(creds_file, scopes=SCOPES)
            _gc = gspread.authorize(creds)
    return _gc


# ──────────────────────────── HELPERS ────────────────────────────────────────

def hex_to_rgb(hex_color: str) -> dict:
    h = hex_color.lstrip("#")
    return {
        "red": int(h[0:2], 16) / 255.0,
        "green": int(h[2:4], 16) / 255.0,
        "blue": int(h[4:6], 16) / 255.0,
    }


def _col_to_idx(col_str: str) -> int:
    """'A'->0, 'Z'->25, 'AA'->26"""
    result = 0
    for c in col_str.upper():
        result = result * 26 + (ord(c) - ord("A") + 1)
    return result - 1


def _parse_cell(cell: str) -> tuple[int, int]:
    """'A1' -> (row_0indexed, col_0indexed)"""
    m = re.match(r"^([A-Za-z]+)(\d+)$", cell.strip())
    if not m:
        raise ValueError(f"Cannot parse cell: {cell}")
    return int(m.group(2)) - 1, _col_to_idx(m.group(1))


def _range_to_grid(range_str: str, sheet_id: int) -> dict:
    """'A1:B10' -> GridRange dict for Sheets API."""
    parts = range_str.split(":")
    sr, sc = _parse_cell(parts[0])
    er, ec = _parse_cell(parts[1]) if len(parts) > 1 else (sr, sc)
    return {
        "sheetId": sheet_id,
        "startRowIndex": sr,
        "endRowIndex": er + 1,
        "startColumnIndex": sc,
        "endColumnIndex": ec + 1,
    }


def _get_ws_id(sh: gspread.Spreadsheet, sheet_name: str) -> int:
    for ws in sh.worksheets():
        if ws.title == sheet_name:
            return ws.id
    raise ValueError(f"Worksheet '{sheet_name}' not found")


def _ok(data: Any = None) -> dict:
    return {"success": True, "data": data}


def _err(msg: Any) -> dict:
    return {"success": False, "error": str(msg)}


# ──────────────────────────── SPREADSHEET OPS ────────────────────────────────

DEFAULT_FOLDER_ID = os.getenv("DEFAULT_FOLDER_ID", "")


def create_spreadsheet(title: str, share_with_email: str | None = None, folder_id: str | None = None) -> dict:
    try:
        gc = get_gc()
        target_folder = folder_id or DEFAULT_FOLDER_ID
        sh = gc.create(title, folder_id=target_folder)
        if share_with_email:
            sh.share(share_with_email, perm_type="user", role="writer")
        return _ok({
            "spreadsheet_id": sh.id,
            "title": sh.title,
            "url": sh.url,
            "folder_id": target_folder,
            "shared_with": share_with_email,
        })
    except Exception as e:
        return _err(e)


def list_spreadsheets(max_results: int = 30) -> dict:
    try:
        gc = get_gc()
        files = gc.list_spreadsheet_files()
        result = [
            {
                "id": f["id"],
                "title": f["name"],
                "url": f"https://docs.google.com/spreadsheets/d/{f['id']}",
            }
            for f in files[:max_results]
        ]
        return _ok(result)
    except Exception as e:
        return _err(e)


def get_spreadsheet_info(spreadsheet_id: str) -> dict:
    try:
        gc = get_gc()
        sh = gc.open_by_key(spreadsheet_id)
        sheets = [
            {"title": ws.title, "sheet_id": ws.id, "rows": ws.row_count, "cols": ws.col_count}
            for ws in sh.worksheets()
        ]
        return _ok({"title": sh.title, "url": sh.url, "sheets": sheets})
    except Exception as e:
        return _err(e)


# ──────────────────────────── WORKSHEET OPS ──────────────────────────────────

def create_worksheet(spreadsheet_id: str, title: str, rows: int = 1000, cols: int = 26) -> dict:
    try:
        gc = get_gc()
        sh = gc.open_by_key(spreadsheet_id)
        ws = sh.add_worksheet(title=title, rows=rows, cols=cols)
        return _ok({"sheet_id": ws.id, "title": ws.title})
    except Exception as e:
        return _err(e)


def delete_worksheet(spreadsheet_id: str, sheet_name: str) -> dict:
    try:
        gc = get_gc()
        sh = gc.open_by_key(spreadsheet_id)
        ws = sh.worksheet(sheet_name)
        sh.del_worksheet(ws)
        return _ok(f"Worksheet '{sheet_name}' deleted")
    except Exception as e:
        return _err(e)


def rename_worksheet(spreadsheet_id: str, old_name: str, new_name: str) -> dict:
    try:
        gc = get_gc()
        sh = gc.open_by_key(spreadsheet_id)
        ws = sh.worksheet(old_name)
        ws.update_title(new_name)
        return _ok(f"Renamed '{old_name}' to '{new_name}'")
    except Exception as e:
        return _err(e)


# ──────────────────────────── DATA OPS ───────────────────────────────────────

def read_data(spreadsheet_id: str, sheet_name: str, range_notation: str = "") -> dict:
    try:
        gc = get_gc()
        sh = gc.open_by_key(spreadsheet_id)
        ws = sh.worksheet(sheet_name)
        values = ws.get(range_notation) if range_notation else ws.get_all_values()
        return _ok({"values": values, "rows": len(values), "cols": len(values[0]) if values else 0})
    except Exception as e:
        return _err(e)


def write_data(
    spreadsheet_id: str,
    sheet_name: str,
    range_notation: str,
    values: list,
    raw: bool = False,
) -> dict:
    try:
        gc = get_gc()
        sh = gc.open_by_key(spreadsheet_id)
        ws = sh.worksheet(sheet_name)
        option = "RAW" if raw else "USER_ENTERED"
        ws.update(values=values, range_name=range_notation, value_input_option=option)
        return _ok(f"Written {len(values)} rows to {range_notation}")
    except Exception as e:
        return _err(e)


def append_rows(spreadsheet_id: str, sheet_name: str, values: list, raw: bool = False) -> dict:
    try:
        gc = get_gc()
        sh = gc.open_by_key(spreadsheet_id)
        ws = sh.worksheet(sheet_name)
        option = "RAW" if raw else "USER_ENTERED"
        ws.append_rows(values, value_input_option=option)
        return _ok(f"Appended {len(values)} rows")
    except Exception as e:
        return _err(e)


def clear_range(spreadsheet_id: str, sheet_name: str, range_notation: str = "") -> dict:
    try:
        gc = get_gc()
        sh = gc.open_by_key(spreadsheet_id)
        ws = sh.worksheet(sheet_name)
        if range_notation:
            ws.batch_clear([range_notation])
        else:
            ws.clear()
        return _ok("Cleared")
    except Exception as e:
        return _err(e)


# ──────────────────────────── FORMATTING ─────────────────────────────────────

def format_cells(
    spreadsheet_id: str,
    sheet_name: str,
    range_notation: str,
    background_color: str | None = None,
    text_color: str | None = None,
    bold: bool | None = None,
    italic: bool | None = None,
    font_size: int | None = None,
    font_family: str | None = None,
    horizontal_alignment: str | None = None,
    vertical_alignment: str | None = None,
    wrap_strategy: str | None = None,
    number_format_pattern: str | None = None,
    number_format_type: str | None = None,
    border_style: str | None = None,
    border_color: str = "#000000",
    border_sides: list | None = None,
) -> dict:
    try:
        gc = get_gc()
        sh = gc.open_by_key(spreadsheet_id)
        ws_id = _get_ws_id(sh, sheet_name)
        grid_range = _range_to_grid(range_notation, ws_id)

        fmt: dict = {}
        fields: list[str] = []

        if background_color:
            fmt["backgroundColor"] = hex_to_rgb(background_color)
            fields.append("userEnteredFormat.backgroundColor")

        tf: dict = {}
        tf_fields: list[str] = []
        if text_color:
            tf["foregroundColor"] = hex_to_rgb(text_color)
            tf_fields.append("foregroundColor")
        if bold is not None:
            tf["bold"] = bold
            tf_fields.append("bold")
        if italic is not None:
            tf["italic"] = italic
            tf_fields.append("italic")
        if font_size:
            tf["fontSize"] = font_size
            tf_fields.append("fontSize")
        if font_family:
            tf["fontFamily"] = font_family
            tf_fields.append("fontFamily")
        if tf_fields:
            fmt["textFormat"] = tf
            fields.extend(f"userEnteredFormat.textFormat.{f}" for f in tf_fields)

        if horizontal_alignment:
            fmt["horizontalAlignment"] = horizontal_alignment.upper()
            fields.append("userEnteredFormat.horizontalAlignment")
        if vertical_alignment:
            fmt["verticalAlignment"] = vertical_alignment.upper()
            fields.append("userEnteredFormat.verticalAlignment")
        if wrap_strategy:
            fmt["wrapStrategy"] = wrap_strategy.upper()
            fields.append("userEnteredFormat.wrapStrategy")

        if number_format_pattern:
            fmt["numberFormat"] = {
                "type": (number_format_type or "NUMBER").upper(),
                "pattern": number_format_pattern,
            }
            fields.append("userEnteredFormat.numberFormat")

        if border_style:
            sides = [s.upper() for s in (border_sides or ["ALL"])]
            # Expand OUTER shortcut
            if "OUTER" in sides:
                sides = ["TOP", "BOTTOM", "LEFT", "RIGHT"]
            bdr = {
                "style": border_style.upper(),
                "colorStyle": {"rgbColor": hex_to_rgb(border_color)},
            }
            borders = {}
            for side in ["top", "bottom", "left", "right"]:
                if "ALL" in sides or side.upper() in sides:
                    borders[side] = bdr
            if borders:
                fmt["borders"] = borders
                fields.append("userEnteredFormat.borders")

        if not fields:
            return _err("No format options specified")

        sh.batch_update({
            "requests": [{
                "repeatCell": {
                    "range": grid_range,
                    "cell": {"userEnteredFormat": fmt},
                    "fields": ",".join(fields),
                }
            }]
        })
        return _ok(f"Formatted {range_notation}")
    except Exception as e:
        return _err(e)


def set_dimensions(
    spreadsheet_id: str,
    sheet_name: str,
    col_widths: dict | None = None,
    row_heights: dict | None = None,
    auto_resize_cols: list | None = None,
) -> dict:
    """
    col_widths: {'A': 150, 'B': 200} — letter or 0-based index as string
    row_heights: {'1': 40} — 1-based row number as string
    auto_resize_cols: ['A', 'B', 'C']
    """
    try:
        gc = get_gc()
        sh = gc.open_by_key(spreadsheet_id)
        ws_id = _get_ws_id(sh, sheet_name)
        requests = []

        if col_widths:
            for col_key, width in col_widths.items():
                col_idx = _col_to_idx(col_key) if str(col_key).isalpha() else int(col_key)
                requests.append({
                    "updateDimensionProperties": {
                        "range": {
                            "sheetId": ws_id,
                            "dimension": "COLUMNS",
                            "startIndex": col_idx,
                            "endIndex": col_idx + 1,
                        },
                        "properties": {"pixelSize": int(width)},
                        "fields": "pixelSize",
                    }
                })

        if row_heights:
            for row_key, height in row_heights.items():
                row_idx = int(row_key) - 1
                requests.append({
                    "updateDimensionProperties": {
                        "range": {
                            "sheetId": ws_id,
                            "dimension": "ROWS",
                            "startIndex": row_idx,
                            "endIndex": row_idx + 1,
                        },
                        "properties": {"pixelSize": int(height)},
                        "fields": "pixelSize",
                    }
                })

        if auto_resize_cols:
            indices = [_col_to_idx(c) if str(c).isalpha() else int(c) for c in auto_resize_cols]
            requests.append({
                "autoResizeDimensions": {
                    "dimensions": {
                        "sheetId": ws_id,
                        "dimension": "COLUMNS",
                        "startIndex": min(indices),
                        "endIndex": max(indices) + 1,
                    }
                }
            })

        if requests:
            sh.batch_update({"requests": requests})
        return _ok("Dimensions updated")
    except Exception as e:
        return _err(e)


def freeze_panes(
    spreadsheet_id: str,
    sheet_name: str,
    frozen_rows: int = 0,
    frozen_cols: int = 0,
) -> dict:
    try:
        gc = get_gc()
        sh = gc.open_by_key(spreadsheet_id)
        ws_id = _get_ws_id(sh, sheet_name)
        sh.batch_update({
            "requests": [{
                "updateSheetProperties": {
                    "properties": {
                        "sheetId": ws_id,
                        "gridProperties": {
                            "frozenRowCount": frozen_rows,
                            "frozenColumnCount": frozen_cols,
                        },
                    },
                    "fields": "gridProperties.frozenRowCount,gridProperties.frozenColumnCount",
                }
            }]
        })
        return _ok(f"Frozen {frozen_rows} rows, {frozen_cols} cols")
    except Exception as e:
        return _err(e)


def merge_cells(
    spreadsheet_id: str,
    sheet_name: str,
    range_notation: str,
    merge_type: str = "MERGE_ALL",
) -> dict:
    try:
        gc = get_gc()
        sh = gc.open_by_key(spreadsheet_id)
        ws_id = _get_ws_id(sh, sheet_name)
        sh.batch_update({
            "requests": [{
                "mergeCells": {
                    "range": _range_to_grid(range_notation, ws_id),
                    "mergeType": merge_type.upper(),
                }
            }]
        })
        return _ok(f"Merged {range_notation}")
    except Exception as e:
        return _err(e)


# ──────────────────────────── CHARTS ─────────────────────────────────────────

def add_chart(
    spreadsheet_id: str,
    sheet_name: str,
    data_range: str,
    chart_type: str = "COLUMN",
    title: str = "",
    position_row: int = 0,
    position_col: int = 0,
    width: int = 600,
    height: int = 400,
    headers_in_first_row: bool = True,
) -> dict:
    """
    data_range: first column = labels/X-axis, subsequent columns = series.
    For PIE charts: 2 columns (labels + values).
    """
    try:
        gc = get_gc()
        sh = gc.open_by_key(spreadsheet_id)
        ws_id = _get_ws_id(sh, sheet_name)

        parts = data_range.split(":")
        sr, sc = _parse_cell(parts[0])
        er, ec = _parse_cell(parts[1]) if len(parts) > 1 else (sr, sc)

        base_range = {
            "sheetId": ws_id,
            "startRowIndex": sr,
            "endRowIndex": er + 1,
        }

        ct = chart_type.upper()

        if ct == "PIE":
            spec = {
                "title": title,
                "pieChart": {
                    "legendPosition": "RIGHT_LEGEND",
                    "domain": {
                        "sourceRange": {"sources": [{**base_range, "startColumnIndex": sc, "endColumnIndex": sc + 1}]}
                    },
                    "series": {
                        "sourceRange": {"sources": [{**base_range, "startColumnIndex": sc + 1, "endColumnIndex": sc + 2}]}
                    },
                    "threeDimensional": False,
                },
            }
        else:
            domains = [{
                "domain": {
                    "sourceRange": {"sources": [{**base_range, "startColumnIndex": sc, "endColumnIndex": sc + 1}]}
                }
            }]
            series = [
                {
                    "series": {
                        "sourceRange": {"sources": [{**base_range, "startColumnIndex": i, "endColumnIndex": i + 1}]}
                    },
                    "targetAxis": "LEFT_AXIS",
                }
                for i in range(sc + 1, ec + 1)
            ]
            spec = {
                "title": title,
                "basicChart": {
                    "chartType": ct,
                    "legendPosition": "BOTTOM_LEGEND",
                    "headerCount": 1 if headers_in_first_row else 0,
                    "domains": domains,
                    "series": series,
                },
            }

        sh.batch_update({
            "requests": [{
                "addChart": {
                    "chart": {
                        "spec": spec,
                        "position": {
                            "overlayPosition": {
                                "anchorCell": {
                                    "sheetId": ws_id,
                                    "rowIndex": position_row,
                                    "columnIndex": position_col,
                                },
                                "widthPixels": width,
                                "heightPixels": height,
                            }
                        },
                    }
                }
            }]
        })
        return _ok(f"Chart '{title}' added at row={position_row}, col={position_col}")
    except Exception as e:
        return _err(e)


# ──────────────────────────── CONDITIONAL FORMATTING ─────────────────────────

def add_conditional_formatting(
    spreadsheet_id: str,
    sheet_name: str,
    range_notation: str,
    rule_type: str,
    condition_type: str | None = None,
    condition_value: str | None = None,
    format_background: str | None = None,
    format_text_color: str | None = None,
    min_color: str | None = None,
    mid_color: str | None = None,
    max_color: str | None = None,
) -> dict:
    """
    rule_type: 'SINGLE_COLOR' or 'COLOR_SCALE'
    SINGLE_COLOR conditions: NUMBER_GREATER, NUMBER_LESS, NUMBER_EQ, NUMBER_NOT_EQ,
      NUMBER_BETWEEN, TEXT_CONTAINS, TEXT_EQ, BLANK, NOT_BLANK
    COLOR_SCALE: provide min_color + max_color (+ optional mid_color)
    """
    try:
        gc = get_gc()
        sh = gc.open_by_key(spreadsheet_id)
        ws_id = _get_ws_id(sh, sheet_name)
        grid_range = _range_to_grid(range_notation, ws_id)

        if rule_type.upper() == "COLOR_SCALE":
            rule_obj: dict = {
                "ranges": [grid_range],
                "colorScaleRule": {
                    "minpoint": {
                        "colorStyle": {"rgbColor": hex_to_rgb(min_color or "#F4CCCC")},
                        "type": "MIN",
                    },
                    "maxpoint": {
                        "colorStyle": {"rgbColor": hex_to_rgb(max_color or "#B7E1CD")},
                        "type": "MAX",
                    },
                },
            }
            if mid_color:
                rule_obj["colorScaleRule"]["midpoint"] = {
                    "colorStyle": {"rgbColor": hex_to_rgb(mid_color)},
                    "type": "PERCENTILE",
                    "value": "50",
                }
        else:  # SINGLE_COLOR
            cond: dict = {"type": condition_type or "NOT_BLANK"}
            if condition_value is not None:
                cond["values"] = [{"userEnteredValue": str(condition_value)}]

            cell_fmt: dict = {}
            if format_background:
                cell_fmt["backgroundColor"] = hex_to_rgb(format_background)
            if format_text_color:
                cell_fmt["textFormat"] = {"foregroundColor": hex_to_rgb(format_text_color)}

            rule_obj = {
                "ranges": [grid_range],
                "booleanRule": {"condition": cond, "format": cell_fmt},
            }

        sh.batch_update({
            "requests": [{"addConditionalFormatRule": {"rule": rule_obj, "index": 0}}]
        })
        return _ok("Conditional formatting added")
    except Exception as e:
        return _err(e)


# ──────────────────────────── SORT & FILTER ──────────────────────────────────

def sort_range(
    spreadsheet_id: str,
    sheet_name: str,
    range_notation: str,
    sort_column_index: int = 0,
    ascending: bool = True,
) -> dict:
    try:
        gc = get_gc()
        sh = gc.open_by_key(spreadsheet_id)
        ws_id = _get_ws_id(sh, sheet_name)
        grid_range = _range_to_grid(range_notation, ws_id)
        abs_col = grid_range["startColumnIndex"] + sort_column_index
        sh.batch_update({
            "requests": [{
                "sortRange": {
                    "range": grid_range,
                    "sortSpecs": [{
                        "dimensionIndex": abs_col,
                        "sortOrder": "ASCENDING" if ascending else "DESCENDING",
                    }],
                }
            }]
        })
        return _ok(f"Sorted by column index {sort_column_index}")
    except Exception as e:
        return _err(e)


def add_filter(spreadsheet_id: str, sheet_name: str, range_notation: str) -> dict:
    try:
        gc = get_gc()
        sh = gc.open_by_key(spreadsheet_id)
        ws_id = _get_ws_id(sh, sheet_name)
        sh.batch_update({
            "requests": [{
                "setBasicFilter": {
                    "filter": {"range": _range_to_grid(range_notation, ws_id)}
                }
            }]
        })
        return _ok(f"Filter added to {range_notation}")
    except Exception as e:
        return _err(e)


# ──────────────────────────── EXTERNAL DATA ──────────────────────────────────

def fetch_http(
    url: str,
    method: str = "GET",
    headers: dict | None = None,
    body: Any = None,
    timeout: int = 30,
) -> dict:
    try:
        resp = http_requests.request(
            method=method.upper(),
            url=url,
            headers=headers or {},
            json=body if isinstance(body, (dict, list)) else None,
            data=body if isinstance(body, str) else None,
            timeout=timeout,
        )
        resp.raise_for_status()
        try:
            return _ok({"status": resp.status_code, "data": resp.json()})
        except Exception:
            return _ok({"status": resp.status_code, "data": resp.text[:8000]})
    except Exception as e:
        return _err(e)


# ──────────────────────────── TOOL DEFINITIONS ───────────────────────────────

TOOLS = [
    {
        "name": "create_spreadsheet",
        "description": "Create a new Google Spreadsheet. Returns spreadsheet_id and URL. Optionally share with an email (writer access).",
        "input_schema": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "share_with_email": {"type": "string", "description": "Email to share with as writer"},
            },
            "required": ["title"],
        },
    },
    {
        "name": "list_spreadsheets",
        "description": "List all Google Spreadsheets accessible by the service account.",
        "input_schema": {
            "type": "object",
            "properties": {
                "max_results": {"type": "integer", "default": 30},
            },
        },
    },
    {
        "name": "get_spreadsheet_info",
        "description": "Get title, URL and list of worksheets for a spreadsheet.",
        "input_schema": {
            "type": "object",
            "properties": {
                "spreadsheet_id": {"type": "string"},
            },
            "required": ["spreadsheet_id"],
        },
    },
    {
        "name": "create_worksheet",
        "description": "Add a new worksheet (tab) to an existing spreadsheet.",
        "input_schema": {
            "type": "object",
            "properties": {
                "spreadsheet_id": {"type": "string"},
                "title": {"type": "string"},
                "rows": {"type": "integer", "default": 1000},
                "cols": {"type": "integer", "default": 26},
            },
            "required": ["spreadsheet_id", "title"],
        },
    },
    {
        "name": "delete_worksheet",
        "description": "Delete a worksheet from a spreadsheet.",
        "input_schema": {
            "type": "object",
            "properties": {
                "spreadsheet_id": {"type": "string"},
                "sheet_name": {"type": "string"},
            },
            "required": ["spreadsheet_id", "sheet_name"],
        },
    },
    {
        "name": "rename_worksheet",
        "description": "Rename a worksheet.",
        "input_schema": {
            "type": "object",
            "properties": {
                "spreadsheet_id": {"type": "string"},
                "old_name": {"type": "string"},
                "new_name": {"type": "string"},
            },
            "required": ["spreadsheet_id", "old_name", "new_name"],
        },
    },
    {
        "name": "read_data",
        "description": "Read data from a worksheet. Returns 2D array. Leave range_notation empty to read all data.",
        "input_schema": {
            "type": "object",
            "properties": {
                "spreadsheet_id": {"type": "string"},
                "sheet_name": {"type": "string"},
                "range_notation": {"type": "string", "description": "A1 notation like 'A1:E10', or empty for all"},
            },
            "required": ["spreadsheet_id", "sheet_name"],
        },
    },
    {
        "name": "write_data",
        "description": "Write a 2D array of values to a worksheet range. Supports formulas (USER_ENTERED mode by default).",
        "input_schema": {
            "type": "object",
            "properties": {
                "spreadsheet_id": {"type": "string"},
                "sheet_name": {"type": "string"},
                "range_notation": {"type": "string", "description": "Top-left cell like 'A1'"},
                "values": {
                    "type": "array",
                    "items": {"type": "array"},
                    "description": "2D array: [[row1col1, row1col2], [row2col1, ...]]",
                },
                "raw": {"type": "boolean", "default": False, "description": "True = don't parse formulas"},
            },
            "required": ["spreadsheet_id", "sheet_name", "range_notation", "values"],
        },
    },
    {
        "name": "append_rows",
        "description": "Append rows after the last row with data in a worksheet.",
        "input_schema": {
            "type": "object",
            "properties": {
                "spreadsheet_id": {"type": "string"},
                "sheet_name": {"type": "string"},
                "values": {"type": "array", "items": {"type": "array"}},
            },
            "required": ["spreadsheet_id", "sheet_name", "values"],
        },
    },
    {
        "name": "clear_range",
        "description": "Clear data from a range or the entire worksheet.",
        "input_schema": {
            "type": "object",
            "properties": {
                "spreadsheet_id": {"type": "string"},
                "sheet_name": {"type": "string"},
                "range_notation": {"type": "string", "description": "A1 notation or empty to clear all"},
            },
            "required": ["spreadsheet_id", "sheet_name"],
        },
    },
    {
        "name": "format_cells",
        "description": (
            "Format a range of cells. Can set background color, text color, bold/italic, "
            "font size, alignment, borders, number format, wrap strategy. "
            "Only updates the fields you specify — other existing formatting is preserved."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "spreadsheet_id": {"type": "string"},
                "sheet_name": {"type": "string"},
                "range_notation": {"type": "string", "description": "e.g. 'A1:E1'"},
                "background_color": {"type": "string", "description": "Hex color, e.g. '#1F4E79'"},
                "text_color": {"type": "string", "description": "Hex color, e.g. '#FFFFFF'"},
                "bold": {"type": "boolean"},
                "italic": {"type": "boolean"},
                "font_size": {"type": "integer"},
                "font_family": {"type": "string", "description": "e.g. 'Arial', 'Roboto', 'Calibri'"},
                "horizontal_alignment": {"type": "string", "enum": ["LEFT", "CENTER", "RIGHT"]},
                "vertical_alignment": {"type": "string", "enum": ["TOP", "MIDDLE", "BOTTOM"]},
                "wrap_strategy": {"type": "string", "enum": ["OVERFLOW_CELL", "CLIP", "WRAP"]},
                "number_format_pattern": {
                    "type": "string",
                    "description": "e.g. '#,##0.00', '0.00%', '$#,##0.00', 'DD.MM.YYYY'",
                },
                "number_format_type": {
                    "type": "string",
                    "enum": ["TEXT", "NUMBER", "PERCENT", "CURRENCY", "DATE", "TIME", "DATE_TIME"],
                },
                "border_style": {
                    "type": "string",
                    "enum": ["SOLID", "SOLID_MEDIUM", "SOLID_THICK", "DASHED", "DOTTED", "NONE"],
                },
                "border_color": {"type": "string", "description": "Hex color for borders"},
                "border_sides": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "['ALL'] or ['OUTER'] or ['TOP','BOTTOM'] etc.",
                },
            },
            "required": ["spreadsheet_id", "sheet_name", "range_notation"],
        },
    },
    {
        "name": "set_dimensions",
        "description": "Set column widths, row heights, or auto-resize columns to fit content.",
        "input_schema": {
            "type": "object",
            "properties": {
                "spreadsheet_id": {"type": "string"},
                "sheet_name": {"type": "string"},
                "col_widths": {
                    "type": "object",
                    "description": "Column letter -> pixels, e.g. {'A': 150, 'B': 200}",
                },
                "row_heights": {
                    "type": "object",
                    "description": "Row number string -> pixels, e.g. {'1': 40, '2': 25}",
                },
                "auto_resize_cols": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Column letters to auto-resize, e.g. ['A','B','C']",
                },
            },
            "required": ["spreadsheet_id", "sheet_name"],
        },
    },
    {
        "name": "freeze_panes",
        "description": "Freeze rows and/or columns so they stay visible while scrolling.",
        "input_schema": {
            "type": "object",
            "properties": {
                "spreadsheet_id": {"type": "string"},
                "sheet_name": {"type": "string"},
                "frozen_rows": {"type": "integer", "default": 1},
                "frozen_cols": {"type": "integer", "default": 0},
            },
            "required": ["spreadsheet_id", "sheet_name"],
        },
    },
    {
        "name": "merge_cells",
        "description": "Merge cells in a range.",
        "input_schema": {
            "type": "object",
            "properties": {
                "spreadsheet_id": {"type": "string"},
                "sheet_name": {"type": "string"},
                "range_notation": {"type": "string"},
                "merge_type": {
                    "type": "string",
                    "enum": ["MERGE_ALL", "MERGE_COLUMNS", "MERGE_ROWS"],
                    "default": "MERGE_ALL",
                },
            },
            "required": ["spreadsheet_id", "sheet_name", "range_notation"],
        },
    },
    {
        "name": "add_chart",
        "description": (
            "Add a chart to a worksheet. "
            "data_range: first column = X-axis labels, subsequent columns = data series. "
            "For PIE charts: column 1 = labels, column 2 = values."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "spreadsheet_id": {"type": "string"},
                "sheet_name": {"type": "string"},
                "data_range": {"type": "string", "description": "e.g. 'A1:D10'"},
                "chart_type": {
                    "type": "string",
                    "enum": ["LINE", "BAR", "COLUMN", "PIE", "AREA", "SCATTER"],
                    "default": "COLUMN",
                },
                "title": {"type": "string"},
                "position_row": {"type": "integer", "default": 0, "description": "0-indexed row for chart anchor"},
                "position_col": {"type": "integer", "default": 0, "description": "0-indexed column for chart anchor"},
                "width": {"type": "integer", "default": 600},
                "height": {"type": "integer", "default": 400},
                "headers_in_first_row": {"type": "boolean", "default": True},
            },
            "required": ["spreadsheet_id", "sheet_name", "data_range"],
        },
    },
    {
        "name": "add_conditional_formatting",
        "description": (
            "Highlight cells based on values. "
            "rule_type='COLOR_SCALE': gradient from min_color to max_color. "
            "rule_type='SINGLE_COLOR': highlight cells matching a condition."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "spreadsheet_id": {"type": "string"},
                "sheet_name": {"type": "string"},
                "range_notation": {"type": "string"},
                "rule_type": {"type": "string", "enum": ["SINGLE_COLOR", "COLOR_SCALE"]},
                "condition_type": {
                    "type": "string",
                    "description": "For SINGLE_COLOR: NUMBER_GREATER, NUMBER_LESS, NUMBER_EQ, TEXT_CONTAINS, BLANK, NOT_BLANK, etc.",
                },
                "condition_value": {"type": "string"},
                "format_background": {"type": "string", "description": "Hex background color"},
                "format_text_color": {"type": "string", "description": "Hex text color"},
                "min_color": {"type": "string", "description": "For COLOR_SCALE min value hex color"},
                "mid_color": {"type": "string", "description": "For COLOR_SCALE midpoint hex color"},
                "max_color": {"type": "string", "description": "For COLOR_SCALE max value hex color"},
            },
            "required": ["spreadsheet_id", "sheet_name", "range_notation", "rule_type"],
        },
    },
    {
        "name": "sort_range",
        "description": "Sort data in a range by a specific column.",
        "input_schema": {
            "type": "object",
            "properties": {
                "spreadsheet_id": {"type": "string"},
                "sheet_name": {"type": "string"},
                "range_notation": {"type": "string"},
                "sort_column_index": {
                    "type": "integer",
                    "default": 0,
                    "description": "0-based column index within the range",
                },
                "ascending": {"type": "boolean", "default": True},
            },
            "required": ["spreadsheet_id", "sheet_name", "range_notation"],
        },
    },
    {
        "name": "add_filter",
        "description": "Add auto-filter dropdowns to column headers in a range.",
        "input_schema": {
            "type": "object",
            "properties": {
                "spreadsheet_id": {"type": "string"},
                "sheet_name": {"type": "string"},
                "range_notation": {"type": "string"},
            },
            "required": ["spreadsheet_id", "sheet_name", "range_notation"],
        },
    },
    {
        "name": "fetch_http",
        "description": "Fetch data from an external URL or API. Returns JSON or text (first 8000 chars).",
        "input_schema": {
            "type": "object",
            "properties": {
                "url": {"type": "string"},
                "method": {"type": "string", "enum": ["GET", "POST", "PUT", "DELETE"], "default": "GET"},
                "headers": {"type": "object", "description": "HTTP headers dict"},
                "body": {"description": "Request body (JSON object/array or plain string)"},
                "timeout": {"type": "integer", "default": 30},
            },
            "required": ["url"],
        },
    },
]


# ──────────────────────────── DISPATCHER ─────────────────────────────────────

_TOOL_MAP = {
    "create_spreadsheet": create_spreadsheet,
    "list_spreadsheets": list_spreadsheets,
    "get_spreadsheet_info": get_spreadsheet_info,
    "create_worksheet": create_worksheet,
    "delete_worksheet": delete_worksheet,
    "rename_worksheet": rename_worksheet,
    "read_data": read_data,
    "write_data": write_data,
    "append_rows": append_rows,
    "clear_range": clear_range,
    "format_cells": format_cells,
    "set_dimensions": set_dimensions,
    "freeze_panes": freeze_panes,
    "merge_cells": merge_cells,
    "add_chart": add_chart,
    "add_conditional_formatting": add_conditional_formatting,
    "sort_range": sort_range,
    "add_filter": add_filter,
    "fetch_http": fetch_http,
}


def execute_tool(name: str, args: dict) -> dict:
    fn = _TOOL_MAP.get(name)
    if fn is None:
        return _err(f"Unknown tool: {name}")
    try:
        return fn(**args)
    except TypeError as e:
        return _err(f"Bad arguments for {name}: {e}")
