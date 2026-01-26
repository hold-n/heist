"""Exchange rate fetching and caching from ECB."""

import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

from db import get_db

ECB_URL = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml"
CACHE_HOURS = 24


def fetch_ecb_rates() -> dict[str, float]:
    """Fetch current exchange rates from ECB XML feed."""
    with urllib.request.urlopen(ECB_URL, timeout=10) as response:
        xml_data = response.read()

    root = ET.fromstring(xml_data)
    # ECB namespace
    ns = {
        "gesmes": "http://www.gesmes.org/xml/2002-08-01",
        "eurofxref": "http://www.ecb.int/vocabulary/2002-08-01/eurofxref",
    }

    rates = {"EUR": 1.0}  # EUR is base
    for cube in root.findall(".//eurofxref:Cube[@currency]", ns):
        currency = cube.get("currency")
        rate_str = cube.get("rate")
        if currency and rate_str:
            rates[currency] = float(rate_str)

    return rates


def update_cached_rates() -> dict[str, float]:
    """Fetch rates from ECB and cache in database."""
    rates = fetch_ecb_rates()
    now = datetime.now(timezone.utc).isoformat()

    with get_db() as conn:
        for currency, rate in rates.items():
            conn.execute(
                """
                INSERT INTO exchange_rates (currency, rate_to_eur, fetched_at)
                VALUES (?, ?, ?)
                ON CONFLICT(currency) DO UPDATE SET rate_to_eur = ?, fetched_at = ?
                """,
                (currency, rate, now, rate, now),
            )

    return rates


def get_cached_rates() -> dict[str, float]:
    """Get rates from cache, refreshing if stale."""
    with get_db() as conn:
        row = conn.execute("SELECT fetched_at FROM exchange_rates LIMIT 1").fetchone()

        if row:
            fetched_at_str = row["fetched_at"]
            # Handle both timezone-aware and naive timestamps
            # Strip timezone info and compare as naive UTC
            clean_str = fetched_at_str.replace("+00:00", "").replace("Z", "")
            fetched_at = datetime.fromisoformat(clean_str)
            now = datetime.now(timezone.utc).replace(tzinfo=None)
            if now - fetched_at < timedelta(hours=CACHE_HOURS):
                # Cache is fresh
                rows = conn.execute(
                    "SELECT currency, rate_to_eur FROM exchange_rates"
                ).fetchall()
                return {r["currency"]: r["rate_to_eur"] for r in rows}

    # Cache is stale or empty, refresh
    return update_cached_rates()


def get_rate(from_currency: str, to_currency: str) -> float:
    """Get exchange rate from one currency to another."""
    if from_currency == to_currency:
        return 1.0

    rates = get_cached_rates()

    # Convert through EUR
    # rates[X] = how many X per 1 EUR
    # So: from_currency -> EUR -> to_currency
    # amount_eur = amount_from / rates[from_currency]
    # amount_to = amount_eur * rates[to_currency]
    # Combined: amount_to = amount_from * rates[to_currency] / rates[from_currency]

    from_rate = rates.get(from_currency, 1.0)
    to_rate = rates.get(to_currency, 1.0)

    return to_rate / from_rate


def convert_to_eur(amount_cents: int, currency: str) -> int:
    """Convert amount in cents to EUR cents."""
    if currency == "EUR":
        return amount_cents

    rates = get_cached_rates()
    rate = rates.get(currency, 1.0)
    # rate = how many currency per 1 EUR
    # So EUR = currency / rate
    return round(amount_cents / rate)
