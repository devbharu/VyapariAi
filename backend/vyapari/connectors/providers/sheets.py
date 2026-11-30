from __future__ import annotations

import re
from urllib.parse import quote

from ..base import Connector, ToolContext, ToolInputError, tool

API = "https://sheets.googleapis.com/v4/spreadsheets"
SHEET_ID = re.compile(r"^[A-Za-z0-9_-]{10,100}$")
A1_RANGE = re.compile(r"^[A-Za-z0-9_ !:$'\-]{1,100}$")
MAX_ROWS, MAX_COLS = 500, 26


def _clean_values(values) -> list[list]:
    if not isinstance(values, list) or not values or len(values) > MAX_ROWS:
        raise ToolInputError(f"values must be 1 to {MAX_ROWS} rows.")
    rows = []
    for row in values:
        if not isinstance(row, list) or len(row) > MAX_COLS:
            raise ToolInputError(f"Each row must be a list of at most {MAX_COLS} cells.")
        rows.append([c if isinstance(c, (int, float, str)) and not isinstance(c, bool) else ("" if c is None else str(c)) for c in row])
    return rows


class SheetsConnector(Connector):
    slug = "google_sheets"
    name = "Google Sheets"
    description = "Export sales and stock to a spreadsheet you own."
    icon = "sheet"
    scopes = ("openid", "email", "https://www.googleapis.com/auth/spreadsheets")

    @staticmethod
    def _target(ctx: ToolContext, args: dict) -> str:
        sheet_id = args.get("spreadsheet_id") or ctx.config.get("default_spreadsheet_id")
        if not sheet_id:
            raise ToolInputError("No spreadsheet yet. Create one first.")
        if not SHEET_ID.match(sheet_id):
            raise ToolInputError("Invalid spreadsheet id.")
        return sheet_id

    @staticmethod
    def _range(args: dict, default: str) -> str:
        rng = args.get("range") or default
        if not A1_RANGE.match(rng):
            raise ToolInputError("Invalid range.")
        return quote(rng, safe="")

    @tool("create_spreadsheet", "Create a new Google Sheet and remember it as the default for exports.",
          {"type": "object", "properties": {"title": {"type": "string"}}, "required": ["title"]},
          keywords=("sheet", "spreadsheet", "excel", "export", "ಶೀಟ್", "शीट"))
    def create_spreadsheet(self, ctx: ToolContext, args: dict) -> dict:
        made = ctx.http.request("POST", API, token=ctx.token, json={"properties": {"title": args["title"][:100]}})
        ctx.save_config({"default_spreadsheet_id": made["spreadsheetId"]})
        return {"summary": f"Created spreadsheet {args['title'][:100]}", "spreadsheet_id": made["spreadsheetId"], "url": made.get("spreadsheetUrl")}

    @tool("append_rows", "Append rows to the end of a sheet. Values are stored as plain data, never formulas.",
          {"type": "object", "properties": {"values": {"type": "array"}, "spreadsheet_id": {"type": "string"}, "range": {"type": "string"}},
           "required": ["values"]}, keywords=("sheet", "spreadsheet", "append", "export", "add rows", "ಶೀಟ್", "शीट"))
    def append_rows(self, ctx: ToolContext, args: dict) -> dict:
        sheet_id, rows = self._target(ctx, args), _clean_values(args["values"])
        rng = self._range(args, "Sheet1!A1")
        ctx.http.request("POST", f"{API}/{sheet_id}/values/{rng}:append", token=ctx.token,
                         params={"valueInputOption": "RAW", "insertDataOption": "INSERT_ROWS"}, json={"values": rows})
        return {"summary": f"Added {len(rows)} rows", "url": f"https://docs.google.com/spreadsheets/d/{sheet_id}"}

    @tool("read_range", "Read cells from a sheet.",
          {"type": "object", "properties": {"range": {"type": "string"}, "spreadsheet_id": {"type": "string"}}, "required": ["range"]},
          read_only=True, keywords=("sheet", "spreadsheet", "read"))
    def read_range(self, ctx: ToolContext, args: dict) -> dict:
        sheet_id = self._target(ctx, args)
        data = ctx.http.request("GET", f"{API}/{sheet_id}/values/{self._range(args, 'Sheet1!A1:Z50')}", token=ctx.token)
        values = data.get("values", [])
        return {"summary": f"{len(values)} rows read", "values": values[:MAX_ROWS]}
