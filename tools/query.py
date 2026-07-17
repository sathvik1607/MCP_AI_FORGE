"""
Tool group: get_db_schema + run_db_query — the foundation of the HR MCP server.

These two tools give the client everything it needs to answer any HR question:
read the schema, write SQL, run it. Higher-level tools (dashboards, reports)
build on top by calling adapters.query.run_query internally.

To add a new tool group, copy this file's `register(mcp)` pattern into
tools/<name>.py and call its register() from server.py.
"""
from mcp.server.fastmcp import FastMCP

import adapters.query as _adapter


def register(mcp: FastMCP) -> None:

    @mcp.tool()
    def get_db_schema() -> dict:
        """
        Return the hr_db schema so you can write accurate SQL.

        Call this ONCE before writing any SQL. It lists every table, its grain,
        all columns, the join keys between tables, and the data-specific pitfalls
        (money-in-lakhs, month text sorting, snapshot age/tenure).

        After reading it, write a MySQL SELECT and call run_db_query.
        """
        return _adapter.get_schema()

    @mcp.tool()
    def run_db_query(sql: str) -> dict:
        """
        Execute a read-only SELECT/WITH query against hr_db and return the rows.

        Call get_db_schema first so column and table names are correct.

        Rules:
        - Only SELECT / WITH queries run; writes and DDL are rejected.
        - Results are capped at 500 rows (truncated=true if more exist).
        - On error, read the message, fix the SQL, and call again.

        Returns: columns, rows (list of dicts), row_count, truncated, error.

        Args:
            sql: A valid MySQL SELECT statement.
        """
        return _adapter.run_query(sql)
