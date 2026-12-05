from __future__ import annotations
import streamlit as st
import pandas as pd
import plotly.express as px
from pathlib import Path
from datetime import date
from app.engine import normalize_attendance, build_summary, detect_exceptions, make_employee_summary, export_workbook

st.set_page_config(page_title="Workforce | Attendance Intelligence", page_icon="◈", layout="wide")
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Mono:wght@400;500&family=Manrope:wght@400;500;600;700;800&display=swap');
html, body, [class*="css"] {font-family: 'Manrope', sans-serif;}
.stApp {background:#0b1020;color:#eef2ff}
[data-testid="stSidebar"] {background:#11182b;border-right:1px solid #26314a}
[data-testid="stMetric"] {background:linear-gradient(145deg,#151f35,#11192b);padding:18px 20px;border:1px solid #293650;border-radius:15px}
[data-testid="stMetricLabel"] {color:#9eacc7}
[data-testid="stMetricValue"] {color:#f4f7ff}
.block-container {padding-top:2rem;max-width:1500px}
h1,h2,h3 {letter-spacing:-.04em}
div[data-testid="stDataFrame"] {border:1px solid #293650;border-radius:12px;overflow:hidden}
.stButton>button {border-radius:9px;font-weight:700}
.small-muted {color:#8e9bb5;font-size:13px}
.hero {padding:25px 28px;border:1px solid #283650;border-radius:18px;background:radial-gradient(circle at 85% 15%,#1e3a5f 0,#17233a 28%,#111a2d 72%);margin-bottom:22px}
.pill {display:inline-block;padding:5px 10px;border-radius:99px;background:#183d3b;color:#72e0bd;font-size:11px;font-weight:800;letter-spacing:.08em}
</style>
""", unsafe_allow_html=True)

def demo_data():
    p = Path("data/sample_attendance.csv")
    return pd.read_csv(p) if p.exists() else pd.DataFrame()

st.sidebar.markdown("## ◈ WORKFORCE")
st.sidebar.caption("ATTENDANCE INTELLIGENCE")
page = st.sidebar.radio("WORKSPACE", ["Overview", "Attendance records", "Exception center", "Employee insights", "Data & export"], label_visibility="collapsed")
st.sidebar.divider()
st.sidebar.caption("DATA SOURCE")
uploaded = st.sidebar.file_uploader("Import CSV or Excel", type=["csv","xlsx"])
if uploaded:
    try:
        raw = pd.read_csv(uploaded) if uploaded.name.lower().endswith(".csv") else pd.read_excel(uploaded)
        st.session_state["raw_data"] = raw
        st.sidebar.success(f"{len(raw):,} rows loaded")
    except Exception as e:
        st.sidebar.error(f"Could not read file: {e}")
elif "raw_data" not in st.session_state:
    st.session_state["raw_data"] = demo_data()

raw = st.session_state.get("raw_data", pd.DataFrame())
if raw.empty:
    st.markdown("# Workforce Attendance Intelligence")
    st.info("Upload an attendance CSV/XLSX or load the included sample dataset to get started.")
    if st.button("Load sample dataset"):
        st.session_state["raw_data"] = demo_data()
        st.rerun()
    st.stop()

data, mapping_notes = normalize_attendance(raw)
summary = build_summary(data)
exceptions = detect_exceptions(data)
employees = make_employee_summary(data)

st.markdown(f"""
<div class="hero">
<span class="pill">LIVE WORKSPACE · DATA QUALITY ENABLED</span>
<h1 style="font-size:34px;margin:13px 0 5px;color:#f5f7ff">Attendance, made actionable.</h1>
<div style="color:#a9b7d0">A clear operational view of workforce presence, exceptions, and data quality.</div>
</div>""", unsafe_allow_html=True)

if page == "Overview":
    st.markdown("### Operational overview")
    st.caption(f"Reporting window: {data['date'].min().date()} — {data['date'].max().date()} · {len(data):,} normalized records")
    c1,c2,c3,c4,c5 = st.columns(5)
    c1.metric("Employees", f"{summary['employees']:,}")
    c2.metric("Attendance", f"{summary['attendance']:,}")
    c3.metric("Leave", f"{summary['leave']:,}")
    c4.metric("Absent / missing", f"{summary['missing']:,}")
    c5.metric("Exceptions", f"{len(exceptions):,}", delta=f"{len(exceptions)} to review", delta_color="inverse")
    left,right = st.columns([1.55,1])
    with left:
        st.markdown("#### Daily attendance trend")
        daily = data.groupby(["date","status"]).size().reset_index(name="records")
        fig = px.area(daily, x="date", y="records", color="status", template="plotly_dark",
                      color_discrete_map={"Present":"#58d6b0","Leave":"#8e9dff","Absent":"#ff8b8b","Other":"#f5c36a"})
        fig.update_layout(paper_bgcolor="rgba(0,0,0,0)",plot_bgcolor="rgba(0,0,0,0)",margin=dict(l=5,r=5,t=15,b=5),legend_title="")
        st.plotly_chart(fig,use_container_width=True)
    with right:
        st.markdown("#### Status distribution")
        counts = data["status"].value_counts().rename_axis("status").reset_index(name="records")
        fig2 = px.pie(counts,names="status",values="records",hole=.68,template="plotly_dark",
                      color="status",color_discrete_map={"Present":"#58d6b0","Leave":"#8e9dff","Absent":"#ff8b8b","Other":"#f5c36a"})
        fig2.update_layout(paper_bgcolor="rgba(0,0,0,0)",margin=dict(l=0,r=0,t=15,b=0),legend_title="")
        st.plotly_chart(fig2,use_container_width=True)
    st.markdown("#### Latest records")
    st.dataframe(data.sort_values("date",ascending=False).head(12),use_container_width=True,hide_index=True)
elif page == "Attendance records":
    st.markdown("### Attendance records")
    q = st.text_input("Search employee, NIP, vendor, or status")
    statuses = st.multiselect("Status", sorted(data.status.dropna().unique()), default=sorted(data.status.dropna().unique()))
    view = data[data.status.isin(statuses)]
    if q:
        mask = view.astype(str).apply(lambda col: col.str.contains(q,case=False,na=False)).any(axis=1)
        view = view[mask]
    st.caption(f"{len(view):,} records")
    st.dataframe(view,use_container_width=True,hide_index=True,height=560)
elif page == "Exception center":
    st.markdown("### Exception center")
    st.caption("Potential data-quality conflicts surfaced for human verification. These are flags, not automatic corrections.")
    if exceptions.empty:
        st.success("No exceptions detected in the current dataset.")
    else:
        st.warning(f"{len(exceptions):,} exception(s) require review.")
        kinds = st.multiselect("Exception type",sorted(exceptions.exception_type.unique()),default=sorted(exceptions.exception_type.unique()))
        st.dataframe(exceptions[exceptions.exception_type.isin(kinds)],use_container_width=True,hide_index=True,height=550)
elif page == "Employee insights":
    st.markdown("### Employee insights")
    st.caption("Employee-level totals for the selected dataset.")
    sort = st.selectbox("Sort by",["Present days","Leave days","Total records","Employee"])
    col = {"Present days":"present_days","Leave days":"leave_days","Total records":"total_records","Employee":"employee"}[sort]
    st.dataframe(employees.sort_values(col,ascending=(sort=="Employee")),use_container_width=True,hide_index=True,height=560)
    if not employees.empty:
        top = employees.sort_values("present_days",ascending=False).head(12)
        fig = px.bar(top,x="present_days",y="employee",orientation="h",template="plotly_dark",title="Top employees by recorded attendance")
        fig.update_layout(paper_bgcolor="rgba(0,0,0,0)",plot_bgcolor="rgba(0,0,0,0)",yaxis_title="",xaxis_title="Present days")
        st.plotly_chart(fig,use_container_width=True)
else:
    st.markdown("### Data & export")
    st.markdown("#### Source preview")
    st.dataframe(raw.head(20),use_container_width=True,hide_index=True)
    st.markdown("#### Normalization notes")
    for note in mapping_notes: st.write("•",note)
    st.markdown("#### Export workbook")
    st.caption("The workbook includes normalized records, summary metrics, employee summary, and exception flags.")
    xlsx = export_workbook(data,summary,employees,exceptions)
    st.download_button("↓ Download attendance report (.xlsx)",data=xlsx,file_name="workforce_attendance_report.xlsx",mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",type="primary")
    st.download_button("↓ Download normalized records (.csv)",data=data.to_csv(index=False).encode("utf-8"),file_name="normalized_attendance.csv",mime="text/csv")
st.sidebar.divider()
st.sidebar.markdown("<div class='small-muted'>WORKFORCE v1.0 · Built for operational clarity</div>",unsafe_allow_html=True)
