"""
hr_mcp — MCP server for HR analytics (hr_db).

Base functionality: exposes the HR database to Claude Desktop / any MCP client
through two foundational tools — get_db_schema and run_db_query. Ask a question
in natural language; the client reads the schema, writes SQL, and runs it.

Designed to be extended. To add a tool group (e.g. dashboards, reports):
    1. create tools/<name>.py with a `register(mcp)` function
    2. import it below and call <name>.register(mcp)
That's it — no other wiring needed.

Run:
    python server.py                 # stdio transport (Claude Desktop, local)
    python -m mcp dev server.py      # MCP dev inspector (browser testing)
"""
import builtins
import sys

# Redirect print() to stderr so stray output never corrupts the stdio JSON-RPC
# framing that the MCP transport uses on stdout.
_real_print = builtins.print
def _stderr_print(*args, **kwargs):
    kwargs.setdefault("file", sys.stderr)
    _real_print(*args, **kwargs)
builtins.print = _stderr_print

import config  # MUST be first real import — loads .env + builds the shared engine

from mcp.server.fastmcp import FastMCP

from tools import query as query_tools
# from tools import dashboard as dashboard_tools   # <- add future tool groups here

_INSTRUCTIONS = (
    "You are connected to an HR analytics database (hr_db) covering employees, "
    "attendance & leave, payroll, performance reviews, and attrition/exits. "
    "For ANY question about the HR data: call get_db_schema ONCE to read the "
    "table structure, then write a MySQL SELECT and call run_db_query. If the "
    "query errors, read the message, fix the SQL, and call run_db_query again. "
    "Never guess column names — they are all listed in get_db_schema. "
    "CURRENCY: all monetary values are Indian Rupees (INR). Display amounts with "
    "the ₹ symbol and Indian number grouping, e.g. ₹2,64,947. Note that "
    "annual_ctc_inr_lakhs and last_drawn_ctc_inr_lakhs are in LAKHS (×100000 for "
    "rupees), while payroll columns are already in rupees. "
    "The `month` column is text like 'Jan-2026' — sort it chronologically with "
    "STR_TO_DATE(CONCAT('01-', month), '%d-%b-%Y')."
)

# Module-level server instance — used by stdio and the `mcp dev` inspector.
mcp = FastMCP(name="hr", json_response=True, instructions=_INSTRUCTIONS)

# ── register tool groups ──────────────────────────────────────────────────────
query_tools.register(mcp)
# dashboard_tools.register(mcp)   # <- and here


if __name__ == "__main__":
    mcp.run(transport="stdio")
