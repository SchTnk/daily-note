#!/usr/bin/env python3
"""生存手帳の data.json を復号して、ページの「CSVをダウンロード」と同じ形式の CSV を書き出す。

  python3 export_csv.py <data.json> <合言葉> <出力CSV>

すべての日付を古い順に出力する。UTF-8（BOM付き）・改行CRLFで、Excelでそのまま開ける。
"""
import sys, csv, io, math, datetime
sys.path.insert(0, __import__("os").path.dirname(__file__))
from bpnote_data import load

MEALS = ["b", "sa", "l", "sp", "d", "s"]


def num(v):
    """JavaScript の String(number) と同じ見た目にする（130.0 → 130）。"""
    if v is None or v == "":
        return ""
    if isinstance(v, bool):
        return str(v)
    if isinstance(v, (int, float)):
        f = float(v)
        return str(int(f)) if f.is_integer() else repr(f)
    return str(v)


def r1(x):
    return math.floor(x * 10 + 0.5) / 10  # Math.round(x*10)/10


def bp_avg(d, p):
    a, b = (d.get("bp") or {}).get(p) or {}, (d.get("bp") or {}).get(p + "2") or {}
    o = {}
    for k in ("sys", "dia", "pulse"):
        v = [x for x in (a.get(k), b.get(k)) if isinstance(x, (int, float)) and not isinstance(x, bool)]
        if v:
            o[k] = r1(sum(v) / len(v))
    return o


def bp_cols(d, p):
    a, b = (d.get("bp") or {}).get(p) or {}, (d.get("bp") or {}).get(p + "2") or {}
    m = bp_avg(d, p)
    return [a.get("sys"), a.get("dia"), a.get("pulse"), b.get("sys"), b.get("dia"), b.get("pulse"),
            m.get("sys"), m.get("dia"), m.get("pulse")]


def tmin(t):
    try:
        h, m = str(t)[:5].split(":")
        return int(h) * 60 + int(m)
    except Exception:
        return None


def sleep_min(days, date):
    prev = (datetime.date.fromisoformat(date) - datetime.timedelta(days=1)).isoformat()
    w = tmin(((days.get("d" + date) or {}).get("sleep") or {}).get("wake"))
    b = tmin(((days.get("d" + prev) or {}).get("sleep") or {}).get("bed"))
    if w is None or b is None:
        return None
    v = (1440 - b) + w if b >= 720 else w - b
    return v if 0 < v < 1200 else None


def hm(v):
    return "" if v is None else f"{v // 60}時間{v % 60:02d}分"


def wt_line(x):
    groups = []
    for g in x.get("sets") or []:
        w, r, s = g.get("w"), g.get("r"), g.get("s")
        if w is None and r is None and s is None:
            continue
        wt = num(w) + "kg" if w is not None else "自重"
        if r is None and s is None:
            groups.append(wt)
        else:
            groups.append(wt + "×" + (num(r) if r is not None else "?") + ("×" + num(s) if s is not None else ""))
    return " ".join(t for t in [x.get("name") or "", "+".join(groups)] if t)


def main(path, pw, out):
    data = load(path, pw)
    days, est = data.get("days") or {}, data.get("meals") or {}
    dates = sorted({v.get("date") for v in days.values() if isinstance(v, dict) and v.get("date")} | set(est))
    head = ["日付", "朝1_上", "朝1_下", "朝1_脈拍", "朝2_上", "朝2_下", "朝2_脈拍", "朝平均_上", "朝平均_下", "朝平均_脈拍",
            "夜1_上", "夜1_下", "夜1_脈拍", "夜2_上", "夜2_下", "夜2_脈拍", "夜平均_上", "夜平均_下", "夜平均_脈拍",
            "体重kg", "起床", "就寝", "睡眠時間_前夜から", "服薬", "運動", "運動_分", "運動_km", "運動_メモ", "ウエイト", "風呂",
            "朝食", "間食_午前", "昼食", "間食_午後", "夕食", "間食_夜", "体調メモ", "プレッシャー", "プレッシャー_メモ", "日記"]
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow(head)
    for dt in dates:
        d = days.get("d" + dt) or {"date": dt}
        ex, sl, pr = d.get("ex") or {}, d.get("sleep") or {}, d.get("press") or {}
        meal = lambda k: "、".join(t for t in [(est.get(dt) or {}).get(k), (d.get("meals") or {}).get(k)] if t)
        row = [dt, *bp_cols(d, "am"), *bp_cols(d, "pm"), d.get("weight"), sl.get("wake"), sl.get("bed"),
               hm(sleep_min(days, dt)), "、".join(sorted((d.get("meds") or {}).keys())),
               ex.get("type"), ex.get("min"), ex.get("km"), ex.get("note"),
               " / ".join(t for t in (wt_line(x) for x in d.get("wt") or []) if t),
               "○" if d.get("bath") else "", *(meal(k) for k in MEALS), d.get("memo"),
               pr.get("lv"), pr.get("note"), d.get("diary")]
        w.writerow([num(v) for v in row])
    with open(out, "w", encoding="utf-8-sig", newline="") as f:
        f.write(buf.getvalue().removesuffix("\r\n"))
    print(f"wrote {len(dates)} days")


if __name__ == "__main__":
    main(*sys.argv[1:4])
