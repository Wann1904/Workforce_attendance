import pandas as pd
from app.engine import normalize_attendance, build_summary, detect_exceptions

def test_normalization_and_summary():
    raw = pd.DataFrame({
        "Nama": ["Ayu", "Bima", "Ayu"],
        "Tanggal": ["01/12/2026", "01/12/2026", "01/12/2026"],
        "Kehadiran": ["Hadir", "Cuti", "Alpha"],
        "NIP": ["001", "002", "001"],
    })
    data, _ = normalize_attendance(raw)
    summary = build_summary(data)
    assert summary["employees"] == 2
    assert summary["attendance"] == 1
    assert summary["leave"] == 1
    assert summary["missing"] == 1
    assert len(detect_exceptions(data)) >= 2
