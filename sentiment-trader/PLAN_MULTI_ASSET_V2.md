# Cortex AI — Multi-Asset Support Plan (v2)

## Requirements
1. User adds tickers via Settings page
2. Knowledge separated per asset (no cross-contamination)
3. Recommendations per asset with dropdown selector on UX
4. Configurable timeframe definitions per asset class (crypto vs stocks)
5. Preserve all existing BTC data during migration

---

## Code Scan: 67 Hardcoded References Found

### Backend (48 references)

| # | File | Line | Hardcoded | Change to |
|---|------|------|-----------|-----------|
| 1 | config.py | 45 | `scrape_symbols: str = "BTCUSD"` | Read from symbols.json |
| 2 | config.py | 44 | `scrape_exchange: str = "BINANCE"` | Remove — per-symbol in registry |
| 3 | config.py | 61 | `default_symbol: str = "BTCUSD"` | Remove — use first active symbol |
| 4 | config.py | 69-71 | Cooldowns hardcoded | Move to registry per asset class |
| 5 | api/analyses.py | 31 | `Query("BTCUSD")` default | Keep as fallback, fine |
| 6 | api/recommendations.py | 21,59 | `Query("BTCUSD")` default | Keep as fallback, fine |
| 7 | api/market.py | 73 | `CoinGeckoProvider()` | Use provider router |
| 8 | api/market.py | 107,140 | `COINGECKO_IDS.get(...)` | Use registry |
| 9 | api/market.py | 44 | `alternative.me` FGI URL | Conditional by asset type |
| 10 | api/system.py | 23 | `last_scrape_times.get("BTCUSD")` | Get all or per-symbol |
| 11 | market/coingecko.py | 9-14 | `COINGECKO_IDS` (4 symbols only) | Dynamic from registry |
| 12 | market/coingecko.py | 20 | `symbol: str = "BTCUSD"` | Remove default |
| 13 | market/coingecko.py | 21 | Fallback to `"bitcoin"` | Error if unknown |
| 14 | market/binance.py | 20 | `symbol: str = "BTCUSD"` | Remove default |
| 15 | scrapers/tradingview_ideas.py | 29 | `exchange: str = "BINANCE"` | Get from registry |
| 16 | scrapers/tradingview_ideas.py | 35 | `symbol: str = "BTCUSD"` | Remove default |
| 17 | tasks/scheduler.py | 130 | `settings.scrape_exchange` | Get per-symbol from registry |
| 18 | tasks/scheduler.py | 365 | `CoinGeckoProvider()` | Use provider router |
| 19 | tasks/scheduler.py | 373 | `settings.default_symbol` | Accept symbol param |
| 20 | tasks/scheduler.py | 404,431,442 | `settings.default_symbol` | Accept symbol param |
| 21 | tasks/scheduler.py | 450-452 | `EVAL_CONFIG` hardcoded | From registry per asset class |
| 22 | tasks/scheduler.py | 483,534 | `settings.default_symbol` | Accept symbol param |
| 23 | engine/recommendation.py | 36 | `"crypto trading advisor"` | Dynamic per asset type |
| 24 | engine/knowledge.py | 28 | `KNOWLEDGE_FILE = Path("knowledge.md")` | Per-symbol path |
| 25 | engine/knowledge.py | 29 | `ARCHIVE_DIR = Path("knowledge_archive")` | Per-symbol path |
| 26 | engine/knowledge.py | 34 | `"crypto"` in prompt | Dynamic per asset type |
| 27 | analyzers/idea_analyzer.py | 24 | `"crypto trading analyst"` | Dynamic per asset type |
| 28 | analyzers/chart_analyzer.py | 14 | `"crypto trading analyst"` | Dynamic per asset type |
| 29 | analyzers/text_analyzer.py | 12 | `"crypto trading analyst"` | Dynamic per asset type |
| 30 | analyzers/sentiment.py | 10-14 | `HALF_LIVES` hardcoded | From registry per asset class |
| 31 | analyzers/sentiment.py | 17-23 | `TIMEFRAME_MAP` (has dup bug) | From registry per asset class |
| 32 | notifications/telegram.py | — | No symbol in messages | Add symbol |
| 33 | notifications/telegram_bot.py | 23 | `KNOWLEDGE_FILE` hardcoded | Per-symbol |
| 34 | notifications/telegram_bot.py | 73 | `get_price("BTCUSD")` | Accept symbol |
| 35 | notifications/telegram_bot.py | 75 | `"BTC Price"` label | Dynamic |
| 36 | notifications/telegram_bot.py | 94,124 | `symbol == "BTCUSD"` | Dynamic |
| 37 | notifications/telegram_bot.py | 29 | `"crypto"` in system prompt | Dynamic |
| 38 | main.py | 44 | `"crypto"` in description | Remove "crypto" |
| 39 | schemas/idea.py | 47 | `symbol: str = "BTCUSD"` | Keep as fallback |
| 40 | schemas/recommendation.py | 29 | `symbol: str = "BTCUSD"` | Keep as fallback |
| 41 | engine/decision.py | 64 | Fallback to "BTCUSD" | Error if unknown |

