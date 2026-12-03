#!/usr/bin/env python3
"""予定ページの共有ファイル data.json を操作する（暗号形式: PBKDF2-SHA256 20万回 + AES-256-GCM。生存手帳と同じ）

  python3 cal_data.py show  <data.json> <合言葉>
      処理済みのGmailメッセージID一覧と更新時刻を表示する。
  python3 cal_data.py build <data.json> <合言葉> <calendar.txt> [処理済みにするメッセージID ...]
      calendar.txt を読み直して予定一覧を作り、data.json を暗号化して書き換える。
      内容が変わらず、新しいIDも無いときは書き換えない（"unchanged" と出す）。
  python3 cal_data.py done  <data.json> <合言葉> <メッセージID> [...]
      予定には何も加えず、処理済みの印だけ付ける。
"""
import sys, json, os, base64, re, time
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
ITER = 200000
b64e = lambda b: base64.b64encode(b).decode()

def _key(pw, salt, it):
    return PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=it).derive(pw.encode())

def dec(o, pw):
    return json.loads(AESGCM(_key(pw, base64.b64decode(o["salt"]), o["iter"])).decrypt(
        base64.b64decode(o["iv"]), base64.b64decode(o["ct"]), None))

def enc(data, pw):
    salt, iv = os.urandom(16), os.urandom(12)
    ct = AESGCM(_key(pw, salt, ITER)).encrypt(iv, json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode(), None)
    return {"v": 1, "salt": b64e(salt), "iter": ITER, "iv": b64e(iv), "ct": b64e(ct)}

def load(path, pw):
    if not os.path.exists(path) or os.path.getsize(path) == 0:
        return {"days": [], "src": "", "done": []}
    d = dec(json.load(open(path)), pw)
    d.setdefault("days", []); d.setdefault("done", []); d.setdefault("src", "")
    return d

def save(path, pw, d):
    d["done"] = d["done"][-2000:]
    d["updated"] = int(time.time() * 1000)
    json.dump(enc(d, pw), open(path, "w"))
    print("changed")

def parse(text):
    lines = text.split("\n")
    hdr = next((m.group(1) for l in lines[:6] for m in [re.search(r"最終更新: (\d{4}-\d{2}-\d{2})", l)] if m), "")
    start = next((i for i, l in enumerate(lines) if re.match(r"^\d{4}-\d{2}-\d{2} \(", l)), len(lines))
    days, cur = [], None
    for l in lines[start:]:
        m = re.match(r"^(\d{4}-\d{2}-\d{2}) \((.)\)(?:\s*〜\s*(\d{4}-\d{2}-\d{2}) \((.)\))?", l)
        if m:
            cur = {"d": m.group(1), "w": m.group(2), "e": m.group(3), "items": []}; days.append(cur); continue
        if cur is None or not l.strip(): continue
        if l.startswith("---") or l.startswith("（定期") or l.startswith("【打ち"): cur = None; continue
        if not l.startswith("  "): continue
        s = l.strip()
        if s.startswith("★"): continue   # メモ行は載せない
        full = s; kind = "event"
        if s.startswith("└"):
            kind = "follow"; s = s[1:]; t = ""; body = s
            mm = re.match(r"完了確認フォローアップ(（[^）]*）)?：?(.*)", s)
            if mm: t = (mm.group(1) or "").strip("（）"); body = mm.group(2)
        else:
            parts = re.split(r"\s{2,}", s, maxsplit=1)
            if len(parts) == 2 and len(parts[0]) <= 30: t, body = parts
            else: t, body = "", s
        body = re.split(r"\s{2,}(?:※|⇒)|\s+※", body)[0].strip()   # 注記は載せない
        st = ""
        if "【中止】" in t or "【中止】" in body or re.search(r"⇒\s*【?中止", full) or "【不要】" in t: st = "中止"
        elif re.search(r"【完了】|⇒\s*完了|⇒【完了", full): st = "完了"
        elif "【未実施】" in full[:40]: st = "未実施"
        elif "【確認中】" in full: st = "確認中"
        for tag in ["【中止】", "【不要】", "【未実施】", "【完了】"]:
            t = t.replace(tag, "")
            if body.startswith(tag): body = body[len(tag):]
        t, body = t.strip(), body.strip()
        if kind != "follow":
            if "【締切" in body: kind = "deadline"
            elif re.search(r"時刻未指定|時間未定|\d時間$", t): kind = "work"
        if body.startswith("├") or body.startswith("└"):
            body = body[1:]; kind = "sub" if kind == "event" else kind
        cur["items"].append({"t": t, "c": body, "k": kind, "s": st})
    days.sort(key=lambda d: d["d"])
    return hdr, days

def main():
    cmd, path, pw = sys.argv[1], sys.argv[2], sys.argv[3]
    d = load(path, pw)
    if cmd == "show":
        print(json.dumps({"updated": d.get("updated"), "src": d.get("src"), "done": d["done"]}, ensure_ascii=False)); return
    if cmd == "build":
        hdr, days = parse(open(sys.argv[4], encoding="utf-8-sig").read())
        ids = [i for i in sys.argv[5:] if i not in d["done"]]
        if days == d["days"] and hdr == d["src"] and not ids:
            print("unchanged"); return
        d["days"], d["src"] = days, hdr; d["done"] += ids
        save(path, pw, d); return
    if cmd == "done":
        ids = [i for i in sys.argv[4:] if i not in d["done"]]
        if not ids: print("unchanged"); return
        d["done"] += ids; save(path, pw, d); return
    print(__doc__); sys.exit(1)

if __name__ == "__main__":
    main()
