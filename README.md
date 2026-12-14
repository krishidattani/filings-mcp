# Filings MCP

Pull any number a public company reports to the SEC, with the filing it came from, from the command line or as an MCP server any AI agent can call.

Built on SEC EDGAR's free XBRL API: no key, no scraping. Every number carries its source filing, so it can be checked in one click.

## What it does

- `metric`: one reported line item over time (for example, Reddit's remaining performance obligation).
- `find`: search a company's reported line items by keyword.
- `screen`: screen every filer for backlog (RPO) falling while revenue grows, an early warning that future revenue is thinning.
- `backtest.py`: tests the screen against later results.

```bash
python3 filings.py metric RDDT RevenueRemainingPerformanceObligation
python3 filings.py find RDDT "performance obligation"
python3 filings.py watch RDDT GETY SSTK INOD
```

## As an MCP server

```bash
pip install "mcp<2"
python3 server.py
```

Then add it to any MCP client (Claude Code, Claude Desktop and others) to give an agent tools that answer financial questions from primary filings only.
