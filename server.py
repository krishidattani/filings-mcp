# /// script
# requires-python = ">=3.10"
# dependencies = ["mcp>=1.2,<2"]
# ///
"""MCP server: gives Claude (Claude Code, Claude Desktop) sourced numbers from SEC filings.

Add to Claude Code:
  claude mcp add filings -- uv run --script /path/to/server.py

Then ask in plain English, e.g.
  "How has contracted AI licensing backlog moved at Reddit and Shutterstock? Cite the filings."
"""
from mcp.server.fastmcp import FastMCP

import filings

mcp = FastMCP("filings")


@mcp.tool()
def lookup_company(ticker: str) -> dict:
    """Resolve a stock ticker (or SEC CIK number) to the SEC company record."""
    return filings.company(ticker)


@mcp.tool()
def find_line_items(ticker: str, keyword: str) -> list[dict]:
    """Search the line items a company reports in its 10-Q/10-K (XBRL tags) by keyword,
    e.g. 'performance obligation', 'deferred revenue', 'licensing'. Use the returned concept in get_metric."""
    return filings.find_concepts(ticker, keyword)


@mcp.tool()
def get_metric(ticker: str, concept: str, taxonomy: str = "us-gaap", since: str = "2023-01-01") -> dict:
    """Quarterly history of one reported line item, each value linked to the filing it came from,
    plus latest, quarter-over-quarter, and year-over-year change."""
    m = filings.metric(ticker, concept, taxonomy)
    m["points"] = [p for p in m["points"] if p["end"] >= since]
    m["change"] = filings.change(m["points"])
    return m


@mcp.tool()
def compare(tickers: list[str], concept: str = filings.BACKLOG, since: str = "2024-01-01") -> list[dict]:
    """Same line item across several companies (default: remaining performance obligations,
    i.e. contracted backlog). Companies that do not report it are flagged, not dropped."""
    return filings.watch(tickers, concept, since)


@mcp.tool()
def screen_backlog(quarter: str = "CY2026Q3", min_backlog: float = 50e6) -> dict:
    """Screen every SEC filer: contracted backlog vs revenue, year over year. Flags companies whose
    backlog is shrinking while revenue still grows (warning) or surging ahead of revenue (upside)."""
    return filings.screen(quarter, min_backlog)


@mcp.tool()
def build_report(tickers: list[str], concept: str = filings.BACKLOG, title: str = "Backlog watch") -> str:
    """Write a one-page HTML report (chart + sourced table) and return its path."""
    from pathlib import Path
    res = filings.watch(tickers, concept)
    return str(filings.report_html(res, title, Path(filings.__file__).parent / "report.html"))


if __name__ == "__main__":
    mcp.run()
