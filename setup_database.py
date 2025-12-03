# setup_database.py
import pandas as pd
import sqlite3
import os

CSV_PATH = "indian_gov_schemes_enriched.csv"
DB_PATH = "chanakya.db"

if not os.path.exists(CSV_PATH):
    print("CSV file not found:", CSV_PATH)
    raise SystemExit(1)

df = pd.read_csv(CSV_PATH)

# sanitize column names
df.columns = [c.strip().replace(" ", "_") for c in df.columns]

if "schemeCategory" not in df.columns:
    df["schemeCategory"] = "Uncategorized"

# ensure string columns
for c in ["scheme_name", "benefits", "eligibility", "schemeCategory"]:
    if c in df.columns:
        df[c] = df[c].fillna("").astype(str)

conn = sqlite3.connect(DB_PATH)
df.to_sql("schemes", conn, if_exists="replace", index=False)

cur = conn.cursor()
# add a primary key if missing (create an id column)
try:
    cur.execute("ALTER TABLE schemes ADD COLUMN id INTEGER")
    conn.commit()
except Exception:
    # might already exist or not allowed; ignore
    pass

# create indexes to speed up LIKE searches (use lower(...) for case-insensitive)
cur.execute(
    "CREATE INDEX IF NOT EXISTS idx_scheme_name_lower ON schemes(lower(scheme_name))")
cur.execute(
    "CREATE INDEX IF NOT EXISTS idx_benefits_lower ON schemes(lower(benefits))")
cur.execute(
    "CREATE INDEX IF NOT EXISTS idx_eligibility_lower ON schemes(lower(eligibility))")
conn.commit()
conn.close()

print("Database created/updated at", DB_PATH, "with", len(df), "records.")
