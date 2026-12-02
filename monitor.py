#!/usr/bin/env python3
"""Monitors Sabah Parks Kinabalu pages. Prints a JSON report; exit 0 always.
Report keys: urgent (bool), changed (bool), messages (list), first_run (bool)."""
import hashlib, html, json, re, sys, urllib.request, difflib
from pathlib import Path

PAGES = {
    "info": "https://www.sabahparks.org.my/services/mount-kinabalu-climbing",
    "reservation_home": "https://reservation.sabahparks.org.my/",
    "reservation_tickets": "https://reservation.sabahparks.org.my/mountain-climbing/tickets",
}
IGNORE = re.compile(r"^(?:(Last Updated|Updated|Copyright|Last refreshed|Google Analytics)\b|\d{1,3}(?:,\d{3})+$|\d{1,2} \w+ 20\d\d, \d{1,2}:\d{2} [AP]M$)", re.I)  # auto-changing date noise
STATE = Path(__file__).parent / "state.json"
UA = {"User-Agent": "Mozilla/5.0 (personal availability monitor)"}

def fetch(url):
    last = None
    for _ in range(3):
        try:
            req = urllib.request.Request(url, headers=UA)
            return urllib.request.urlopen(req, timeout=60).read().decode("utf8", "ignore")
        except Exception as e:
            last = e
    raise last

def text_of(raw):
    raw = re.sub(r"(?s)<(script|style|noscript)[^>]*>.*?</\1>", "", raw)
    raw = re.sub(r"<[^>]+>", "\n", raw)
    lines = [re.sub(r"\s+", " ", l).strip() for l in html.unescape(raw).split("\n")]
    return [l for l in lines if l and not IGNORE.match(l)]

def main():
    old = json.loads(STATE.read_text()) if STATE.exists() else {}
    new, msgs = {}, []
    urgent = changed = False
    for name, url in PAGES.items():
        try:
            lines = text_of(fetch(url))
        except Exception as e:
            msgs.append(f"[{name}] fetch failed: {e}")
            new[name] = old.get(name, {"lines": []})
            continue
        if len(lines) < 20:
            msgs.append(f"[{name}] suspiciously short page ({len(lines)} lines); ignoring this run")
            new[name] = old.get(name, {"lines": []})
            continue
        new[name] = {"lines": lines}
        blob = " ".join(lines)
        if name == "info":
            m = re.search(r"2027 Booking Status\s*(.{0,400}?)(?:2026 climbing season|$)", blob)
            status = m.group(1) if m else ""
            if not status:
                urgent = True; msgs.append("[info] '2027 Booking Status' block is GONE - bookings may be open")
            elif "not opened" not in status.lower() and "have not" not in status.lower():
                urgent = True; msgs.append(f"[info] 2027 status no longer says 'not opened': {status}")
        if name != "info" and re.search(r"2027", blob):
            urgent = True; msgs.append(f"[{name}] now mentions 2027")
        prev = old.get(name, {}).get("lines")
        if prev is not None:
            prev = [l for l in prev if not IGNORE.match(l)]
        if prev is not None and prev != lines:
            changed = True
            diff = [d for d in difflib.unified_diff(prev, lines, lineterm="", n=0)
                    if d[:1] in "+-" and d[:3] not in ("+++", "---")]
            msgs.append(f"[{name}] changed ({len(diff)} lines):\n" + "\n".join(diff[:25]))
    first = not old
    STATE.write_text(json.dumps(new, indent=1))
    print(json.dumps({"urgent": urgent, "changed": changed, "first_run": first, "messages": msgs}, indent=1))

main()
