# Cortex AI — Multi-Asset Support Plan

## Goal
Extend Cortex AI to support stocks (MSFT, TSLA, AAPL) alongside crypto (BTCUSD, ETHUSD), with a single unified system.

---

## Current State

### What works for stocks as-is
- TradingView scraper (ideas exist for any asset)
- Chart image download (same S3 pattern)
- Database models (generic `symbol` field)
- Sentiment aggregation logic
- API endpoint structure (all accept `?symbol=`)
- Frontend components (accept `symbol` prop)

### What breaks for stocks (7 items)

| # | Issue | Why | Fix |
|---|-------|-----|-----|
| 1 | Market data provider | CoinGecko = crypto only | Add Yahoo Finance provider |
| 2 | Price chart / OHLC | CoinGecko endpoints | Route to stock provider |
| 3 | Fear & Greed Index | alternative.me = Bitcoin only | Use VIX/CNN for stocks |
| 4 | Scraper exchange | `SCRAPE_EXCHANGE=BINANCE` | Stocks need NASDAQ/NYSE |
| 5 | All prompts say "crypto" | Hardcoded in analyzer + rec engine | Make asset-class aware |
| 6 | Frontend hardcoded symbols | Dropdowns only show crypto | Dynamic symbol list |
| 7 | Market hours | Crypto = 24/7, stocks = 9:30-4 ET | Market-hours awareness |

---

## Implementation Plan

### Phase 1: Symbol Registry

**File: `backend/app/registry.py` (NEW)**

Central mapping that drives all asset-specific behavior:

```python
SYMBOL_REGISTRY = {
    "BTCUSD": {
        "type": "crypto",
        "name": "Bitcoin",
        "exchange": "BINANCE",
        "provider": "coingecko",
        "coingecko_id": "bitcoin",
        "fgi_source": "alternative.me",
        "market_hours": "24/7",
    },
    "ETHUSD": {
        "type": "crypto",
        "name": "Ethereum",
        "exchange": "BINANCE",
        "provider": "coingecko",
        "coingecko_id": "ethereum",
        "fgi_source": "alternative.me",
        "market_hours": "24/7",
    },
    "MSFT": {
        "type": "stock",
        "name": "Microsoft",
        "exchange": "NASDAQ",
        "provider": "yahoo",
        "yahoo_ticker": "MSFT",
        "fgi_source": "cnn",
        "market_hours": "US",
    },
    "TSLA": {
        "type": "stock",
        "name": "Tesla",
        "exchange": "NASDAQ",
        "provider": "yahoo",
        "yahoo_ticker": "TSLA",
        "fgi_source": "cnn",
        "market_hours": "US",
    },
    "AAPL": {
        "type": "stock",
        "name": "Apple",
        "exchange": "NASDAQ",
        "provider": "yahoo",
        "yahoo_ticker": "AAPL",
        "fgi_source": "cnn",
        "market_hours": "US",
    },
}

def get_symbol_info(symbol: str) -> dict:
    return SYMBOL_REGISTRY.get(symbol.upper(), SYMBOL_REGISTRY.get("BTCUSD"))

def get_asset_type(symbol: str) -> str:
    return get_symbol_info(symbol)["type"]

def get_all_symbols() -> list[str]:
    return list(SYMBOL_REGISTRY.keys())
```

**New API endpoint: `GET /api/v1/system/symbols`**
- Returns available symbols with metadata
- Frontend uses this to populate dropdowns dynamically

### Phase 2: Yahoo Finance Market Provider

**File: `backend/app/market/yahoo.py` (NEW)**
**Package: `yfinance` (free, no API key needed)**

```python
class YahooFinanceProvider(BaseMarketProvider):
    async def get_price(self, symbol: str) -> dict:
        # Uses yfinance to get current price, 24h change, high/low, volume

    async def get_chart(self, symbol: str, days: int) -> list:
        # Historical price data for line chart

    async def get_ohlc(self, symbol: str, days: int) -> list:
        # OHLC candlestick data
```

**Install:** Add `yfinance>=0.2.0` to `pyproject.toml`

### Phase 3: Provider Router

**File: `backend/app/market/router.py` (NEW)**

```python
def get_provider(symbol: str) -> BaseMarketProvider:
    info = get_symbol_info(symbol)
    if info["provider"] == "coingecko":
        return CoinGeckoProvider()
    elif info["provider"] == "yahoo":
        return YahooFinanceProvider()
    raise ValueError(f"No provider for {symbol}")
```

**Update `backend/app/api/market.py`:**
- Replace hardcoded `CoinGeckoProvider()` with `get_provider(symbol)`
- Update chart/ohlc endpoints similarly
- Fear & Greed: route to alternative.me for crypto, CNN/VIX for stocks

### Phase 4: Asset-Aware Prompts

**File: `backend/app/analyzers/idea_analyzer.py`**
- Change: `"You are a crypto trading analyst"`
- To: `f"You are a {asset_type} trading analyst"` where asset_type comes from registry

**File: `backend/app/engine/recommendation.py`**
- Same change for recommendation prompt
- Add asset-specific context (e.g., "Note: US stocks trade 9:30 AM - 4:00 PM ET")

