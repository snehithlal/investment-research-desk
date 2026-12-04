-- Every Direct Growth fund in the AMFI file, for the explorer (re-downloadable, never backed up)
CREATE TABLE scheme (
  code TEXT PRIMARY KEY,
  isin TEXT,
  name TEXT NOT NULL,
  fund_house TEXT,
  category TEXT NOT NULL,
  plan_status TEXT NOT NULL CHECK (plan_status IN ('direct_growth','unstated')),
  nav REAL NOT NULL,
  nav_date TEXT NOT NULL,
  history_fetched TEXT
);
CREATE INDEX scheme_category ON scheme (category);
CREATE TABLE scheme_nav (
  code TEXT NOT NULL REFERENCES scheme(code) ON DELETE CASCADE,
  date TEXT NOT NULL, nav REAL NOT NULL,
  PRIMARY KEY (code, date)
);
