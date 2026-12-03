#!/usr/bin/env python3
"""生存手帳の共有ファイル data.json を操作する（暗号形式はページと同じ: PBKDF2-SHA256 20万回 + AES-256-GCM）

  python3 bpnote_data.py show  <data.json> <合言葉>
  python3 bpnote_data.py meal  <data.json> <合言葉> <YYYY-MM-DD> <b|sa|l|sp|d|s> <料理名> <GmailメッセージID>
  python3 bpnote_data.py merge <data.json> <合言葉> <本文ファイル> <GmailメッセージID>
      本文ファイル: 件名「記録」メールの本文（BPNOTE1:... を含む）。日ごとに新しい方(u)を採用。
  python3 bpnote_data.py done  <data.json> <合言葉> <GmailメッセージID>
      記録に何も加えず、処理済みとしてだけ印を付ける（料理が判別できなかった写真など）。
処理済みのメッセージIDは何もしない（何度実行しても同じ結果）。変更があれば data.json を書き換え "changed" と出す。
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
    ct = AESGCM(_key(pw, salt, ITER)).encrypt(iv, json.dumps(data, ensure_ascii=False).encode(), None)
    return {"v": 1, "salt": b64e(salt), "iter": ITER, "iv": b64e(iv), "ct": b64e(ct)}

def extract_payload(body):
    """本文から BPNOTE1: のあとの暗号データを取り出す。後ろに署名（「iPhoneから送信」等）が続いても読めるよう、
    JSONとして読める最長の部分を採用する。"""
    m = re.search(r"BPNOTE1:([A-Za-z0-9+/=\s]+)", body)
    if not m:
        print("error: no BPNOTE1 payload"); sys.exit(1)
    s = re.sub(r"\s", "", m.group(1))
    for n in range(len(s) - len(s) % 4, 0, -4):
        try:
            o = json.loads(base64.b64decode(s[:n], validate=True))
            if isinstance(o, dict) and "ct" in o:
                return o
        except Exception:
            pass
    print("error: no BPNOTE1 payload"); sys.exit(1)

def load(path, pw):
    if not os.path.exists(path):
        return {"days": {}, "settings": None, "meals": {}, "done": []}
    d = dec(json.load(open(path)), pw)
    for k, v in (("days", {}), ("meals", {}), ("done", [])):
        d.setdefault(k, v)
    d.setdefault("settings", None)
    return d

def save(path, pw, d):
    d["done"] = d["done"][-1000:]
    d["updated"] = int(time.time() * 1000)
    json.dump(enc(d, pw), open(path, "w"))
    print("changed")

if __name__ == "__main__":
    cmd, path, pw = sys.argv[1:4]
    d = load(path, pw)
    if cmd == "show":
        print(json.dumps(d, ensure_ascii=False, indent=1)); sys.exit()
    mid = sys.argv[-1]
    if mid in d["done"]:
        print("skip: already processed"); sys.exit()
    if cmd == "meal":
        date, meal, text = sys.argv[4:7]
        assert re.fullmatch(r"\d{4}-\d\d-\d\d", date) and meal in ("b", "sa", "l", "sp", "d", "s")
        day = d["meals"].setdefault(date, {})
        day[meal] = day[meal] + "、" + text if day.get(meal) else text
    elif cmd == "merge":
        body = open(sys.argv[4], encoding="utf-8").read()
        p = dec(extract_payload(body), pw)
        for k, v in p.get("days", {}).items():
            if not re.fullmatch(r"d\d{4}-\d\d-\d\d", k) or not isinstance(v, dict):
                continue
            if v.get("u", 0) > d["days"].get(k, {}).get("u", 0):
                d["days"][k] = v
        s = p.get("settings")
        if isinstance(s, dict) and s.get("u", 0) > (d["settings"] or {}).get("u", 0):
            d["settings"] = s
    elif cmd == "done":
        pass
    else:
        sys.exit("unknown command")
    d["done"].append(mid)
    save(path, pw, d)