### Frontend (19 references)

| # | File | Line | Hardcoded | Change to |
|---|------|------|-----------|-----------|
| 42 | Dashboard.tsx | 13 | `const symbol = 'BTCUSD'` | State + selector |
| 43 | Ideas.tsx | 8 | `useState('BTCUSD')` | Dynamic default |
| 44 | Ideas.tsx | 31-33 | 3 hardcoded `<option>` | Dynamic from API |
| 45 | IdeaCarousel.tsx | 60 | `symbol = 'BTCUSD'` default | Fine (prop default) |
| 46 | PriceChart.tsx | 167 | `symbol = 'BTCUSD'` default | Fine (prop default) |
| 47 | TradeSignals.tsx | 205 | `symbol = 'BTCUSD'` default | Fine (prop default) |
| 48 | client.ts | 22,27,34,36,68,70,72 | `= 'BTCUSD'` defaults | Fine (API defaults) |

---

## Architecture: Symbol Registry

### `symbols.json` (new file, user-editable via Settings)

```json
{
  "BTCUSD": {
    "name": "Bitcoin",
    "type": "crypto",
    "active": true,
    "exchange": "BINANCE",
    "provider": "coingecko",
    "provider_id": "bitcoin",
    "fgi_source": "alternative.me",
    "timeframes": {
      "short":  {"label": "< 4H", "max_hours": 4,    "eval_hours": 4,   "correct_pct": 0.5, "hold_pct": 0.5, "cooldown_min": 60,   "half_life_hours": 12},
      "medium": {"label": "1D-3D", "max_hours": 72,  "eval_hours": 48,  "correct_pct": 1.5, "hold_pct": 1.5, "cooldown_min": 360,  "half_life_hours": 72},
      "long":   {"label": "1W+",   "max_hours": null, "eval_hours": 168, "correct_pct": 3.0, "hold_pct": 3.0, "cooldown_min": 1440, "half_life_hours": 336}
    }
  },
  "ETHUSD": {
    "name": "Ethereum",
    "type": "crypto",
    "active": false,
    "exchange": "BINANCE",
    "provider": "coingecko",
    "provider_id": "ethereum",
    "fgi_source": "alternative.me",
    "timeframes": "crypto_default"
  },
  "MSFT": {
    "name": "Microsoft",
    "type": "stock",
    "active": false,
    "exchange": "NASDAQ",
    "provider": "yahoo",
    "provider_id": "MSFT",
    "fgi_source": "vix",
    "timeframes": {
      "short":  {"label": "< 1D",  "max_hours": 8,    "eval_hours": 8,   "correct_pct": 0.5, "hold_pct": 0.5, "cooldown_min": 120,  "half_life_hours": 24},
      "medium": {"label": "1D-2W", "max_hours": 336,  "eval_hours": 96,  "correct_pct": 2.0, "hold_pct": 2.0, "cooldown_min": 720,  "half_life_hours": 168},
      "long":   {"label": "1M+",   "max_hours": null, "eval_hours": 720, "correct_pct": 5.0, "hold_pct": 5.0, "cooldown_min": 2880, "half_life_hours": 720}
    }
  }
}
```

