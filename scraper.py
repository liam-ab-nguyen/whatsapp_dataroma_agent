"""
Scrapes dataroma.com for superinvestor holdings data on a given ticker.

Main page used: https://www.dataroma.com/m/stock.php?sym=TICKER
This page contains:
  - Sector
  - Ownership count / rank / % of all portfolios
  - Hold price
  - Insider buy/sell totals (last 6 months)
  - A table of superinvestors holding the stock, with % of their portfolio,
    recent activity (Add/Reduce %), shares, and value
"""

import requests
import pandas as pd
from io import StringIO

BASE_URL = "https://www.dataroma.com/m/stock.php"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}


class DataromaError(Exception):
    pass


def fetch_stock_page(ticker: str) -> str:
    url = BASE_URL
    params = {"sym": ticker.upper()}
    resp = requests.get(url, params=params, headers=HEADERS, timeout=15)
    if resp.status_code != 200:
        raise DataromaError(
            f"Dataroma returned status {resp.status_code} for ticker {ticker}"
        )
    return resp.text


def parse_stock_page(html: str, ticker: str) -> dict:
    """
    Parses the raw HTML of a dataroma stock.php page into structured data.
    """
    tables = pd.read_html(StringIO(html))

    if not tables:
        raise DataromaError(f"No data tables found on Dataroma for {ticker}. "
                             "This company may not be tracked by any superinvestor.")

    # The holdings table is the one containing a "Portfolio Manager" column.
    holdings_df = None
    for t in tables:
        cols = [str(c) for c in t.columns]
        if any("Portfolio Manager" in c for c in cols):
            holdings_df = t
            break

    if holdings_df is None or holdings_df.empty:
        raise DataromaError(
            f"'{ticker}' does not appear to be held by any tracked superinvestor on Dataroma."
        )

    # Clean up column names
    holdings_df.columns = [str(c).strip() for c in holdings_df.columns]

    # Try to extract company name / sector / summary stats from the raw HTML text
    import re
    company_name_match = re.search(r"<h1[^>]*>(.*?)</h1>", html, re.IGNORECASE | re.DOTALL)
    company_name = re.sub(r"<.*?>", "", company_name_match.group(1)).strip() if company_name_match else ticker

    sector_match = re.search(r"Sector:.*?<[^>]*>\s*([^<]+)", html, re.IGNORECASE)
    sector = sector_match.group(1).strip() if sector_match else "N/A"

    ownership_count_match = re.search(r"Ownership count:.*?(\d+)", html, re.IGNORECASE | re.DOTALL)
    ownership_count = ownership_count_match.group(1) if ownership_count_match else "N/A"

    ownership_rank_match = re.search(r"Ownership rank:.*?(\d+)", html, re.IGNORECASE | re.DOTALL)
    ownership_rank = ownership_rank_match.group(1) if ownership_rank_match else "N/A"

    pct_portfolios_match = re.search(r"% of all portfolios:.*?([\d.]+%)", html, re.IGNORECASE | re.DOTALL)
    pct_portfolios = pct_portfolios_match.group(1) if pct_portfolios_match else "N/A"

    hold_price_match = re.search(r"Hold Price.*?\$?([\d,.]+)", html, re.IGNORECASE | re.DOTALL)
    hold_price = hold_price_match.group(1) if hold_price_match else "N/A"

    # Convert holdings table to a clean list of dicts, dropping fully-empty rows
    holdings_df = holdings_df.dropna(how="all")
    holdings_records = holdings_df.to_dict(orient="records")

    return {
        "ticker": ticker.upper(),
        "company_name": company_name,
        "sector": sector,
        "ownership_count": ownership_count,
        "ownership_rank": ownership_rank,
        "pct_of_all_portfolios": pct_portfolios,
        "hold_price": hold_price,
        "holdings": holdings_records,
        "source_url": f"{BASE_URL}?sym={ticker.upper()}",
    }


def get_dataroma_data(ticker: str) -> dict:
    html = fetch_stock_page(ticker)
    return parse_stock_page(html, ticker)


if __name__ == "__main__":
    import json
    data = get_dataroma_data("AAPL")
    print(json.dumps(data, indent=2, default=str))
