# Google Sheets Automation Agent

AI-powered agent for creating, formatting, and automating Google Sheets using Claude Code Agent SDK and MCP (Model Context Protocol).

## Features

19 automation tools accessible via MCP stdio server:

- **Spreadsheet management**: create, list, get info
- **Worksheet operations**: create, delete, rename tabs
- **Data operations**: read, write, append rows, clear range
- **Formatting**: background/text colors, bold/italic, fonts, alignment, borders, number formats, wrap strategy
- **Layout**: set column widths, row heights, auto-resize, freeze panes, merge cells
- **Charts**: LINE, BAR, COLUMN, PIE, AREA, SCATTER with customizable position and size
- **Conditional formatting**: color scales (gradient) and single-color rules (greater than, less than, contains, blank, etc.)
- **Sorting and filtering**: sort by column, add auto-filter dropdowns
- **External data**: fetch data from any URL/API and load into sheets

## Tech Stack

- **[claude-agent-sdk](https://pypi.org/project/claude-agent-sdk/)** -- Claude Code Agent SDK for orchestrating AI agent turns
- **[MCP](https://pypi.org/project/mcp/)** -- Model Context Protocol for exposing tools to the agent
- **[gspread](https://pypi.org/project/gspread/) 6.x** -- Google Sheets API wrapper
- **[google-auth](https://pypi.org/project/google-auth/)** -- Google authentication (Service Account and OAuth2)
- **[python-dotenv](https://pypi.org/project/python-dotenv/)** -- Environment variable management

## Project Structure

```
agent.py              # Interactive chat agent (main entry point)
run_task.py           # Run a single task non-interactively
sheets_mcp_server.py  # MCP stdio server exposing 19 tools
sheets_tools.py       # All tool implementations + Sheets API logic
sheets_helper.py      # Reusable SheetsClient class for other projects
setup_oauth.py        # One-time OAuth2 setup script (optional)
requirements.txt      # Python dependencies
.env.example          # Environment variable template
```

## Setup

### 1. Clone and install dependencies

```bash
git clone https://github.com/NikitaaSokolov/google-sheets-agent.git
cd google-sheets-agent
pip install -r requirements.txt
```

### 2. Create a Google Cloud Service Account

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Create a new project (or select an existing one)
3. Enable the **Google Sheets API** and **Google Drive API**
4. Go to **IAM & Admin > Service Accounts** and create a new service account
5. Create a JSON key and download it as `service_account.json`
6. Place `service_account.json` in the project root

### 3. Configure environment variables

```bash
cp .env.example .env
```

Edit `.env` and fill in your values:

- `GOOGLE_CREDS_FILE` -- path to your service account JSON key
- `GOOGLE_SHEET_ID` -- default spreadsheet ID (optional, the agent can list available sheets)
- `DEFAULT_FOLDER_ID` -- Google Drive folder ID where new spreadsheets are created

### 4. (Optional) OAuth2 setup for personal account

If you want the agent to create spreadsheets under your personal Google account instead of a service account:

```bash
python setup_oauth.py
```

This opens a browser for Google OAuth consent and saves the token locally.

### 5. Run

**Interactive mode:**

```bash
python agent.py
```

**Single task:**

```bash
python run_task.py "Create a spreadsheet with monthly expenses"
```

## Usage Examples

- "Create a new spreadsheet called 'Budget 2025' with columns: Category, January, February, March"
- "Read all data from spreadsheet ID xxx, sheet 'Sheet1'"
- "Format headers with blue background, white bold text, and freeze the first row"
- "Add a PIE chart from columns A and B"
- "Fetch exchange rates from API and write them to a new sheet"

## Authentication

The agent supports two authentication methods:

1. **Service Account** (default) -- place `service_account.json` in the project root. The service account must have access to the target spreadsheets (share them with the service account email).
2. **OAuth2** (optional) -- run `setup_oauth.py` once. The agent will use your personal Google account and can access all your spreadsheets.

## License

MIT