### Phase 5: Multi-Symbol Scraper Config

**File: `backend/app/config.py`**
- Change `scrape_exchange` from a single value to per-symbol (handled by registry)
- `scrape_symbols: str = "BTCUSD"` already supports comma-separated

**File: `backend/app/scrapers/tradingview_ideas.py`**
- Update to get exchange from registry instead of config:
  ```python
  exchange = get_symbol_info(symbol)["exchange"]
  ```

**File: `backend/app/tasks/scheduler.py`**
- `generate_recommendation()` — accept symbol parameter
- `generate_short/medium/long_recommendation()` — loop through all configured symbols
- Use `get_provider(symbol)` instead of hardcoded CoinGecko

### Phase 6: Per-Symbol Knowledge Files

**Current:** Single `knowledge.md` for all symbols
**New:** `knowledge_{symbol}.md` — e.g., `knowledge_BTCUSD.md`, `knowledge_MSFT.md`

**File: `backend/app/engine/recommendation.py`**
- Update `_read_knowledge()` and `_update_knowledge()` to accept symbol
- `KNOWLEDGE_FILE = Path(f"knowledge_{symbol}.md")`

### Phase 7: Frontend Dynamic Symbol Selector

**File: `frontend/src/pages/Dashboard.tsx`**
- Replace `const symbol = 'BTCUSD'` with state + dropdown
- Fetch available symbols from `GET /api/v1/system/symbols`
- Store selected symbol in URL params or localStorage

**File: `frontend/src/pages/Ideas.tsx`**
- Replace hardcoded `<option>` tags with dynamic list

**File: `frontend/src/api/client.ts`**
- Remove hardcoded BTCUSD defaults (use empty string, let backend handle)

### Phase 8: Telegram Notifications

**File: `backend/app/notifications/telegram.py`**
- Add symbol to notification function signature
- Include symbol in message: `"🟢 MSFT LONG Signal — Medium-term"`

---

## Files Changed/Created Summary

| File | Action |
|------|--------|
| `backend/app/registry.py` | **NEW** — symbol registry |
| `backend/app/market/yahoo.py` | **NEW** — Yahoo Finance provider |
| `backend/app/market/router.py` | **NEW** — provider router |
| `backend/app/api/market.py` | UPDATE — use provider router |
| `backend/app/api/system.py` | UPDATE — add /symbols endpoint |
| `backend/app/analyzers/idea_analyzer.py` | UPDATE — asset-aware prompts |
| `backend/app/engine/recommendation.py` | UPDATE — asset-aware prompts + per-symbol knowledge |
| `backend/app/scrapers/tradingview_ideas.py` | UPDATE — exchange from registry |
| `backend/app/tasks/scheduler.py` | UPDATE — multi-symbol recs + provider router |
| `backend/app/config.py` | UPDATE — remove crypto-specific defaults |
| `backend/app/notifications/telegram.py` | UPDATE — add symbol to messages |
| `backend/app/main.py` | UPDATE — remove "crypto" from description |
| `backend/pyproject.toml` | UPDATE — add yfinance dependency |
| `frontend/src/pages/Dashboard.tsx` | UPDATE — symbol selector |
| `frontend/src/pages/Ideas.tsx` | UPDATE — dynamic symbol dropdown |
| `frontend/src/api/client.ts` | UPDATE — remove hardcoded defaults |
| `frontend/src/components/FearGreedGauge.tsx` | UPDATE — conditional FGI source |

---

## Considerations

### Market Hours
- Crypto trades 24/7 — scraper and rec engine run continuously
- US stocks trade 9:30 AM - 4:00 PM ET (Mon-Fri)
- **Options:**
  - Skip scraping/recommendations outside market hours for stocks
  - Or: still scrape ideas (people post outside hours) but note market status
  - Show "Market Closed" indicator on dashboard for stocks

### Fear & Greed Sources
- **Crypto:** alternative.me Bitcoin Fear & Greed (0-100)
- **Stocks:** CNN Fear & Greed Index (0-100, same scale)
  - CNN doesn't have a free API — may need to scrape or use a proxy
  - Alternative: Use VIX as a proxy (inverse: high VIX = fear)

### Cost Impact
- Each new symbol = same number of Claude API calls for analysis + recommendations
- Adding 3 stocks = roughly 4x the current cost
- Consider: only analyze symbols user has actively selected

### Recommendation Cadence per Asset Type
- Crypto: current cadence (15/30/120 min) — markets are always open
- Stocks: reduce frequency outside market hours
  - During market hours: same as crypto
  - Outside hours: only long-term recs, less frequently

---

## Effort Estimate

| Phase | Time |
|-------|------|
| 1. Symbol Registry | 30 min |
| 2. Yahoo Finance Provider | 1 hour |
| 3. Provider Router | 30 min |
| 4. Asset-Aware Prompts | 30 min |
| 5. Multi-Symbol Scraper | 30 min |
| 6. Per-Symbol Knowledge | 30 min |
| 7. Frontend Symbol Selector | 30 min |
| 8. Telegram Updates | 15 min |
| **Total** | **~4 hours** |
