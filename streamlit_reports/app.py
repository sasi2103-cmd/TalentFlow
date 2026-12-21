from __future__ import annotations
import os, sqlite3
from pathlib import Path
from datetime import date, timedelta
import pandas as pd
import streamlit as st

st.set_page_config(page_title="TalentFlow | Recruitment Analytics", page_icon="📊", layout="wide")
st.title("TalentFlow – Recruitment Analytics")
st.caption("Live, read-only reports from the existing TalentFlow database")

DEFAULT_DB = Path(__file__).resolve().parents[1] / "backend" / "talentflow.db"
DB_PATH = Path(os.getenv("TALENTFLOW_DB_PATH", str(DEFAULT_DB))).expanduser().resolve()

@st.cache_data(ttl=30, show_spinner=False)
def load_table(db_path: str, table: str) -> pd.DataFrame:
    p = Path(db_path)
    if not p.exists():
        return pd.DataFrame()
    # Open the existing SQLite database read-only. Reports cannot modify application data.
    uri = f"file:{p.as_posix()}?mode=ro"
    with sqlite3.connect(uri, uri=True, timeout=10) as con:
        names = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if table not in names:
            return pd.DataFrame()
        return pd.read_sql_query(f'SELECT * FROM "{table}"', con)

if not DB_PATH.exists():
    st.error(f"TalentFlow database not found: {DB_PATH}")
    st.info("Set TALENTFLOW_DB_PATH to the exact path of backend\\talentflow.db, then restart Reports.")
    st.stop()

req = load_table(str(DB_PATH), "requirements")
res = load_table(str(DB_PATH), "resumes")
mat = load_table(str(DB_PATH), "matches")
sub = load_table(str(DB_PATH), "vendors")

if req.empty and res.empty and mat.empty:
    st.warning("The database is connected, but it currently contains no requirement, resume or match records.")

# Normalise optional fields so this report works with older TalentFlow DB versions.
def ensure(df, defaults):
    for c, v in defaults.items():
        if c not in df.columns: df[c] = v
    return df
req = ensure(req, {"customer":"", "title":"", "status":"Open", "location":"", "skills":"", "experience_years":0, "openings":0, "posted_date":""})
res = ensure(res, {"name":"", "filename":"", "email":"", "experience_years":0, "uploaded_at":"", "primary_skill":"", "secondary_skills":""})
mat = ensure(mat, {"requirement_id":0, "resume_id":0, "score":0, "status":"pending", "source":"recruiter", "submitted_at":""})

# Filters
with st.sidebar:
    st.header("Report filters")
    customers = sorted([x for x in req.customer.dropna().astype(str).unique() if x.strip()])
    chosen_customers = st.multiselect("Customer", customers, default=customers)
    statuses = sorted([x for x in req.status.dropna().astype(str).unique() if x.strip()])
    chosen_statuses = st.multiselect("Requirement status", statuses, default=statuses)
    today = date.today()
    start_date = st.date_input("From date", value=today - timedelta(days=365))
    end_date = st.date_input("To date", value=today)
    if st.button("Refresh data"):
        st.cache_data.clear(); st.rerun()

rq = req.copy()
if chosen_customers: rq = rq[rq.customer.astype(str).isin(chosen_customers)]
elif customers: rq = rq.iloc[0:0]
if chosen_statuses: rq = rq[rq.status.astype(str).isin(chosen_statuses)]
elif statuses: rq = rq.iloc[0:0]
if "posted_date" in rq.columns:
    d = pd.to_datetime(rq.posted_date, errors="coerce")
    start_ts = pd.Timestamp(start_date)
    end_ts_exclusive = pd.Timestamp(end_date) + pd.Timedelta(days=1)
    rq = rq[d.isna() | ((d >= start_ts) & (d < end_ts_exclusive))]

rq_ids = set(pd.to_numeric(rq.id, errors="coerce").dropna().astype(int)) if "id" in rq else set()
rs = res.copy()
mm = mat.copy()
if "requirement_id" in mm:
    mm = mm[pd.to_numeric(mm.requirement_id, errors="coerce").isin(rq_ids)]

c1,c2,c3,c4 = st.columns(4)
c1.metric("Requirements", f"{len(rq):,}")
c2.metric("Open positions", f"{pd.to_numeric(rq.openings, errors='coerce').fillna(0).sum():,.0f}")
c3.metric("Candidate profiles", f"{len(rs):,}")
c4.metric("Matches", f"{len(mm):,}")

st.subheader("Recruitment overview")
a,b = st.columns(2)
with a:
    st.markdown("**Requirements by status**")
    if not rq.empty:
        st.bar_chart(rq.status.fillna("Unspecified").astype(str).value_counts())
    else: st.info("No requirements for the selected filters.")
with b:
    st.markdown("**Requirements by customer**")
    if not rq.empty:
        st.bar_chart(rq.customer.fillna("Unspecified").astype(str).value_counts().head(12))
    else: st.info("No customer data available.")

st.subheader("Candidate and matching analytics")
a,b = st.columns(2)
with a:
    st.markdown("**Candidate experience distribution**")
    if not rs.empty:
        exp = pd.to_numeric(rs.experience_years, errors="coerce").dropna()
        if not exp.empty: st.bar_chart(exp.value_counts().sort_index())
        else: st.info("Experience data is not available.")
    else: st.info("No candidate profiles found.")
with b:
    st.markdown("**Match status**")
    if not mm.empty: st.bar_chart(mm.status.fillna("Unspecified").astype(str).value_counts())
    else: st.info("No matches for the selected requirements.")

if not mm.empty:
    mm["score"] = pd.to_numeric(mm.score, errors="coerce").fillna(0)
    st.metric("Average match score", f"{mm.score.mean():.1f}%")

st.subheader("Requirement fulfilment")
if not rq.empty:
    display_cols = [c for c in ["id","customer","req_id","title","status","location","experience_years","max_experience_years","openings","posted_date"] if c in rq.columns]
    st.dataframe(rq[display_cols], use_container_width=True, hide_index=True)
    st.download_button("Download requirements (CSV)", rq[display_cols].to_csv(index=False).encode("utf-8-sig"), "talentflow_requirements_report.csv", "text/csv")
else: st.info("No requirement records to display.")

st.subheader("Candidate profile summary")
if not rs.empty:
    cols = [c for c in ["id","name","filename","email","experience_years","primary_skill","secondary_skills","uploaded_at"] if c in rs.columns]
    st.dataframe(rs[cols], use_container_width=True, hide_index=True)
    st.download_button("Download candidate profiles (CSV)", rs[cols].to_csv(index=False).encode("utf-8-sig"), "talentflow_candidates_report.csv", "text/csv")
else: st.info("No candidate profiles found.")

st.caption(f"Database: {DB_PATH} · Refresh interval: 30 seconds · Read-only reporting")
