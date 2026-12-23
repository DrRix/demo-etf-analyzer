"""ETF holdings fetchers, official feed parsers, and Yahoo Finance symbol normalization (Polars-first)."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import csv
from datetime import date, datetime
import io
import re
import time
import xml.etree.ElementTree as ET

import openpyxl
import polars as pl
import requests
import streamlit as st
import yfinance as yf

from .catalog import get_etf

HOLDINGS_SCHEMA: dict[str, pl.DataType] = {
    "ticker": pl.Utf8,
    "yf_symbol": pl.Utf8,
    "name": pl.Utf8,
    "sector": pl.Utf8,
    "weight": pl.Float64,
    "currency": pl.Utf8,
    "exchange": pl.Utf8,
}

_HTTP_HEADERS: dict[str, str] = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/csv, application/vnd.openxmlformats-officedocument.spreadsheetml.sheet, */*",
}

_SEC_HEADERS: dict[str, str] = {
    "User-Agent": "DemoETFAnalyzer/1.0 (educational-demo@example.com)",
    "Accept-Encoding": "gzip, deflate",
    "Accept": "application/json, application/xml, text/xml, */*",
}

_NASDAQ100_API_URL: str = "https://api.nasdaq.com/api/quote/list-type/nasdaq100"
_SEC_MF_TICKERS_URL: str = "https://www.sec.gov/files/company_tickers_mf.json"
_SEC_COMPANY_TICKERS_URL: str = "https://www.sec.gov/files/company_tickers.json"
_OPENFIGI_MAPPING_URL: str = "https://api.openfigi.com/v3/mapping"

_CORP_SUFFIX_TOKENS: set[str] = {
    "INC",
    "INCORPORATED",
    "CORP",
    "CORPORATION",
    "CO",
    "COMPANY",
    "LTD",
    "LIMITED",
    "PLC",
    "NV",
    "SA",
    "SE",
    "AG",
    "HOLDINGS",
    "HOLDING",
    "HLDGS",
    "GROUP",
    "GRP",
    "LP",
    "LLC",
    "THE",
    "NEW",
    "DE",
    "DEL",
    "COM",
    "ORD",
    "SHS",
    "COMMON",
    "STOCK",
    "CLASS",
    "CL",
    "SER",
    "SERIES",
    "A",
    "B",
    "C",
}

_US_FIGI_EXCH_CODES: set[str] = {"US", "UW", "UN", "UA", "UR", "UP"}

_KNOWN_YF_SUFFIXES: tuple[str, ...] = (
    ".TWO",
    ".L",
    ".T",
    ".DE",
    ".PA",
    ".AS",
    ".MI",
    ".MC",
    ".SW",
    ".ST",
    ".CO",
    ".OL",
    ".HK",
    ".TW",
    ".KS",
    ".KQ",
    ".AX",
    ".TO",
    ".SI",
    ".HE",
    ".BR",
    ".LS",
    ".VI",
    ".IR",
    ".SA",
    ".MX",
    ".NS",
    ".BO",
    ".JO",
    ".JK",
    ".KL",
    ".BK",
    ".SS",
    ".SZ",
)

# Ordered from most specific to more general so multi-word exchange names match cleanly.
_EXCHANGE_SUFFIX_RULES: tuple[tuple[tuple[str, ...], str], ...] = (
    (("london", "lse"), ".L"),
    (("tokyo", "tyo", "jpx"), ".T"),
    (("xetra", "frankfurt", "deutsche boerse", "deutsche börse", "etr", "fra"), ".DE"),
    (("paris", "epa"), ".PA"),
    (("amsterdam", "ams"), ".AS"),
    (("milan", "borsa italiana", "mil"), ".MI"),
    (("madrid", "bolsa de madrid", "bme", "mad"), ".MC"),
    (("swiss", "six", "zurich", "swx", "ebs"), ".SW"),
    (("stockholm", "sto"), ".ST"),
    (("copenhagen", "cph"), ".CO"),
    (("oslo", "osl"), ".OL"),
    (("helsinki", "hel"), ".HE"),
    (("brussels", "bru"), ".BR"),
    (("lisbon", "lis"), ".LS"),
    (("vienna", "wiener", "vie"), ".VI"),
    (("dublin", "irish"), ".IR"),
    (("hong kong", "hkex", "sehk", "hkg"), ".HK"),
    (("tpex", "taipei exchange", "otc taiwan"), ".TWO"),
    (("taiwan", "twse", "taipei", "tpe"), ".TW"),
    (("kosdaq",), ".KQ"),
    (("korea", "krx", "kospi", "seoul"), ".KS"),
    (("australia", "asx", "sydney"), ".AX"),
    (("toronto", "tsx", "canada"), ".TO"),
    (("singapore", "sgx"), ".SI"),
    (("sao paulo", "são paulo", "bovespa", "b3", "brazil"), ".SA"),
    (("mexico", "bmv"), ".MX"),
    (("nse", "national stock exchange of india"), ".NS"),
    (("bse", "bombay"), ".BO"),
    (("johannesburg", "jse"), ".JO"),
    (("indonesia", "jakarta", "idx"), ".JK"),
    (("malaysia", "kuala lumpur", "bursa malaysia"), ".KL"),
    (("thailand", "bangkok"), ".BK"),
    (("shanghai", "sse"), ".SS"),
    (("shenzhen", "szse"), ".SZ"),
)

_US_EXCHANGE_TOKENS: tuple[str, ...] = (
    "nyse",
    "nasdaq",
    "arca",
    "bats",
    "cboe",
    "amex",
    "new york",
    "united states",
    "us ",
)

_CURRENCY_SUFFIX_FALLBACK: dict[str, str] = {
    "GBP": ".L",
    "GBX": ".L",
    "JPY": ".T",
    "CHF": ".SW",
    "HKD": ".HK",
    "TWD": ".TW",
    "KRW": ".KS",
    "AUD": ".AX",
    "CAD": ".TO",
    "SGD": ".SI",
    "SEK": ".ST",
    "DKK": ".CO",
    "NOK": ".OL",
    "BRL": ".SA",
    "MXN": ".MX",
    "INR": ".NS",
    "ZAR": ".JO",
    "IDR": ".JK",
    "MYR": ".KL",
    "THB": ".BK",
}

_YF_SUFFIX_TO_CURRENCY: dict[str, str] = {
    ".TWO": "TWD",
    ".T": "JPY",
    ".L": "GBP",
    ".PA": "EUR",
    ".DE": "EUR",
    ".AS": "EUR",
    ".MI": "EUR",
    ".MC": "EUR",
    ".BR": "EUR",
    ".LS": "EUR",
    ".VI": "EUR",
    ".IR": "EUR",
    ".HE": "EUR",
    ".SW": "CHF",
    ".HK": "HKD",
    ".TO": "CAD",
    ".AX": "AUD",
    ".KS": "KRW",
    ".KQ": "KRW",
    ".TW": "TWD",
    ".ST": "SEK",
    ".CO": "DKK",
    ".OL": "NOK",
    ".SI": "SGD",
    ".SA": "BRL",
    ".MX": "MXN",
    ".NS": "INR",
    ".BO": "INR",
    ".JO": "ZAR",
    ".JK": "IDR",
    ".KL": "MYR",
    ".BK": "THB",
    ".SS": "CNY",
    ".SZ": "CNY",
}

_NON_EQUITY_TICKERS: set[str] = {
    "",
    "-",
    "--",
    "N/A",
    "NA",
    "CASH_USD",
    "USD_CASH",
    "MMKT",
    "SSI",
}

_NON_EQUITY_KEYWORDS: tuple[str, ...] = (
    "cash collateral",
    "cash &",
    "cash and/or",
    "us dollar",
    "state street institutional",
    "dreyfus",
    "money market",
    "e-mini",
    "future",
    "futures",
    "collateral",
    "treasury bill",
    "t-bill",
    "fx forward",
    "currency forward",
    "swap",
)


class _TransientHoldingsError(Exception):
    """Raised when holdings cannot be fetched so empty errors are never cached."""

    def __init__(self, payload: dict) -> None:
        super().__init__(payload.get("error_note") or "Transient holdings error")
        self.payload = payload


def empty_holdings_df() -> pl.DataFrame:
    """Return an empty holdings DataFrame conforming to HOLDINGS_SCHEMA."""
    return pl.DataFrame(schema=HOLDINGS_SCHEMA)


def _infer_yf_suffix(exchange: str, currency: str) -> str:
    ex_low = (exchange or "").strip().lower()
    ccy_up = (currency or "USD").strip().upper()

    if ex_low:
        # Disambiguate 'TSE' (Tokyo vs Toronto) using currency when needed.
        if ex_low == "tse":
            return ".TO" if ccy_up == "CAD" else ".T"
        # Match on word boundaries so short codes like 'sto' never match 'stock'.
        for keywords, suffix in _EXCHANGE_SUFFIX_RULES:
            if any(re.search(rf"\b{re.escape(kw)}\b", ex_low) for kw in keywords):
                return suffix
        if any(re.search(rf"\b{re.escape(tok.strip())}\b", ex_low) for tok in _US_EXCHANGE_TOKENS):
            return ""

    if ccy_up in ("USD", ""):
        return ""
    return _CURRENCY_SUFFIX_FALLBACK.get(ccy_up, "")


def normalize_yf_symbol(
    ticker: str,
    exchange: str = "",
    currency: str = "USD",
) -> str:
    """Convert raw constituent ticker + exchange/currency metadata into a Yahoo Finance symbol."""
    raw = str(ticker or "").strip().upper()
    if not raw or raw in {"-", "--", "N/A"}:
        return ""

    existing_suffix = ""
    base = raw
    for sfx in _KNOWN_YF_SUFFIXES:
        if raw.endswith(sfx):
            existing_suffix = sfx
            base = raw[: -len(sfx)]
            break

    # Strip trailing dot found in some London/European feeds (e.g. "RR." -> "RR").
    base = base.rstrip(".")
    # Collapse internal spaces / slashes / dots into '-' (e.g. BRK.B -> BRK-B, NOVO B -> NOVO-B).
    base = re.sub(r"[\s./]+", "-", base).strip("-")
    if not base:
        return ""

    suffix = existing_suffix or _infer_yf_suffix(exchange, currency)

    if suffix == ".HK" and base.isdigit():
        num_val = int(base)
        base = f"{num_val:04d}" if num_val <= 9999 else str(num_val)
    elif suffix in {".KS", ".KQ"} and base.isdigit():
        base = base.zfill(6)

    return f"{base}{suffix}"


_SECTOR_PLACEHOLDERS: set[str] = {
    "",
    "-",
    "--",
    "n/a",
    "na",
    "unassigned",
    "unknown",
    "none",
}


def _clean_str(val: object) -> str:
    if val is None:
        return ""
    return str(val).strip()


def _clean_sector(val: object) -> str:
    """Normalize a sector string, converting placeholder values to empty string."""
    s = _clean_str(val)
    return "" if s.lower() in _SECTOR_PLACEHOLDERS else s


def _parse_float(val: object) -> tuple[float | None, bool]:
    """Parse a numeric string/number, returning (float_or_none, had_percent_sign)."""
    if val is None:
        return None, False
    if isinstance(val, (int, float)):
        fval = float(val)
        return (fval if fval == fval else None), False
    s = str(val).strip()
    if not s or s in {"-", "--", "N/A", "NA"}:
        return None, False
    has_pct = "%" in s
    s = s.replace("%", "").replace(",", "").strip()
    try:
        return float(s), has_pct
    except ValueError:
        return None, has_pct


def _is_non_equity_row(ticker: str, name: str, sector: str) -> bool:
    t_up = ticker.strip().upper()
    n_low = name.strip().lower()
    s_low = sector.strip().lower()

    if t_up in _NON_EQUITY_TICKERS:
        return True
    if "cash" in t_up and t_up != "CASH":
        return True
    if t_up == "USD":
        return True
    if s_low in {"cash", "cash and/or derivatives", "derivatives", "collateral", "futures", "currency"}:
        return True
    if any(kw in n_low for kw in _NON_EQUITY_KEYWORDS):
        return True
    return False


def _format_date_value(val: object) -> str | None:
    if val is None:
        return None
    if isinstance(val, datetime):
        return val.date().isoformat()
    if isinstance(val, date):
        return val.isoformat()
    s = str(val).strip()
    return s or None


def _extract_date_from_text(text: str) -> str | None:
    patterns = (
        r"(\d{4}-\d{2}-\d{2})",
        r"([A-Za-z]{3,9}\s+\d{1,2},\s+\d{4})",
        r"(\d{1,2}-[A-Za-z]{3}-\d{4})",
        r"(\d{1,2}/\d{1,2}/\d{4})",
    )
    for pat in patterns:
        m = re.search(pat, text)
        if m:
            return m.group(1).strip()
    return None


def _finalize_holdings_df(rows: list[dict]) -> pl.DataFrame:
    if not rows:
        return empty_holdings_df()
    df = pl.DataFrame(rows, schema=HOLDINGS_SCHEMA)
    return df.sort("weight", descending=True)


def parse_spdr_xlsx_bytes(content: bytes) -> tuple[pl.DataFrame, str | None]:
    """Parse an in-memory SPDR daily holdings XLSX file into (holdings_df, as_of_date)."""
    wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    try:
        ws = wb.active
        all_rows = list(ws.iter_rows(values_only=True))
    finally:
        wb.close()

    if not all_rows:
        return empty_holdings_df(), None

    as_of_date: str | None = None
    header_idx: int | None = None
    col_map: dict[str, int] = {}

    for idx, row in enumerate(all_rows):
        cells = [_clean_str(c) for c in row]
        row_low = [c.lower() for c in cells]

        if header_idx is None:
            joined = " ".join(c for c in cells if c)
            if as_of_date is None and ("as of" in joined.lower() or "trade date" in joined.lower()):
                for c in row:
                    if isinstance(c, (date, datetime)):
                        as_of_date = _format_date_value(c)
                        break
                if as_of_date is None:
                    as_of_date = _extract_date_from_text(joined)

            if "ticker" in row_low and any(k in row_low for k in ("weight", "name", "identifier")):
                header_idx = idx
                for c_idx, h_name in enumerate(row_low):
                    if h_name and h_name not in col_map:
                        col_map[h_name] = c_idx
                break

    if header_idx is None or "ticker" not in col_map or "weight" not in col_map:
        return empty_holdings_df(), as_of_date

    raw_records: list[dict] = []
    any_pct_sign = False

    for row in all_rows[header_idx + 1 :]:
        if not row:
            continue
        t_idx = col_map["ticker"]
        w_idx = col_map["weight"]
        if t_idx >= len(row) or w_idx >= len(row):
            continue

        ticker = _clean_str(row[t_idx])
        name = _clean_str(row[col_map["name"]]) if "name" in col_map and col_map["name"] < len(row) else ""
        sector = _clean_sector(row[col_map["sector"]]) if "sector" in col_map and col_map["sector"] < len(row) else ""
        currency = ""
        for c_key in ("local currency", "market currency", "currency"):
            if c_key in col_map and col_map[c_key] < len(row):
                currency = _clean_str(row[col_map[c_key]])
                if currency and currency != "-":
                    break
        currency = currency.upper() if currency and currency != "-" else "USD"
        exchange = _clean_str(row[col_map["exchange"]]) if "exchange" in col_map and col_map["exchange"] < len(row) else ""

        weight_val, had_pct = _parse_float(row[w_idx])
        if weight_val is None or weight_val < 0:
            continue
        if had_pct:
            any_pct_sign = True

        if _is_non_equity_row(ticker, name, sector):
            continue

        yf_symbol = normalize_yf_symbol(ticker, exchange=exchange, currency=currency)
        if not yf_symbol:
            continue

        raw_records.append(
            {
                "ticker": ticker,
                "yf_symbol": yf_symbol,
                "name": name or ticker,
                "sector": sector,
                "weight": float(weight_val),
                "had_pct": had_pct,
                "currency": currency,
                "exchange": exchange,
            }
        )

    if not raw_records:
        return empty_holdings_df(), as_of_date

    total_w = sum(r["weight"] for r in raw_records)
    max_w = max(r["weight"] for r in raw_records)
    scale_down = any_pct_sign or total_w > 1.5 or max_w > 1.0

    cleaned: list[dict] = []
    for r in raw_records:
        w = r["weight"] / 100.0 if (r["had_pct"] or scale_down) else r["weight"]
        cleaned.append(
            {
                "ticker": r["ticker"],
                "yf_symbol": r["yf_symbol"],
                "name": r["name"],
                "sector": r["sector"],
                "weight": w,
                "currency": r["currency"],
                "exchange": r["exchange"],
            }
        )

    return _finalize_holdings_df(cleaned), as_of_date


def parse_ishares_csv_text(text: str) -> tuple[pl.DataFrame, str | None]:
    """Parse iShares holdings CSV text into (holdings_df, as_of_date), Equity rows only."""
    if not text or not text.strip():
        return empty_holdings_df(), None

    cleaned_text = text.lstrip("\ufeff")
    reader = csv.reader(io.StringIO(cleaned_text))
    rows = list(reader)
    if not rows:
        return empty_holdings_df(), None

    as_of_date: str | None = None
    header_idx: int | None = None
    col_map: dict[str, int] = {}

    for idx, row in enumerate(rows):
        cells = [c.strip() for c in row]
        row_low = [c.lower() for c in cells]

        if as_of_date is None and cells:
            first_low = row_low[0]
            if "as of" in first_low:
                if len(cells) > 1 and cells[1]:
                    as_of_date = cells[1]
                else:
                    as_of_date = _extract_date_from_text(" ".join(cells))

        if "ticker" in row_low and (
            "weight (%)" in row_low or "weight" in row_low or "asset class" in row_low
        ):
            header_idx = idx
            for c_idx, h_name in enumerate(row_low):
                if h_name and h_name not in col_map:
                    col_map[h_name] = c_idx
            break

    if header_idx is None or "ticker" not in col_map:
        return empty_holdings_df(), as_of_date

    w_key = "weight (%)" if "weight (%)" in col_map else "weight"
    if w_key not in col_map:
        return empty_holdings_df(), as_of_date

    records: list[dict] = []
    for row in rows[header_idx + 1 :]:
        if not row:
            continue
        t_idx = col_map["ticker"]
        w_idx = col_map[w_key]
        if t_idx >= len(row) or w_idx >= len(row):
            continue

        if "asset class" in col_map and col_map["asset class"] < len(row):
            asset_class = row[col_map["asset class"]].strip().lower()
            if asset_class != "equity":
                continue

        ticker = row[t_idx].strip()
        name = row[col_map["name"]].strip() if "name" in col_map and col_map["name"] < len(row) else ""
        sector = _clean_sector(row[col_map["sector"]]) if "sector" in col_map and col_map["sector"] < len(row) else ""
        exchange = row[col_map["exchange"]].strip() if "exchange" in col_map and col_map["exchange"] < len(row) else ""

        currency = ""
        for c_key in ("market currency", "currency"):
            if c_key in col_map and col_map[c_key] < len(row):
                cand = row[col_map[c_key]].strip()
                if cand and cand != "-":
                    currency = cand
                    break
        currency = currency.upper() if currency else "USD"

        weight_val, _ = _parse_float(row[w_idx])
        if weight_val is None or weight_val < 0:
            continue

        if _is_non_equity_row(ticker, name, sector):
            continue

        yf_symbol = normalize_yf_symbol(ticker, exchange=exchange, currency=currency)
        if not yf_symbol:
            continue

        records.append(
            {
                "ticker": ticker,
                "yf_symbol": yf_symbol,
                "name": name or ticker,
                "sector": sector,
                "weight": float(weight_val) / 100.0,
                "currency": currency,
                "exchange": exchange,
            }
        )

    return _finalize_holdings_df(records), as_of_date


def parse_invesco_json(data: dict) -> tuple[pl.DataFrame, str | None]:
    """Parse an Invesco JSON holdings payload into (holdings_df, as_of_date)."""
    if not isinstance(data, dict):
        return empty_holdings_df(), None

    nested = data.get("data") if isinstance(data.get("data"), dict) else {}
    as_of_raw = (
        data.get("effectiveDate")
        or data.get("asOfDate")
        or data.get("holdingsAsOfDate")
        or nested.get("effectiveDate")
        or nested.get("asOfDate")
    )
    as_of_date = _format_date_value(as_of_raw)

    items = (
        data.get("holdings")
        or nested.get("holdings")
        or data.get("items")
        or data.get("results")
        or []
    )
    if not isinstance(items, list) or not items:
        return empty_holdings_df(), as_of_date

    raw_records: list[dict] = []
    for item in items:
        if not isinstance(item, dict):
            continue

        sec_code = _clean_str(item.get("securityTypeCode")).upper()
        sec_name = _clean_str(item.get("securityTypeName") or item.get("assetClass")).lower()
        if sec_code in {"CASH", "MM", "FUT", "FX", "CUR", "COLL"}:
            continue
        if any(tok in sec_name for tok in ("cash", "future", "currency", "money market", "collateral")):
            continue

        ticker = _clean_str(item.get("ticker") or item.get("symbol"))
        name = _clean_str(item.get("issuerName") or item.get("name") or item.get("securityName"))
        sector = _clean_sector(item.get("sector") or item.get("gicsSector") or item.get("industrySector"))
        currency = _clean_str(item.get("currency") or item.get("localCurrencyCode") or "USD").upper() or "USD"
        exchange = _clean_str(item.get("exchange") or item.get("exchangeCode") or "")

        if _is_non_equity_row(ticker, name, sector):
            continue

        weight_raw = (
            item.get("percentageOfTotalNetAssets")
            if item.get("percentageOfTotalNetAssets") is not None
            else item.get("weight")
            if item.get("weight") is not None
            else item.get("portfolioWeight")
            if item.get("portfolioWeight") is not None
            else item.get("pctOfNetAssets")
        )
        weight_val, had_pct = _parse_float(weight_raw)
        if weight_val is None or weight_val < 0:
            continue

        yf_symbol = normalize_yf_symbol(ticker, exchange=exchange, currency=currency)
        if not yf_symbol:
            continue

        raw_records.append(
            {
                "ticker": ticker,
                "yf_symbol": yf_symbol,
                "name": name or ticker,
                "sector": sector,
                "weight": float(weight_val),
                "had_pct": had_pct,
                "currency": currency,
                "exchange": exchange,
            }
        )

    if not raw_records:
        return empty_holdings_df(), as_of_date

    total_w = sum(r["weight"] for r in raw_records)
    max_w = max(r["weight"] for r in raw_records)
    scale_down = total_w > 1.5 or max_w > 1.0

    cleaned: list[dict] = []
    for r in raw_records:
        w = r["weight"] / 100.0 if (r["had_pct"] or scale_down) else r["weight"]
        cleaned.append(
            {
                "ticker": r["ticker"],
                "yf_symbol": r["yf_symbol"],
                "name": r["name"],
                "sector": r["sector"],
                "weight": w,
                "currency": r["currency"],
                "exchange": r["exchange"],
            }
        )

    return _finalize_holdings_df(cleaned), as_of_date


def _parse_invesco_csv_text(text: str) -> tuple[pl.DataFrame, str | None]:
    """Fallback CSV parser if Invesco download endpoint returns CSV instead of JSON."""
    if not text or not text.strip():
        return empty_holdings_df(), None

    reader = csv.reader(io.StringIO(text.lstrip("\ufeff")))
    rows = list(reader)
    if not rows:
        return empty_holdings_df(), None

    header_idx: int | None = None
    col_map: dict[str, int] = {}
    as_of_date: str | None = None

    for idx, row in enumerate(rows):
        row_low = [c.strip().lower() for c in row]
        if any("ticker" in c or c == "holding ticker" for c in row_low) and any(
            "weight" in c or "%" in c for c in row_low
        ):
            header_idx = idx
            for c_idx, h_name in enumerate(row_low):
                if h_name and h_name not in col_map:
                    col_map[h_name] = c_idx
            break

    if header_idx is None:
        return empty_holdings_df(), as_of_date

    t_col = next((col_map[k] for k in ("holding ticker", "ticker", "symbol") if k in col_map), None)
    w_col = next(
        (col_map[k] for k in ("% of total net assets", "weight", "weight (%)", "percentage") if k in col_map),
        None,
    )
    if t_col is None or w_col is None:
        return empty_holdings_df(), as_of_date

    n_col = next((col_map[k] for k in ("name", "security name", "issuer name", "company") if k in col_map), None)
    s_col = next((col_map[k] for k in ("sector", "gics sector") if k in col_map), None)
    d_col = next((col_map[k] for k in ("as of date", "effective date", "date") if k in col_map), None)

    raw_records: list[dict] = []
    for row in rows[header_idx + 1 :]:
        if not row or t_col >= len(row) or w_col >= len(row):
            continue
        if as_of_date is None and d_col is not None and d_col < len(row) and row[d_col].strip():
            as_of_date = row[d_col].strip()

        ticker = row[t_col].strip()
        name = row[n_col].strip() if n_col is not None and n_col < len(row) else ""
        sector = _clean_sector(row[s_col]) if s_col is not None and s_col < len(row) else ""
        if _is_non_equity_row(ticker, name, sector):
            continue

        weight_val, had_pct = _parse_float(row[w_col])
        if weight_val is None or weight_val < 0:
            continue

        yf_symbol = normalize_yf_symbol(ticker, currency="USD")
        if not yf_symbol:
            continue

        raw_records.append(
            {
                "ticker": ticker,
                "yf_symbol": yf_symbol,
                "name": name or ticker,
                "sector": sector,
                "weight": float(weight_val),
                "had_pct": had_pct,
                "currency": "USD",
                "exchange": "",
            }
        )

    if not raw_records:
        return empty_holdings_df(), as_of_date

    total_w = sum(r["weight"] for r in raw_records)
    max_w = max(r["weight"] for r in raw_records)
    scale_down = total_w > 1.5 or max_w > 1.0

    cleaned = [
        {
            "ticker": r["ticker"],
            "yf_symbol": r["yf_symbol"],
            "name": r["name"],
            "sector": r["sector"],
            "weight": r["weight"] / 100.0 if (r["had_pct"] or scale_down) else r["weight"],
            "currency": r["currency"],
            "exchange": r["exchange"],
        }
        for r in raw_records
    ]
    return _finalize_holdings_df(cleaned), as_of_date


def _parse_market_cap(val: object) -> float | None:
    """Parse a market cap string (e.g. '$3,450,000,000,000' or '1.2T') into a float."""
    if val is None:
        return None
    if isinstance(val, (int, float)):
        fval = float(val)
        return fval if (fval == fval and fval > 0) else None
    s = str(val).strip().upper().replace("$", "").replace(",", "")
    if not s or s in {"-", "--", "N/A", "NA"}:
        return None
    mult = 1.0
    if s.endswith("T"):
        mult = 1e12
        s = s[:-1].strip()
    elif s.endswith("B"):
        mult = 1e9
        s = s[:-1].strip()
    elif s.endswith("M"):
        mult = 1e6
        s = s[:-1].strip()
    elif s.endswith("K"):
        mult = 1e3
        s = s[:-1].strip()
    try:
        out = float(s) * mult
        return out if out > 0 else None
    except ValueError:
        return None


def parse_nasdaq100_json(data: dict) -> tuple[pl.DataFrame, str | None]:
    """Parse Nasdaq public Nasdaq-100 API JSON into (holdings_df, as_of_date).

    Uses explicit weights when present, or normalizes marketCap into weights.
    Returns an empty DataFrame if neither weights nor marketCap are present so
    callers fall through to SEC EDGAR N-PORT exact weights instead of faking equal weights.
    """
    if not isinstance(data, dict):
        return empty_holdings_df(), None

    outer_data = data.get("data") if isinstance(data.get("data"), dict) else {}
    inner_data = outer_data.get("data") if isinstance(outer_data.get("data"), dict) else outer_data
    rows = inner_data.get("rows") if isinstance(inner_data, dict) else None
    if not isinstance(rows, list) or not rows:
        rows = data.get("rows") if isinstance(data.get("rows"), list) else []
    if not rows:
        return empty_holdings_df(), None

    as_of_raw = (
        outer_data.get("date")
        or inner_data.get("date")
        or outer_data.get("asOf")
        or inner_data.get("asOf")
    )
    as_of_str = _clean_str(as_of_raw)
    as_of_date = _extract_date_from_text(as_of_str) or (as_of_str or None)

    raw_records: list[dict] = []
    has_explicit_weight = False
    has_market_cap = False

    for item in rows:
        if not isinstance(item, dict):
            continue
        ticker = _clean_str(item.get("symbol") or item.get("ticker"))
        name = _clean_str(item.get("companyName") or item.get("name"))
        sector = _clean_sector(item.get("sector"))
        if _is_non_equity_row(ticker, name, sector):
            continue
        yf_symbol = normalize_yf_symbol(ticker, currency="USD")
        if not yf_symbol:
            continue

        w_raw = (
            item.get("weight")
            if item.get("weight") is not None
            else item.get("weightPct")
            if item.get("weightPct") is not None
            else item.get("percentage")
        )
        w_val, had_pct = _parse_float(w_raw)
        if w_val is not None and w_val > 0:
            has_explicit_weight = True
        mcap_val = _parse_market_cap(item.get("marketCap") or item.get("mktCap"))
        if mcap_val is not None:
            has_market_cap = True

        raw_records.append(
            {
                "ticker": ticker,
                "yf_symbol": yf_symbol,
                "name": name or ticker,
                "sector": sector,
                "weight_val": w_val,
                "had_pct": had_pct,
                "market_cap": mcap_val,
            }
        )

    if not raw_records or (not has_explicit_weight and not has_market_cap):
        return empty_holdings_df(), as_of_date

    cleaned: list[dict] = []
    if has_explicit_weight:
        valid_w = [r["weight_val"] for r in raw_records if r["weight_val"] is not None and r["weight_val"] > 0]
        if not valid_w:
            return empty_holdings_df(), as_of_date
        scale_down = any(r["had_pct"] for r in raw_records) or sum(valid_w) > 1.5 or max(valid_w) > 1.0
        for r in raw_records:
            wv = r["weight_val"]
            if wv is None or wv <= 0:
                continue
            w = wv / 100.0 if (r["had_pct"] or scale_down) else wv
            cleaned.append(
                {
                    "ticker": r["ticker"],
                    "yf_symbol": r["yf_symbol"],
                    "name": r["name"],
                    "sector": r["sector"],
                    "weight": float(w),
                    "currency": "USD",
                    "exchange": "NASDAQ",
                }
            )
    else:
        valid_mcaps = [r["market_cap"] for r in raw_records if r["market_cap"] is not None]
        if len(valid_mcaps) < max(1, len(raw_records) // 2):
            return empty_holdings_df(), as_of_date
        total_mcap = sum(valid_mcaps)
        if total_mcap <= 0:
            return empty_holdings_df(), as_of_date
        for r in raw_records:
            mc = r["market_cap"]
            if mc is None:
                continue
            cleaned.append(
                {
                    "ticker": r["ticker"],
                    "yf_symbol": r["yf_symbol"],
                    "name": r["name"],
                    "sector": r["sector"],
                    "weight": float(mc / total_mcap),
                    "currency": "USD",
                    "exchange": "NASDAQ",
                }
            )

    return _finalize_holdings_df(cleaned), as_of_date


def _normalize_company_name(name: str, *, strip_suffixes: bool = True) -> str:
    """Normalize a company name for fuzzy matching against SEC company_tickers.json."""
    cleaned = re.sub(r"[^A-Z0-9\s]", " ", (name or "").upper())
    tokens = [t for t in cleaned.split() if t]
    if strip_suffixes:
        tokens = [t for t in tokens if t not in _CORP_SUFFIX_TOKENS]
    return " ".join(tokens)


def _xml_local_tag(tag: str) -> str:
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def _xml_child_text(elem: ET.Element, target_local: str) -> str:
    for child in elem:
        if _xml_local_tag(child.tag) == target_local:
            return (child.text or "").strip()
    return ""


def _extract_nport_identifiers(inv: ET.Element) -> tuple[str, str, str]:
    """Extract (direct_ticker, cusip, isin) from a single N-PORT <invstOrSec> element."""
    direct_ticker = _xml_child_text(inv, "ticker")
    cusip = _xml_child_text(inv, "cusip")
    if cusip in {"000000000", "N/A", "NONE", "-"}:
        cusip = ""
    isin = ""

    for child in inv:
        if _xml_local_tag(child.tag) == "identifiers":
            for id_el in child:
                local = _xml_local_tag(id_el.tag).lower()
                val = (id_el.attrib.get("value") or id_el.text or "").strip()
                if not val:
                    continue
                if local == "ticker" and not direct_ticker:
                    direct_ticker = val
                elif local == "isin" and not isin:
                    isin = val
                elif local == "cusip" and not cusip and val not in {"000000000", "N/A"}:
                    cusip = val
                elif local == "other" and not direct_ticker:
                    desc = (id_el.attrib.get("otherDesc") or "").strip().lower()
                    if any(k in desc for k in ("ticker", "symbol")):
                        direct_ticker = val
    return direct_ticker, cusip, isin


def parse_sec_nport_xml(
    xml_text: str,
    cusip_to_ticker: dict[str, str] | None = None,
    name_to_ticker: dict[str, str] | None = None,
) -> tuple[pl.DataFrame, str | None]:
    """Parse an SEC EDGAR Form N-PORT-P XML document into (holdings_df, as_of_date)."""
    if not xml_text or not xml_text.strip():
        return empty_holdings_df(), None

    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return empty_holdings_df(), None

    as_of_date: str | None = None
    for elem in root.iter():
        local = _xml_local_tag(elem.tag)
        if local in ("repPdDate", "repPdEnd") and elem.text and elem.text.strip():
            as_of_date = elem.text.strip()
            if local == "repPdDate":
                break

    cusip_map = cusip_to_ticker or {}
    name_map = name_to_ticker or {}

    aggregated: dict[str, dict] = {}
    for elem in root.iter():
        if _xml_local_tag(elem.tag) != "invstOrSec":
            continue

        asset_cat = _xml_child_text(elem, "assetCat").upper()
        if not (asset_cat.startswith("EC") or asset_cat.startswith("EP")):
            continue

        payoff = _xml_child_text(elem, "payoffProfile").lower()
        if payoff == "short":
            continue

        pct_val, _ = _parse_float(_xml_child_text(elem, "pctVal"))
        if pct_val is None or pct_val <= 0:
            continue
        weight = float(pct_val) / 100.0

        name = _xml_child_text(elem, "name") or _xml_child_text(elem, "title")
        currency = (_xml_child_text(elem, "curCd") or "USD").upper()
        direct_ticker, cusip, isin = _extract_nport_identifiers(elem)

        ticker = direct_ticker
        if not ticker and cusip and cusip in cusip_map:
            ticker = cusip_map[cusip]
        if not ticker and isin and isin in cusip_map:
            ticker = cusip_map[isin]
        if not ticker and name and name_map:
            exact_key = _normalize_company_name(name, strip_suffixes=False)
            base_key = _normalize_company_name(name, strip_suffixes=True)
            ticker = name_map.get(exact_key) or name_map.get(base_key) or ""

        if not ticker:
            continue
        if _is_non_equity_row(ticker, name, ""):
            continue

        yf_symbol = normalize_yf_symbol(ticker, currency=currency)
        if not yf_symbol:
            continue

        if yf_symbol in aggregated:
            aggregated[yf_symbol]["weight"] += weight
        else:
            aggregated[yf_symbol] = {
                "ticker": ticker,
                "yf_symbol": yf_symbol,
                "name": name or ticker,
                "sector": "",
                "weight": weight,
                "currency": currency,
                "exchange": "",
            }

    return _finalize_holdings_df(list(aggregated.values())), as_of_date


@st.cache_data(ttl=604800, show_spinner=False)
def _fetch_sec_mf_lookup() -> dict[str, tuple[str, str | None]]:
    """Fetch SEC company_tickers_mf.json mapping ETF ticker -> (10-digit CIK, seriesId)."""
    resp = requests.get(_SEC_MF_TICKERS_URL, headers=_SEC_HEADERS, timeout=20)
    resp.raise_for_status()
    payload = resp.json()
    fields = payload.get("fields") or []
    rows = payload.get("data") or []
    if not fields or not rows:
        return {}
    idx_cik = fields.index("cik") if "cik" in fields else 0
    idx_series = fields.index("seriesId") if "seriesId" in fields else 1
    idx_sym = fields.index("symbol") if "symbol" in fields else 3
    out: dict[str, tuple[str, str | None]] = {}
    for r in rows:
        if len(r) <= max(idx_cik, idx_series, idx_sym):
            continue
        sym = str(r[idx_sym] or "").strip().upper()
        if sym and sym not in out:
            cik_str = str(r[idx_cik]).strip().zfill(10)
            series_id = str(r[idx_series] or "").strip() or None
            out[sym] = (cik_str, series_id)
    return out


@st.cache_data(ttl=604800, show_spinner=False)
def _fetch_sec_company_tickers() -> tuple[dict[str, str], dict[str, str]]:
    """Fetch SEC company_tickers.json returning (ticker->cik10, normalized_name->ticker)."""
    resp = requests.get(_SEC_COMPANY_TICKERS_URL, headers=_SEC_HEADERS, timeout=20)
    resp.raise_for_status()
    payload = resp.json()
    ticker_to_cik: dict[str, str] = {}
    name_to_ticker: dict[str, str] = {}
    items = payload.values() if isinstance(payload, dict) else []
    for rec in items:
        if not isinstance(rec, dict):
            continue
        t = str(rec.get("ticker") or "").strip().upper()
        title = str(rec.get("title") or "").strip()
        cik = rec.get("cik_str")
        if t and cik is not None and t not in ticker_to_cik:
            ticker_to_cik[t] = str(cik).strip().zfill(10)
        if t and title:
            exact_key = _normalize_company_name(title, strip_suffixes=False)
            base_key = _normalize_company_name(title, strip_suffixes=True)
            if exact_key and exact_key not in name_to_ticker:
                name_to_ticker[exact_key] = t
            if base_key and base_key not in name_to_ticker:
                name_to_ticker[base_key] = t
    return ticker_to_cik, name_to_ticker


@st.cache_data(ttl=604800, show_spinner=False)
def _map_ids_via_openfigi(id_pairs: tuple[tuple[str, str], ...]) -> dict[str, str]:
    """Resolve (idType, idValue) pairs to tickers via OpenFIGI public API (no API key)."""
    if not id_pairs:
        return {}
    out: dict[str, str] = {}
    # Unauthenticated OpenFIGI allows 10 jobs/request and 25 requests/minute.
    batch_size = 10
    max_batches = 20
    headers = {"Content-Type": "application/json"}
    for b_idx, start in enumerate(range(0, len(id_pairs), batch_size)):
        if b_idx >= max_batches:
            break
        batch = id_pairs[start : start + batch_size]
        payload = [{"idType": id_type, "idValue": id_val} for id_type, id_val in batch]
        try:
            resp = requests.post(_OPENFIGI_MAPPING_URL, json=payload, headers=headers, timeout=15)
            if resp.status_code == 429:
                break
            if resp.status_code != 200:
                continue
            results = resp.json()
            if not isinstance(results, list):
                continue
            for (_, id_val), res in zip(batch, results):
                entries = res.get("data") if isinstance(res, dict) else None
                if not isinstance(entries, list) or not entries:
                    continue
                chosen = None
                for ent in entries:
                    if not isinstance(ent, dict) or not ent.get("ticker"):
                        continue
                    exch = str(ent.get("exchCode") or "").upper()
                    m_sec = str(ent.get("marketSector") or "").lower()
                    if exch in _US_FIGI_EXCH_CODES and m_sec == "equity":
                        chosen = ent
                        break
                if chosen is None:
                    for ent in entries:
                        if isinstance(ent, dict) and ent.get("ticker"):
                            chosen = ent
                            break
                if chosen is not None:
                    out[id_val] = str(chosen["ticker"]).strip().upper()
        except Exception:
            break
        if b_idx + 1 < max_batches and start + batch_size < len(id_pairs):
            time.sleep(0.15)
    return out


def _resolve_sec_cik_series(symbol: str) -> tuple[str | None, str | None]:
    sym = symbol.strip().upper()
    try:
        etf = get_etf(sym)
        cfg = etf.feed_config
        if cfg.get("sec_cik"):
            return str(cfg["sec_cik"]).strip().zfill(10), cfg.get("sec_series_id")
    except Exception:
        pass

    try:
        mf_map = _fetch_sec_mf_lookup()
        if sym in mf_map:
            return mf_map[sym]
    except Exception:
        pass

    try:
        t_to_cik, _ = _fetch_sec_company_tickers()
        if sym in t_to_cik:
            return t_to_cik[sym], None
    except Exception:
        pass

    return None, None


def _download_latest_nport_xml(cik: str, series_id: str | None) -> str | None:
    """Find and download the latest NPORT-P raw XML for (cik, optional series_id)."""
    sub_url = f"https://data.sec.gov/submissions/CIK{cik.zfill(10)}.json"
    session = requests.Session()
    session.headers.update(_SEC_HEADERS)
    resp = session.get(sub_url, timeout=20)
    resp.raise_for_status()
    sub = resp.json()

    recent = (sub.get("filings") or {}).get("recent") or {}
    forms = recent.get("form") or []
    accessions = recent.get("accessionNumber") or []
    docs = recent.get("primaryDocument") or []

    candidates: list[tuple[str, str]] = []
    for form, acc, doc in zip(forms, accessions, docs):
        if form in ("NPORT-P", "NPORT-P/A") and acc and doc:
            raw_doc = str(doc).split("/")[-1]
            candidates.append((str(acc).replace("-", ""), raw_doc))

    if not candidates:
        return None

    cik_int = int(cik)
    if not series_id:
        acc_nodash, raw_doc = candidates[0]
        xml_url = f"https://www.sec.gov/Archives/edgar/data/{cik_int}/{acc_nodash}/{raw_doc}"
        xr = session.get(xml_url, timeout=25)
        xr.raise_for_status()
        return xr.text

    # Multi-series trust: stream the top of each candidate XML to match <seriesId>.
    target_series = series_id.strip().upper()
    for acc_nodash, raw_doc in candidates[:150]:
        xml_url = f"https://www.sec.gov/Archives/edgar/data/{cik_int}/{acc_nodash}/{raw_doc}"
        try:
            with session.get(xml_url, timeout=20, stream=True) as xr:
                if xr.status_code != 200:
                    continue
                head_chunks: list[bytes] = []
                read_len = 0
                it = xr.iter_content(chunk_size=4096)
                for chunk in it:
                    if chunk:
                        head_chunks.append(chunk)
                        read_len += len(chunk)
                        if read_len >= 8192:
                            break
                head_text = b"".join(head_chunks).decode("utf-8", errors="ignore")
                m = re.search(r"<(?:\w+:)?seriesId>\s*([^<\s]+)\s*</(?:\w+:)?seriesId>", head_text)
                if m and m.group(1).strip().upper() == target_series:
                    for chunk in it:
                        if chunk:
                            head_chunks.append(chunk)
                    return b"".join(head_chunks).decode("utf-8", errors="ignore")
        except Exception:
            continue
    return None


def _fetch_sec_nport_holdings(symbol: str) -> tuple[pl.DataFrame, str, str | None, str | None]:
    """Tier 2 universal full-holdings fetcher via SEC EDGAR Form N-PORT-P."""
    cik, series_id = _resolve_sec_cik_series(symbol)
    if not cik:
        return empty_holdings_df(), "SEC EDGAR N-PORT (Quarterly)", None, f"No SEC CIK found for {symbol}."

    xml_text = _download_latest_nport_xml(cik, series_id)
    if not xml_text:
        return (
            empty_holdings_df(),
            "SEC EDGAR N-PORT (Quarterly)",
            None,
            f"No recent NPORT-P filing found for {symbol} (CIK {cik}).",
        )

    name_to_ticker: dict[str, str] = {}
    try:
        _, name_to_ticker = _fetch_sec_company_tickers()
    except Exception:
        name_to_ticker = {}

    # Inspect which equity rows lack a direct ticker or company_tickers.json match,
    # and resolve their CUSIP/ISIN via OpenFIGI in small batches.
    cusip_to_ticker: dict[str, str] = {}
    try:
        root = ET.fromstring(xml_text)
        unmapped_pairs: list[tuple[str, str]] = []
        seen_ids: set[str] = set()
        for elem in root.iter():
            if _xml_local_tag(elem.tag) != "invstOrSec":
                continue
            asset_cat = _xml_child_text(elem, "assetCat").upper()
            if not (asset_cat.startswith("EC") or asset_cat.startswith("EP")):
                continue
            direct_ticker, cusip, isin = _extract_nport_identifiers(elem)
            if direct_ticker:
                continue
            name = _xml_child_text(elem, "name") or _xml_child_text(elem, "title")
            if name and name_to_ticker:
                if (
                    _normalize_company_name(name, strip_suffixes=False) in name_to_ticker
                    or _normalize_company_name(name, strip_suffixes=True) in name_to_ticker
                ):
                    continue
            if cusip and cusip not in seen_ids:
                seen_ids.add(cusip)
                unmapped_pairs.append(("ID_CUSIP", cusip))
            elif isin and isin not in seen_ids:
                seen_ids.add(isin)
                unmapped_pairs.append(("ID_ISIN", isin))
        if unmapped_pairs:
            cusip_to_ticker = _map_ids_via_openfigi(tuple(sorted(unmapped_pairs)))
    except Exception:
        cusip_to_ticker = {}

    df, as_of = parse_sec_nport_xml(
        xml_text,
        cusip_to_ticker=cusip_to_ticker,
        name_to_ticker=name_to_ticker,
    )
    if df.is_empty():
        return (
            df,
            "SEC EDGAR N-PORT (Quarterly)",
            as_of,
            f"SEC N-PORT XML for {symbol} contained no mappable equity holdings.",
        )
    return df, "SEC EDGAR N-PORT (Quarterly)", as_of, None


def _fetch_official_holdings(symbol: str) -> tuple[pl.DataFrame, str, str | None, str | None]:
    """Attempt official issuer/index feed download. Returns (df, source_name, as_of_date, err_msg)."""
    etf = get_etf(symbol)
    cfg = etf.feed_config
    provider = cfg.get("provider", "")
    url = cfg.get("url", "")

    if provider == "spdr":
        resp = requests.get(url, headers=_HTTP_HEADERS, timeout=15)
        resp.raise_for_status()
        df, as_of = parse_spdr_xlsx_bytes(resp.content)
        if df.is_empty():
            return df, "SSGA SPDR Daily Holdings", as_of, "SPDR workbook contained no equity rows."
        return df, "SSGA SPDR Daily Holdings", as_of, None

    if provider == "ishares":
        resp = requests.get(url, headers=_HTTP_HEADERS, timeout=15)
        resp.raise_for_status()
        df, as_of = parse_ishares_csv_text(resp.text)
        if df.is_empty():
            return df, "iShares Holdings CSV", as_of, "iShares CSV contained no equity rows."
        return df, "iShares Holdings CSV", as_of, None

    if provider == "invesco":
        last_err = ""
        invesco_headers = {
            **_HTTP_HEADERS,
            "Origin": "https://www.invesco.com",
            "Referer": "https://www.invesco.com/us/financial-products/etfs/",
        }
        try:
            resp = requests.get(url, headers=invesco_headers, timeout=15)
            resp.raise_for_status()
            df, as_of = parse_invesco_json(resp.json())
            if not df.is_empty():
                return df, "Invesco Holdings JSON", as_of, None
            last_err = "Invesco JSON feed returned no equity rows."
        except Exception as exc:
            last_err = str(exc)

        # Secondary official Invesco download URL (CSV)
        csv_url = (
            "https://www.invesco.com/us/financial-products/etfs/holdings/main/"
            f"holdings/0?audienceType=Investor&action=download&ticker={etf.symbol}"
        )
        try:
            resp2 = requests.get(csv_url, headers=invesco_headers, timeout=15)
            resp2.raise_for_status()
            df2, as_of2 = _parse_invesco_csv_text(resp2.text)
            if not df2.is_empty():
                return df2, "Invesco Holdings CSV", as_of2, None
            last_err = last_err or "Invesco CSV download returned no equity rows."
        except Exception as exc:
            last_err = f"{last_err}; CSV: {exc}" if last_err else str(exc)

        # Secondary Tier 1 daily index feed for QQQ (Nasdaq-100 public API)
        if cfg.get("nasdaq100_fallback"):
            try:
                nq_headers = {
                    **_HTTP_HEADERS,
                    "Origin": "https://www.nasdaq.com",
                    "Referer": "https://www.nasdaq.com/",
                }
                resp3 = requests.get(_NASDAQ100_API_URL, headers=nq_headers, timeout=15)
                resp3.raise_for_status()
                df3, as_of3 = parse_nasdaq100_json(resp3.json())
                if not df3.is_empty():
                    return df3, "Nasdaq-100 Daily Index", as_of3, None
            except Exception:
                pass

        return empty_holdings_df(), "Invesco Holdings", None, last_err or "Invesco download returned no equity rows."

    return empty_holdings_df(), f"{etf.issuer} Holdings", None, f"Unsupported provider: {provider!r}"


def _infer_currency_from_yf_symbol(yf_symbol: str) -> str:
    """Infer 3-letter ISO local currency from a Yahoo Finance ticker suffix."""
    sym_up = (yf_symbol or "").strip().upper()
    for sfx in sorted(_YF_SUFFIX_TO_CURRENCY, key=len, reverse=True):
        if sym_up.endswith(sfx):
            return _YF_SUFFIX_TO_CURRENCY[sfx]
    return "USD"


def _fetch_yfinance_fallback(symbol: str) -> pl.DataFrame:
    """Fetch top holdings from Yahoo Finance funds_data as a fallback, converted directly to Polars."""
    ticker_obj = yf.Ticker(symbol)
    top_df = ticker_obj.funds_data.top_holdings
    if top_df is None or len(top_df) == 0:
        return empty_holdings_df()

    # Convert pandas boundary output immediately to Polars without importing pandas.
    raw_pl = pl.from_pandas(top_df.reset_index())
    cols_low = {c.lower(): c for c in raw_pl.columns}

    sym_col = cols_low.get("symbol") or cols_low.get("index") or raw_pl.columns[0]
    name_col = cols_low.get("name")
    sector_col = cols_low.get("sector")
    pct_col = cols_low.get("holding percent") or cols_low.get("weight")

    if pct_col is None:
        return empty_holdings_df()

    records: list[dict] = []
    for r in raw_pl.iter_rows(named=True):
        raw_t = _clean_str(r.get(sym_col))
        if not raw_t or raw_t.upper() in _NON_EQUITY_TICKERS:
            continue
        w_val, had_pct = _parse_float(r.get(pct_col))
        if w_val is None or w_val < 0:
            continue
        name = _clean_str(r.get(name_col)) if name_col else raw_t
        sector = _clean_sector(r.get(sector_col)) if sector_col else ""
        yf_sym = normalize_yf_symbol(raw_t)
        if not yf_sym:
            continue
        records.append(
            {
                "ticker": raw_t,
                "yf_symbol": yf_sym,
                "name": name or raw_t,
                "sector": sector,
                "weight": float(w_val) / 100.0 if had_pct else float(w_val),
                "currency": _infer_currency_from_yf_symbol(yf_sym),
                "exchange": "",
            }
        )

    return _finalize_holdings_df(records)


@st.cache_data(ttl=21600, show_spinner=False, max_entries=64)
def _fetch_etf_holdings_cached(symbol: str) -> dict:
    sym = str(symbol).strip().upper()
    official_err: str | None = None
    sec_err: str | None = None

    # Tier 1: Official daily issuer / index feeds
    try:
        df, source_name, as_of_date, err_msg = _fetch_official_holdings(sym)
        if not df.is_empty():
            return {
                "symbol": sym,
                "source_name": source_name,
                "source_tier": "official",
                "as_of_date": as_of_date,
                "is_fallback": False,
                "holdings_df": df,
                "error_note": None,
            }
        official_err = err_msg or "Official holdings feed returned empty data."
    except Exception as exc:
        official_err = f"Official feed unavailable ({exc})."

    # Tier 2: Universal full-holdings backup via SEC EDGAR Form N-PORT-P
    try:
        sec_df, sec_source, sec_as_of, sec_msg = _fetch_sec_nport_holdings(sym)
        if not sec_df.is_empty():
            return {
                "symbol": sym,
                "source_name": sec_source,
                "source_tier": "sec_nport",
                "as_of_date": sec_as_of,
                "is_fallback": True,
                "holdings_df": sec_df,
                "error_note": (
                    f"{official_err} Showing official quarterly SEC N-PORT filing."
                ),
            }
        sec_err = sec_msg or "SEC EDGAR N-PORT returned empty data."
    except Exception as exc:
        sec_err = f"SEC EDGAR N-PORT unavailable ({exc})."

    # Tier 3: Yahoo Finance Top 10 fallback (last resort)
    try:
        fb_df = _fetch_yfinance_fallback(sym)
        if not fb_df.is_empty():
            return {
                "symbol": sym,
                "source_name": "Yahoo Finance Top Holdings (Fallback)",
                "source_tier": "yfinance_fallback",
                "as_of_date": None,
                "is_fallback": True,
                "holdings_df": fb_df,
                "error_note": (
                    f"{official_err} {sec_err} Showing Yahoo Finance top holdings fallback."
                ).strip(),
            }
        fb_err = "Yahoo Finance top holdings fallback returned no rows."
    except Exception as exc:
        fb_err = f"Yahoo Finance fallback failed ({exc})."

    raise _TransientHoldingsError(
        {
            "symbol": sym,
            "source_name": "Unavailable",
            "source_tier": "unavailable",
            "as_of_date": None,
            "is_fallback": True,
            "holdings_df": empty_holdings_df(),
            "error_note": f"{official_err} {sec_err} {fb_err}".strip(),
        }
    )


def fetch_etf_holdings(symbol: str) -> dict:
    """Fetch equity holdings for a curated ETF symbol, using official feeds with yfinance fallback.

    Cached for 6 hours when non-empty; empty error results are never cached.
    """
    sym = str(symbol).strip().upper()
    try:
        return _fetch_etf_holdings_cached(sym)
    except _TransientHoldingsError as exc:
        return exc.payload


def _fetch_single_yf_sector(symbol: str) -> tuple[str, str]:
    try:
        info = yf.Ticker(symbol).info
        if isinstance(info, dict):
            return symbol, _clean_sector(info.get("sector"))
    except Exception:
        pass
    return symbol, ""


@st.cache_data(ttl=604800, show_spinner=False)
def _fetch_yf_sectors_cached(symbols: tuple[str, ...]) -> dict[str, str]:
    """Fetch GICS sectors from Yahoo Finance in parallel for a sorted tuple of symbols."""
    if not symbols:
        return {}
    out: dict[str, str] = {}
    workers = min(10, len(symbols))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for sym, sec in pool.map(_fetch_single_yf_sector, symbols):
            if sec:
                out[sym] = sec
    return out


def enrich_missing_sectors(
    holdings_df: pl.DataFrame, target_symbols: tuple[str, ...]
) -> pl.DataFrame:
    """Fill empty/placeholder sectors in holdings_df for target_symbols via Yahoo Finance.

    Returns holdings_df unchanged if nothing needs enrichment or on any failure.
    """
    if (
        holdings_df is None
        or holdings_df.is_empty()
        or not target_symbols
        or "yf_symbol" not in holdings_df.columns
        or "sector" not in holdings_df.columns
    ):
        return holdings_df

    try:
        target_set = {str(s).strip() for s in target_symbols if str(s).strip()}
        if not target_set:
            return holdings_df

        yf_symbols = holdings_df["yf_symbol"].to_list()
        sectors = holdings_df["sector"].to_list()

        missing_symbols = tuple(
            sorted(
                {
                    sym
                    for sym, sec in zip(yf_symbols, sectors)
                    if sym in target_set and not _clean_sector(sec)
                }
            )
        )
        if not missing_symbols:
            return holdings_df

        fetched = _fetch_yf_sectors_cached(missing_symbols)
        if not fetched:
            return holdings_df

        new_sectors = [
            fetched[sym]
            if (sym in target_set and not _clean_sector(sec) and sym in fetched)
            else ("" if sec is None else str(sec))
            for sym, sec in zip(yf_symbols, sectors)
        ]
        return holdings_df.with_columns(pl.Series("sector", new_sectors, dtype=pl.Utf8))
    except Exception:
        return holdings_df
