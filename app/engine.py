from __future__ import annotations
from io import BytesIO
import pandas as pd

ALIASES = {
    "employee": ["employee","name","nama","nama karyawan","full name","staff name"],
    "nip": ["nip","employee id","id karyawan","nik","personnel number"],
    "date": ["date","tanggal","attendance date","work date","tanggal absensi"],
    "status": ["status","attendance status","presensi","kehadiran","keterangan"],
    "vendor": ["vendor","agency","company","perusahaan"],
}

def _clean_col(x):
    return " ".join(str(x).strip().lower().replace("_"," ").replace("-"," ").split())

def normalize_attendance(raw: pd.DataFrame):
    if raw is None or raw.empty:
        raise ValueError("The uploaded dataset is empty.")
    df = raw.copy()
    lookup = {_clean_col(c): c for c in df.columns}
    mapping = {}
    notes = []
    for target, aliases in ALIASES.items():
        found = next((lookup[a] for a in aliases if a in lookup), None)
        if found is not None:
            mapping[target] = found
    required = ["employee","date","status"]
    missing = [x for x in required if x not in mapping]
    if missing:
        raise ValueError("Required columns not detected: " + ", ".join(missing) +
                         ". Expected equivalents of employee/name, date/tanggal, and status/kehadiran.")
    out = pd.DataFrame()
    for target, source in mapping.items():
        out[target] = df[source]
        notes.append(f"Mapped '{source}' → '{target}'.")
    if "nip" not in out: out["nip"] = ""
    if "vendor" not in out: out["vendor"] = ""
    out["employee"] = out["employee"].astype("string").str.strip()
    out["nip"] = out["nip"].astype("string").fillna("").str.strip()
    out["vendor"] = out["vendor"].astype("string").fillna("").str.strip()
    out["date"] = pd.to_datetime(out["date"],errors="coerce",dayfirst=True)
    if out["date"].isna().any():
        notes.append(f"{int(out['date'].isna().sum())} row(s) have invalid dates and were retained for review.")
    raw_status = out["status"].astype("string").fillna("").str.strip()
    s = raw_status.str.lower()
    present = s.isin(["present","hadir","attendance","attend","p","h","in"])
    leave = s.str.contains(r"leave|izin|cuti|sakit|off|libur",regex=True)
    absent = s.isin(["absent","alpha","alpa","tidak hadir","a"])
    out["status"] = "Other"
    out.loc[present,"status"] = "Present"
    out.loc[leave,"status"] = "Leave"
    out.loc[absent,"status"] = "Absent"
    out["source_status"] = raw_status
    out["employee"] = out["employee"].replace("",pd.NA).fillna("Unknown employee")
    out["record_id"] = range(1,len(out)+1)
    out["date"] = out["date"].dt.normalize()
    return out[["record_id","employee","nip","vendor","date","status","source_status"]], notes

def build_summary(df):
    return {
        "employees": int(df.loc[df.employee.ne("Unknown employee"),"employee"].nunique()),
        "attendance": int(df.status.eq("Present").sum()),
        "leave": int(df.status.eq("Leave").sum()),
        "missing": int(df.status.eq("Absent").sum()),
    }

def detect_exceptions(df):
    rows=[]
    valid=df[df.date.notna()].copy()
    # Same employee/date with multiple records
    for (employee, day), group in valid.groupby(["employee","date"],dropna=False):
        if len(group)>1:
            statuses=sorted(group.status.unique().tolist())
            rows.append({"date":day,"employee":employee,"nip":group.nip.dropna().iloc[0] if len(group) else "",
                         "exception_type":"Duplicate employee-date","details":f"{len(group)} records on same date; statuses: {', '.join(statuses)}",
                         "record_ids":", ".join(map(str,group.record_id.tolist()))})
        if group.status.nunique()>1:
            rows.append({"date":day,"employee":employee,"nip":group.nip.dropna().iloc[0] if len(group) else "",
                         "exception_type":"Conflicting statuses","details":"Multiple attendance statuses recorded on the same date.",
                         "record_ids":", ".join(map(str,group.record_id.tolist()))})
    # Missing employee/date/status
    for _,r in df.iterrows():
        issues=[]
        if r.employee=="Unknown employee": issues.append("Missing employee")
        if pd.isna(r.date): issues.append("Invalid or missing date")
        if r.status=="Other": issues.append("Unmapped status")
        if issues:
            rows.append({"date":r.date,"employee":r.employee,"nip":r.nip,"exception_type":"Incomplete / unmapped record",
                         "details":", ".join(issues)+f" (source status: {r.source_status})","record_ids":str(r.record_id)})
    return pd.DataFrame(rows,columns=["date","employee","nip","exception_type","details","record_ids"])

def make_employee_summary(df):
    if df.empty: return pd.DataFrame(columns=["employee","nip","vendor","present_days","leave_days","absent_days","total_records"])
    base=df.groupby("employee",dropna=False).agg(nip=("nip","first"),vendor=("vendor","first"),total_records=("record_id","count")).reset_index()
    counts=df.pivot_table(index="employee",columns="status",values="record_id",aggfunc="count",fill_value=0)
    for status,col in [("Present","present_days"),("Leave","leave_days"),("Absent","absent_days")]:
        base[col]=base.employee.map(counts[status] if status in counts else {}).fillna(0).astype(int)
    return base[["employee","nip","vendor","present_days","leave_days","absent_days","total_records"]]

def export_workbook(data,summary,employees,exceptions):
    bio=BytesIO()
    with pd.ExcelWriter(bio,engine="openpyxl") as writer:
        data.to_excel(writer,index=False,sheet_name="Normalized Records")
        employees.to_excel(writer,index=False,sheet_name="Employee Summary")
        exceptions.to_excel(writer,index=False,sheet_name="Exceptions")
        pd.DataFrame([summary]).to_excel(writer,index=False,sheet_name="Overview")
        for ws in writer.book.worksheets:
            ws.freeze_panes="A2"
            ws.auto_filter.ref=ws.dimensions
            for col in ws.columns:
                letter=col[0].column_letter
                width=min(max(max(len(str(c.value or "")) for c in col)+2,12),42)
                ws.column_dimensions[letter].width=width
    bio.seek(0)
    return bio.getvalue()