### Design decisions:
- `timeframes: "crypto_default"` → inherits from a default template (avoids copy-paste)
- `active: true/false` → only active symbols get scraped/analyzed/recommended
- `provider_id` → maps to CoinGecko coin ID or Yahoo ticker
- `fgi_source` → "alternative.me" (crypto), "vix" (stocks), or "none"

---

## Implementation Phases

### Phase 0: Data Migration (preserve BTC data)

**Before any code changes:**
1. `knowledge.md` → `knowledge/BTCUSD.md`
2. `knowledge_archive/*.md` → `knowledge_archive/BTCUSD/*.md`
3. `knowledge_backup_*.md` → keep as-is
4. DB: no migration needed (symbol column already exists)
5. Create `symbols.json` with BTCUSD as the only active symbol

### Phase 1: Symbol Registry (`backend/app/registry.py`)

New file that:
- Reads `symbols.json`
- Provides `get_symbol(symbol)`, `get_active_symbols()`, `get_asset_type(symbol)`
- Provides `get_provider(symbol)` → returns correct market provider
- Provides `get_timeframe_config(symbol, timeframe)` → eval thresholds, cooldowns, etc.
- Provides `get_exchange(symbol)` → exchange for scraper
- CRUD operations for Settings page
- Default templates for crypto/stock timeframes

### Phase 2: Yahoo Finance Provider (`backend/app/market/yahoo.py`)

New file:
- `YahooFinanceProvider(BaseMarketProvider)`
- `get_price(symbol)` → current price, 24h change, high/low, volume
- Uses `yfinance` package (free, no API key)
- Add `yfinance>=0.2.0` to pyproject.toml

### Phase 3: Provider Router (`backend/app/market/router.py`)

New file:
- `get_market_provider(symbol)` → returns CoinGecko or Yahoo based on registry
- `get_fgi(symbol)` → returns appropriate Fear/Greed data based on asset type

### Phase 4: Per-Symbol Knowledge

**Files changed:**
- `engine/recommendation.py`:
  - `KNOWLEDGE_FILE` → `Path(f"knowledge/{symbol}.md")`
  - `_read_knowledge(symbol, timeframe)` → reads from per-symbol file
  - `_update_knowledge(updates, symbol, timeframe)` → writes to per-symbol file
- `engine/knowledge.py`:
  - `consolidate_knowledge(symbol)` → consolidates one symbol's knowledge
  - Archive: `knowledge_archive/{symbol}/{date}.md`
  - Daily cron: loop through active symbols
- `api/system.py`:
  - `/memory?symbol=BTCUSD` → filter by symbol
  - `/memory/archive?symbol=BTCUSD&date=2026-03-15`
- `notifications/telegram_bot.py`:
  - Knowledge file path per symbol

### Phase 5: Multi-Symbol Scheduler

**Files changed:**
- `tasks/scheduler.py`:
  - `scheduled_scrape()` → already loops symbols (via `settings.scrape_symbols`), change to use registry
  - `generate_recommendation(timeframe)` → `generate_recommendation(symbol, timeframe)`
  - Rec cron jobs: loop through active symbols for each timeframe
  - `EVAL_CONFIG` → read from registry per symbol
  - `COOLDOWNS` → read from registry per symbol
  - Market provider: from registry, not hardcoded CoinGecko
  - FGI: from registry, conditional source

### Phase 6: Asset-Aware Prompts

**Files changed:**
- `analyzers/idea_analyzer.py`: `"crypto trading analyst"` → `f"{asset_type} trading analyst"`
- `analyzers/chart_analyzer.py`: same
- `analyzers/text_analyzer.py`: same
- `engine/recommendation.py`: `"crypto trading advisor"` → dynamic
- `engine/knowledge.py`: consolidation prompt → dynamic
- `notifications/telegram_bot.py`: system prompt → dynamic
- `main.py`: description → remove "crypto"

### Phase 7: Market API Updates

