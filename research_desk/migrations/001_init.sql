CREATE TABLE instrument (
  id INTEGER PRIMARY KEY,
  kind TEXT NOT NULL CHECK (kind IN ('stock','mf')),
  name TEXT NOT NULL,
  symbol TEXT UNIQUE,
  isin TEXT UNIQUE,
  scheme_code TEXT,
  category TEXT,
  asset_class TEXT NOT NULL DEFAULT 'equity_fund',
  sector TEXT,
  is_financial INTEGER NOT NULL DEFAULT 0,
  groww_url TEXT
);

-- Market data (re-downloadable, never backed up)
CREATE TABLE price_eod (
  symbol TEXT NOT NULL, date TEXT NOT NULL,
  open REAL, high REAL, low REAL, close REAL NOT NULL,
  volume REAL, delivery_pct REAL,
  PRIMARY KEY (symbol, date)
);
CREATE TABLE mf_nav (
  instrument_id INTEGER NOT NULL REFERENCES instrument(id) ON DELETE CASCADE,
  date TEXT NOT NULL, nav REAL NOT NULL,
  PRIMARY KEY (instrument_id, date)
);
CREATE TABLE index_eod (
  name TEXT NOT NULL, date TEXT NOT NULL,
  close REAL NOT NULL, change_pct REAL, pe REAL, pb REAL, div_yield REAL,
  PRIMARY KEY (name, date)
);
CREATE TABLE market_breadth (date TEXT PRIMARY KEY, above_200dma_pct REAL NOT NULL, stocks INTEGER NOT NULL);
CREATE TABLE missing_day (source TEXT NOT NULL, date TEXT NOT NULL, reason TEXT, PRIMARY KEY (source, date));
CREATE TABLE job_run (
  id INTEGER PRIMARY KEY, job TEXT NOT NULL, started_at TEXT NOT NULL,
  finished_at TEXT, status TEXT NOT NULL, message TEXT
);

-- Your records (included in backups)
CREATE TABLE holding (
  instrument_id INTEGER PRIMARY KEY REFERENCES instrument(id) ON DELETE CASCADE,
  units REAL, invested REAL, noted_value REAL, as_of TEXT, source TEXT
);
CREATE TABLE sip (
  instrument_id INTEGER PRIMARY KEY REFERENCES instrument(id) ON DELETE CASCADE,
  monthly_amount REAL NOT NULL DEFAULT 0, planned_amount REAL
);
CREATE TABLE txn (
  id INTEGER PRIMARY KEY,
  instrument_id INTEGER NOT NULL REFERENCES instrument(id) ON DELETE CASCADE,
  date TEXT NOT NULL, kind TEXT NOT NULL CHECK (kind IN ('buy','sell')),
  units REAL NOT NULL, amount REAL NOT NULL, fingerprint TEXT NOT NULL UNIQUE
);
CREATE TABLE corporate_action (
  id INTEGER PRIMARY KEY,
  instrument_id INTEGER NOT NULL REFERENCES instrument(id) ON DELETE CASCADE,
  ex_date TEXT NOT NULL, factor REAL NOT NULL CHECK (factor > 0), note TEXT,
  UNIQUE (instrument_id, ex_date)
);
CREATE TABLE fundamental (
  instrument_id INTEGER NOT NULL REFERENCES instrument(id) ON DELETE CASCADE,
  fiscal_year INTEGER NOT NULL, filed_on TEXT,
  sales REAL, profit REAL, ebit REAL, total_assets REAL, current_liabilities REAL,
  equity REAL, borrowings REAL, cfo REAL, capex REAL, eps REAL,
  promoter_pct REAL, pledge_pct REAL, source_url TEXT,
  PRIMARY KEY (instrument_id, fiscal_year)
);
CREATE TABLE thesis (
  instrument_id INTEGER PRIMARY KEY REFERENCES instrument(id) ON DELETE CASCADE,
  status TEXT NOT NULL DEFAULT 'Watchlist',
  conviction INTEGER CHECK (conviction BETWEEN 1 AND 5),
  horizon_years INTEGER, bull_case TEXT, bear_case TEXT, buy_up_to REAL, updated_at TEXT
);
CREATE TABLE thesis_revision (
  id INTEGER PRIMARY KEY,
  instrument_id INTEGER NOT NULL REFERENCES instrument(id) ON DELETE CASCADE,
  saved_at TEXT NOT NULL, snapshot TEXT NOT NULL
);
CREATE TABLE trigger_rule (
  id INTEGER PRIMARY KEY,
  instrument_id INTEGER NOT NULL REFERENCES instrument(id) ON DELETE CASCADE,
  metric TEXT NOT NULL, op TEXT NOT NULL CHECK (op IN ('<','>')),
  threshold REAL NOT NULL, note TEXT
);
CREATE TABLE fund_reference (
  instrument_id INTEGER PRIMARY KEY REFERENCES instrument(id) ON DELETE CASCADE,
  data TEXT NOT NULL
);
CREATE TABLE ai_summary (
  id INTEGER PRIMARY KEY,
  instrument_id INTEGER NOT NULL REFERENCES instrument(id) ON DELETE CASCADE,
  created_at TEXT NOT NULL, provider TEXT NOT NULL, model TEXT NOT NULL, result TEXT NOT NULL
);
CREATE TABLE setting (key TEXT PRIMARY KEY, value TEXT NOT NULL);
