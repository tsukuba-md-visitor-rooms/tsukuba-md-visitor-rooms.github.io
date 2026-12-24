"""部屋の予定表（Outlook で Web に公開した ICS）から、予約表の bookings.json を作る。

使い方: python3 scripts/ics2json.py <出力先の docs フォルダ>

- ICS の URL は環境変数 ICS_742・ICS_331 から読む（GitHub の Secrets）。URL はログに出さない
- 環境変数がない部屋は「まだつないでいない」として、空の予約表を書く
- 読み込みに失敗したら終了コード 1 で止まる。公開中のページは前の版のまま残る

予定のタイトルの書き方（Power Automate が付ける。手で足すときも同じ形にする）
    [仮] A | LOTUS | 三嶋 / Mishima
    - 先頭の [仮] は確認待ち。なければ確定
    - 区切りは「|」。席・区分・受入れ教員の順。席は省いてよい（区分 | 受入れ教員）
    - 区分と受入れ教員は「日本語 / English」と書くと、英語の表示で後ろを使う
    - 来訪者の名前は書かない（このファイルは誰でも見られる）
"""
import datetime as dt
import json
import os
import re
import sys
import time
import urllib.request

ROOMS = ("742", "331")
JST = dt.timezone(dt.timedelta(hours=9))
KEEP_PAST_DAYS = 400
KEEP_FUTURE_DAYS = 800
MAXLEN = 60
HOLD = re.compile(r"^\s*(\[仮\]|【仮】|\[hold\]|仮[:：])\s*", re.I)


def unfold(text):
    return re.sub(r"\r?\n[ \t]", "", text).splitlines()


def split_prop(line):
    """'DTSTART;TZID="x:y":2027...' -> ('DTSTART', {'TZID': 'x:y'}, '2027...')"""
    q = False
    for i, c in enumerate(line):
        if c == '"':
            q = not q
        elif c == ":" and not q:
            head, value = line[:i], line[i + 1:]
            break
    else:
        return None
    name, *ps = head.split(";")
    params = {}
    for p in ps:
        k, _, v = p.partition("=")
        params[k.upper()] = v.strip('"')
    return name.upper(), params, value


def unescape(s):
    return re.sub(r"\\([\\;,nN])", lambda m: " " if m.group(1) in "nN" else m.group(1), s)


def to_date(params, value, is_end):
    v = value.strip()
    if params.get("VALUE") == "DATE" or re.fullmatch(r"\d{8}", v):
        d = dt.date(int(v[:4]), int(v[4:6]), int(v[6:8]))
        return d - dt.timedelta(days=1) if is_end else d  # 終日の DTEND は翌日を指す
    m = re.fullmatch(r"(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})(\d{2})(Z?)", v)
    if not m:
        raise ValueError("日時の形が読めない")
    t = dt.datetime(*map(int, m.groups()[:6]))
    if m.group(7) == "Z":
        t = t.replace(tzinfo=dt.timezone.utc).astimezone(JST).replace(tzinfo=None)
    # TZID 付きは、その土地の時刻として日付だけ使う（部屋は日単位で貸す）
    if is_end and (t.hour, t.minute, t.second) == (0, 0, 0):
        return t.date() - dt.timedelta(days=1)
    return t.date()


def pair(s):
    ja, _, en = s.partition(" / ")
    ja, en = ja.strip()[:MAXLEN], (en.strip() or ja.strip())[:MAXLEN]
    return ja, en


def parse_title(title):
    hold = bool(HOLD.match(title))
    t = HOLD.sub("", title).strip()
    parts = [p.strip() for p in re.split(r"[|｜]", t)]
    seat = ""
    if len(parts) >= 3:
        m = re.search(r"([A-Da-d])$", parts[0])
        seat = m.group(1).lower() if m else ""
        parts = parts[1:3]
    prog, host = (parts + [""])[:2]
    ja, en = pair(prog)
    host, host_en = pair(host)
    return dict(seat=seat, ja=ja, en=en, host=host, hostEn=host_en, st="hold" if hold else "ok")


def convert(text, today):
    if "BEGIN:VCALENDAR" not in text:
        raise ValueError("ICS ではない応答")
    lo, hi = today - dt.timedelta(days=KEEP_PAST_DAYS), today + dt.timedelta(days=KEEP_FUTURE_DAYS)
    events, warn, ev, depth = [], [], None, 0
    for line in unfold(text):
        if line == "BEGIN:VEVENT":
            ev, depth = {}, 0
            continue
        if ev is None:
            continue
        if line.startswith("BEGIN:"):
            depth += 1  # VALARM など、中の部品は読まない
            continue
        if line.startswith("END:") and depth:
            depth -= 1
            continue
        if line == "END:VEVENT":
            if ev.get("STATUS", "").upper() != "CANCELLED" and "DTSTART" in ev:
                if "RRULE" in ev:
                    warn.append("繰り返しの予定は最初の回だけを載せた")
                s = to_date(*ev["DTSTART"], False)
                e = to_date(*ev["DTEND"], True) if "DTEND" in ev else s
                e = max(e, s)
                if e >= lo and s <= hi:
                    b = parse_title(unescape(ev.get("SUMMARY", ("", {}, ""))[2]))
                    events.append(dict(b, s=s.isoformat(), e=e.isoformat()))
            ev = None
            continue
        if depth:
            continue
        p = split_prop(line)
        if p:
            name, params, value = p
            ev[name] = (params, value) if name in ("DTSTART", "DTEND") else (name, params, value)
            if name == "STATUS":
                ev["STATUS"] = value
    events.sort(key=lambda b: (b["s"], b["e"], b["seat"]))
    return events, sorted(set(warn))


def fetch(url):
    if not url.startswith("https://"):
        raise ValueError("URL は https で始まるものだけ受け付ける")
    req = urllib.request.Request(url, headers={"User-Agent": "visitor-rooms-sync"})
    last = None
    for wait in (0, 10, 30):
        time.sleep(wait)
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read().decode("utf-8", "replace")
        except Exception as e:  # noqa: BLE001
            last = type(e).__name__
    raise RuntimeError(f"予定表を読めなかった（{last}）")


def main():
    if len(sys.argv) != 2:
        sys.exit("usage: python3 scripts/ics2json.py <docs>")
    docs = sys.argv[1]
    now = dt.datetime.now(JST).replace(microsecond=0)
    failed = False
    for room in ROOMS:
        url = os.environ.get(f"ICS_{room}", "").strip()
        out = dict(generated=now.isoformat(), configured=bool(url), events=[])
        if url:
            try:
                out["events"], warn = convert(fetch(url), now.date())
            except Exception as e:  # noqa: BLE001  URL を含めずに知らせる
                print(f"{room}: {e}", file=sys.stderr)
                failed = True
                continue
            for w in warn:
                print(f"{room}: {w}", file=sys.stderr)
        path = os.path.join(docs, room, "bookings.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
        print(f"{room}: {'予定表から' if url else 'まだつないでいない。空の'}予約表 {len(out['events'])}件 -> {path}")
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