**Files changed:**
- `api/market.py`:
  - `GET /{symbol}` → use provider router
  - `GET /{symbol}/chart` → route to CoinGecko or Yahoo
  - `GET /{symbol}/ohlc` → route to CoinGecko or Yahoo
  - `GET /fear-greed/{symbol}` → conditional (alternative.me / VIX / none)
  - Keep caching, just route dynamically
- `market/coingecko.py`:
  - Remove `COINGECKO_IDS` → get from registry
  - Remove fallback to "bitcoin"

### Phase 8: Frontend — Symbol Selector

**New: Global symbol context**

Option A: URL-based (`?symbol=BTCUSD` on every page)
Option B: React Context + localStorage (selected symbol persists across pages)
**→ Go with Option B** — cleaner UX, symbol persists

**New file: `src/contexts/SymbolContext.tsx`**
- Provides `useSymbol()` hook
- Fetches available symbols from `GET /api/v1/system/symbols`
- Stores selected symbol in localStorage
- Defaults to first active symbol

**Files changed:**
- `Dashboard.tsx`: replace hardcoded symbol with `useSymbol()`
- `Ideas.tsx`: replace hardcoded dropdown with dynamic from context
- `Memory.tsx`: add symbol filter
- `IdeaCarousel.tsx`: uses prop (already works)
- `PriceChart.tsx`: uses prop (already works)
- `TradeSignals.tsx`: uses prop (already works)
- `FearGreedGauge.tsx`: accept symbol, conditional rendering for stocks
- `Layout.tsx`: add compact symbol selector in nav bar
- `App.tsx`: wrap with SymbolProvider

### Phase 9: Settings — Symbol Management

**New API endpoints:**
- `GET /api/v1/system/symbols` → list all symbols with metadata
- `POST /api/v1/system/symbols` → add new symbol
- `PUT /api/v1/system/symbols/{symbol}` → update symbol (activate/deactivate, change config)
- `DELETE /api/v1/system/symbols/{symbol}` → remove symbol

**Settings page additions:**
- Symbol list with active/inactive toggle
- "Add Symbol" form: ticker, name, type (crypto/stock), exchange
- Per-symbol timeframe configuration (collapsible)
- "Apply" button that saves to symbols.json and restarts relevant cron jobs

### Phase 10: Telegram Updates

**Files changed:**
- `notifications/telegram.py`: add symbol to notification messages
- `notifications/telegram_bot.py`:
  - Commands accept optional symbol: `/signal BTCUSD`, `/signal MSFT`
  - Default to all active symbols or first active
  - Chat context includes selected/relevant symbol
  - `/price` shows all active symbols or specified one

---

## Timeframe Differences: Crypto vs Stocks

### Crypto (24/7 market)
| TF | Range | Eval after | Correct | HOLD wrong if | Cooldown | Half-life |
|----|-------|-----------|---------|---------------|----------|-----------|
| Short | < 4H | 4h | ±0.5% | >0.5% either way | 1h | 12h |
| Medium | 1D-3D | 48h | ±1.5% | >1.5% | 6h | 72h |
| Long | 1W+ | 7d | ±3.0% | >3.0% | 24h | 336h |

### Stocks (6.5h/day, Mon-Fri)
| TF | Range | Eval after | Correct | HOLD wrong if | Cooldown | Half-life |
|----|-------|-----------|---------|---------------|----------|-----------|
| Short | < 1D | 8h (1 trading day) | ±0.5% | >0.5% | 2h | 24h |
| Medium | 1D-2W | 96h (4 trading days) | ±2.0% | >2.0% | 12h | 168h |
| Long | 1M+ | 720h (30 days) | ±5.0% | >5.0% | 48h | 720h |

### Why different:
- Stocks trade 6.5h/day → a "4H idea" is almost a full trading day
- Stocks have weekends → swing trades need more calendar time
- Stocks typically have lower volatility than crypto → wider thresholds for long-term

---

## Files Created/Changed Summary

