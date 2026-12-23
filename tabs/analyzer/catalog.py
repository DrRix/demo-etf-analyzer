"""Curated Equity Index ETF catalog and pricing scope defaults (Polars/Python only)."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class EtfInfo:
    """Metadata and official holdings feed configuration for a curated equity index ETF."""

    symbol: str
    name: str
    category: str
    index_tracked: str
    issuer: str
    is_international: bool
    approx_holdings: int
    feed_config: dict = field(default_factory=dict)


CATEGORIES: list[str] = [
    "US Broad Market",
    "US GICS Sectors",
    "International & EM",
]


def _spdr_config(slug: str) -> dict:
    return {
        "provider": "spdr",
        "url": (
            "https://www.ssga.com/us/en/intermediary/etfs/library-content/"
            f"products/fund-data/etfs/us/holdings-daily-us-en-{slug.lower()}.xlsx"
        ),
    }


def _ishares_config(product_id: str, slug: str, ticker: str) -> dict:
    return {
        "provider": "ishares",
        "product_id": product_id,
        "slug": slug,
        "url": (
            f"https://www.ishares.com/us/products/{product_id}/{slug}/"
            f"1467271812596.ajax?fileType=csv&fileName={ticker.upper()}_holdings&dataType=fund"
        ),
    }


def _invesco_config(
    cusip: str,
    ticker: str,
    *,
    sec_cik: str | None = None,
    sec_series_id: str | None = None,
    nasdaq100_fallback: bool = False,
) -> dict:
    cfg: dict = {
        "provider": "invesco",
        "cusip": cusip,
        "ticker": ticker.upper(),
        "url": (
            "https://dng-api.invesco.com/cache/v1/accounts/en_US/shareclasses/"
            f"{cusip}/holdings/fund?idType=cusip&productType=ETF"
        ),
    }
    if sec_cik:
        cfg["sec_cik"] = sec_cik
    if sec_series_id:
        cfg["sec_series_id"] = sec_series_id
    if nasdaq100_fallback:
        cfg["nasdaq100_fallback"] = True
    return cfg


ETF_CATALOG: list[EtfInfo] = [
    # --- US Broad Market ---
    EtfInfo(
        symbol="SPY",
        name="SPDR S&P 500 ETF Trust",
        category="US Broad Market",
        index_tracked="S&P 500",
        issuer="SPDR",
        is_international=False,
        approx_holdings=503,
        feed_config=_spdr_config("spy"),
    ),
    EtfInfo(
        symbol="QQQ",
        name="Invesco QQQ Trust",
        category="US Broad Market",
        index_tracked="Nasdaq-100",
        issuer="Invesco",
        is_international=False,
        approx_holdings=101,
        feed_config=_invesco_config(
            "46090E103",
            "QQQ",
            sec_cik="0001067839",
            nasdaq100_fallback=True,
        ),
    ),
    EtfInfo(
        symbol="DIA",
        name="SPDR Dow Jones Industrial Average ETF Trust",
        category="US Broad Market",
        index_tracked="Dow Jones Industrial Average",
        issuer="SPDR",
        is_international=False,
        approx_holdings=30,
        feed_config=_spdr_config("dia"),
    ),
    EtfInfo(
        symbol="OEF",
        name="iShares S&P 100 ETF",
        category="US Broad Market",
        index_tracked="S&P 100",
        issuer="iShares",
        is_international=False,
        approx_holdings=101,
        feed_config=_ishares_config("239723", "ishares-sp-100-etf", "OEF"),
    ),
    EtfInfo(
        symbol="MDY",
        name="SPDR S&P MidCap 400 ETF Trust",
        category="US Broad Market",
        index_tracked="S&P MidCap 400",
        issuer="SPDR",
        is_international=False,
        approx_holdings=401,
        feed_config=_spdr_config("mdy"),
    ),
    EtfInfo(
        symbol="IWM",
        name="iShares Russell 2000 ETF",
        category="US Broad Market",
        index_tracked="Russell 2000",
        issuer="iShares",
        is_international=False,
        approx_holdings=1980,
        feed_config=_ishares_config("239710", "ishares-russell-2000-etf", "IWM"),
    ),
    EtfInfo(
        symbol="RSP",
        name="Invesco S&P 500 Equal Weight ETF",
        category="US Broad Market",
        index_tracked="S&P 500 Equal Weight",
        issuer="Invesco",
        is_international=False,
        approx_holdings=503,
        feed_config=_invesco_config(
            "46137V357",
            "RSP",
            sec_cik="0001209466",
            sec_series_id="S000060812",
        ),
    ),
    # --- US GICS Sectors (SPDR Select Sector) ---
    EtfInfo(
        symbol="XLK",
        name="Technology Select Sector SPDR Fund",
        category="US GICS Sectors",
        index_tracked="Technology Select Sector",
        issuer="SPDR",
        is_international=False,
        approx_holdings=69,
        feed_config=_spdr_config("xlk"),
    ),
    EtfInfo(
        symbol="XLF",
        name="Financial Select Sector SPDR Fund",
        category="US GICS Sectors",
        index_tracked="Financial Select Sector",
        issuer="SPDR",
        is_international=False,
        approx_holdings=73,
        feed_config=_spdr_config("xlf"),
    ),
    EtfInfo(
        symbol="XLV",
        name="Health Care Select Sector SPDR Fund",
        category="US GICS Sectors",
        index_tracked="Health Care Select Sector",
        issuer="SPDR",
        is_international=False,
        approx_holdings=61,
        feed_config=_spdr_config("xlv"),
    ),
    EtfInfo(
        symbol="XLY",
        name="Consumer Discretionary Select Sector SPDR Fund",
        category="US GICS Sectors",
        index_tracked="Consumer Discretionary Select Sector",
        issuer="SPDR",
        is_international=False,
        approx_holdings=51,
        feed_config=_spdr_config("xly"),
    ),
    EtfInfo(
        symbol="XLC",
        name="Communication Services Select Sector SPDR Fund",
        category="US GICS Sectors",
        index_tracked="Communication Services Select Sector",
        issuer="SPDR",
        is_international=False,
        approx_holdings=23,
        feed_config=_spdr_config("xlc"),
    ),
    EtfInfo(
        symbol="XLI",
        name="Industrial Select Sector SPDR Fund",
        category="US GICS Sectors",
        index_tracked="Industrial Select Sector",
        issuer="SPDR",
        is_international=False,
        approx_holdings=78,
        feed_config=_spdr_config("xli"),
    ),
    EtfInfo(
        symbol="XLP",
        name="Consumer Staples Select Sector SPDR Fund",
        category="US GICS Sectors",
        index_tracked="Consumer Staples Select Sector",
        issuer="SPDR",
        is_international=False,
        approx_holdings=38,
        feed_config=_spdr_config("xlp"),
    ),
    EtfInfo(
        symbol="XLE",
        name="Energy Select Sector SPDR Fund",
        category="US GICS Sectors",
        index_tracked="Energy Select Sector",
        issuer="SPDR",
        is_international=False,
        approx_holdings=23,
        feed_config=_spdr_config("xle"),
    ),
    EtfInfo(
        symbol="XLU",
        name="Utilities Select Sector SPDR Fund",
        category="US GICS Sectors",
        index_tracked="Utilities Select Sector",
        issuer="SPDR",
        is_international=False,
        approx_holdings=31,
        feed_config=_spdr_config("xlu"),
    ),
    EtfInfo(
        symbol="XLRE",
        name="Real Estate Select Sector SPDR Fund",
        category="US GICS Sectors",
        index_tracked="Real Estate Select Sector",
        issuer="SPDR",
        is_international=False,
        approx_holdings=31,
        feed_config=_spdr_config("xlre"),
    ),
    EtfInfo(
        symbol="XLB",
        name="Materials Select Sector SPDR Fund",
        category="US GICS Sectors",
        index_tracked="Materials Select Sector",
        issuer="SPDR",
        is_international=False,
        approx_holdings=28,
        feed_config=_spdr_config("xlb"),
    ),
    # --- International & EM (iShares) ---
    EtfInfo(
        symbol="EFA",
        name="iShares MSCI EAFE ETF",
        category="International & EM",
        index_tracked="MSCI EAFE",
        issuer="iShares",
        is_international=True,
        approx_holdings=730,
        feed_config=_ishares_config("239623", "ishares-msci-eafe-etf", "EFA"),
    ),
    EtfInfo(
        symbol="EEM",
        name="iShares MSCI Emerging Markets ETF",
        category="International & EM",
        index_tracked="MSCI Emerging Markets",
        issuer="iShares",
        is_international=True,
        approx_holdings=1250,
        feed_config=_ishares_config("239637", "ishares-msci-emerging-markets-etf", "EEM"),
    ),
    EtfInfo(
        symbol="EZU",
        name="iShares MSCI Eurozone ETF",
        category="International & EM",
        index_tracked="MSCI EMU",
        issuer="iShares",
        is_international=True,
        approx_holdings=225,
        feed_config=_ishares_config("239603", "ishares-msci-eurozone-etf", "EZU"),
    ),
    EtfInfo(
        symbol="EWJ",
        name="iShares MSCI Japan ETF",
        category="International & EM",
        index_tracked="MSCI Japan",
        issuer="iShares",
        is_international=True,
        approx_holdings=200,
        feed_config=_ishares_config("239659", "ishares-msci-japan-etf", "EWJ"),
    ),
    EtfInfo(
        symbol="EWU",
        name="iShares MSCI United Kingdom ETF",
        category="International & EM",
        index_tracked="MSCI United Kingdom",
        issuer="iShares",
        is_international=True,
        approx_holdings=80,
        feed_config=_ishares_config("239621", "ishares-msci-united-kingdom-etf", "EWU"),
    ),
]

_CATALOG_BY_SYMBOL: dict[str, EtfInfo] = {e.symbol.upper(): e for e in ETF_CATALOG}


def get_etf(symbol: str) -> EtfInfo:
    """Return the EtfInfo metadata for a curated ETF symbol (case-insensitive)."""
    key = str(symbol).strip().upper()
    if key not in _CATALOG_BY_SYMBOL:
        raise KeyError(f"Unknown ETF symbol in catalog: {symbol!r}")
    return _CATALOG_BY_SYMBOL[key]


def filter_catalog(category: str = "All") -> list[EtfInfo]:
    """Return catalog ETFs filtered by category, or all ETFs when category == 'All'."""
    if not category or category == "All":
        return list(ETF_CATALOG)
    return [e for e in ETF_CATALOG if e.category == category]


def default_pricing_scope(etf: EtfInfo, actual_count: int | None = None) -> str:
    """Return 'All' for compact ETFs (<= 100 holdings) and 'Top 50' otherwise."""
    count = int(actual_count) if actual_count is not None else int(etf.approx_holdings)
    return "All" if count <= 100 else "Top 50"