| File | Action | Phase |
|------|--------|-------|
| `symbols.json` | **NEW** | 0 |
| `knowledge/BTCUSD.md` | **MIGRATE** from knowledge.md | 0 |
| `knowledge_archive/BTCUSD/` | **MIGRATE** from knowledge_archive/ | 0 |
| `backend/app/registry.py` | **NEW** | 1 |
| `backend/app/market/yahoo.py` | **NEW** | 2 |
| `backend/app/market/router.py` | **NEW** | 3 |
| `backend/app/engine/recommendation.py` | UPDATE | 4,6 |
| `backend/app/engine/knowledge.py` | UPDATE | 4,6 |
| `backend/app/tasks/scheduler.py` | UPDATE | 5 |
| `backend/app/analyzers/idea_analyzer.py` | UPDATE | 6 |
| `backend/app/analyzers/chart_analyzer.py` | UPDATE | 6 |
| `backend/app/analyzers/text_analyzer.py` | UPDATE | 6 |
| `backend/app/analyzers/sentiment.py` | UPDATE | 5 |
| `backend/app/api/market.py` | UPDATE | 7 |
| `backend/app/api/system.py` | UPDATE | 9 |
| `backend/app/market/coingecko.py` | UPDATE | 7 |
| `backend/app/config.py` | UPDATE | 1 |
| `backend/app/main.py` | UPDATE | 6 |
| `backend/app/notifications/telegram.py` | UPDATE | 10 |
| `backend/app/notifications/telegram_bot.py` | UPDATE | 10 |
| `backend/pyproject.toml` | UPDATE (add yfinance) | 2 |
| `frontend/src/contexts/SymbolContext.tsx` | **NEW** | 8 |
| `frontend/src/pages/Dashboard.tsx` | UPDATE | 8 |
| `frontend/src/pages/Ideas.tsx` | UPDATE | 8 |
| `frontend/src/pages/Memory.tsx` | UPDATE | 8 |
| `frontend/src/pages/Settings.tsx` | UPDATE | 9 |
| `frontend/src/components/Layout.tsx` | UPDATE | 8 |
| `frontend/src/components/FearGreedGauge.tsx` | UPDATE | 8 |
| `frontend/src/api/client.ts` | UPDATE | 8,9 |
| `frontend/src/App.tsx` | UPDATE | 8 |

**Total: 6 new files, 24 updated files**

---

## Risk Mitigation (Requirement 5)

### Data preservation checklist:
- [ ] Backup `knowledge.md` before migration
- [ ] Backup `knowledge_archive/` before migration
- [ ] Verify DB has no hardcoded symbol assumptions
- [ ] Test that existing BTC ideas/analyses/recommendations still load after changes
- [ ] Verify costs.jsonl entries don't need migration (they reference idea_id, not symbol directly)
- [ ] Verify jobs.jsonl doesn't need migration
- [ ] Run migration script that moves files, NOT deletes originals (keep copies)

### Rollback plan:
- Keep `knowledge_backup_*.md` files
- Phase 0 migration is file moves only — reversible
- DB is unchanged — no migration needed
- `symbols.json` is additive — removing it falls back to defaults

---

## Cost Impact

Each new active symbol adds:
- Scrape: ~0 cost (HTTP calls to TradingView + S3)
- Analysis: ~$0.02/idea × ~120 ideas = ~$2.40 initial + ~$0.50/day
- Short rec: ~$0.50/call × 48/day = ~$24/day
- Medium rec: ~$0.50/call × 6/day = ~$3/day
- Long rec: ~$0.50/call × 2/day = ~$1/day
- Knowledge consolidation: ~$1/day

**Per additional symbol: ~$28-30/day in API costs**

Consider: only generate recs for symbols user is actively watching, not all configured symbols.

---

## Estimated Effort

| Phase | Time |
|-------|------|
| 0. Data migration | 15 min |
| 1. Symbol registry | 1 hour |
| 2. Yahoo Finance provider | 1 hour |
| 3. Provider router | 30 min |
| 4. Per-symbol knowledge | 1 hour |
| 5. Multi-symbol scheduler | 1.5 hours |
| 6. Asset-aware prompts | 30 min |
| 7. Market API updates | 1 hour |
| 8. Frontend symbol selector | 1 hour |
| 9. Settings symbol management | 1 hour |
| 10. Telegram updates | 30 min |
| **Total** | **~9 hours** |
