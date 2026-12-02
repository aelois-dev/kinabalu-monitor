#!/usr/bin/env python3
"""CI wrapper: run monitor.py, de-duplicate, and notify Telegram.
Env: TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID. Persistent bits live in ci_state.json."""
import hashlib, json, os, subprocess, sys, time, urllib.parse, urllib.request
from pathlib import Path

HERE = Path(__file__).parent
CI = HERE / "ci_state.json"
LINKS = ("\n\nInfo page: https://www.sabahparks.org.my/services/mount-kinabalu-climbing"
         "\nBooking site: https://reservation.sabahparks.org.my/mountain-climbing/tickets")
URGENT_REPEAT_SECS = 3600   # re-remind hourly while still urgent
FAIL_ALERT_AFTER = 12       # consecutive failed runs (~1h at 5 min) before warning

def send(text):
    tok, chat = os.environ["TELEGRAM_BOT_TOKEN"], os.environ["TELEGRAM_CHAT_ID"]
    data = urllib.parse.urlencode({"chat_id": chat, "text": text[:4000],
                                   "disable_web_page_preview": "true"}).encode()
    r = json.load(urllib.request.urlopen(f"https://api.telegram.org/bot{tok}/sendMessage", data, timeout=30))
    if not r.get("ok"):
        raise SystemExit(f"telegram error: {r}")

def main():
    st = json.loads(CI.read_text()) if CI.exists() else {}
    out = subprocess.run([sys.executable, "-I", str(HERE / "monitor.py")],
                         capture_output=True, text=True, cwd=HERE)
    try:
        rep = json.loads(out.stdout)
    except Exception:
        print("monitor failed:", out.stdout, out.stderr); rep = {"messages": ["monitor crashed"], "urgent": False, "changed": False}
    msgs = rep["messages"]
    fetch_fail = [m for m in msgs if "fetch failed" in m or "suspiciously short" in m]
    st["fails"] = st.get("fails", 0) + 1 if fetch_fail else 0
    if st["fails"] == FAIL_ALERT_AFTER:
        send("⚠️ Kinabalu monitor: pages have failed to load for about an hour, so I may be blind.\n" + "\n".join(fetch_fail))
    real = [m for m in msgs if m not in fetch_fail]
    now = time.time()
    if rep.get("urgent") or rep.get("changed"):
        sig = hashlib.sha256("\n".join(real).encode()).hexdigest()
        due = (sig != st.get("sig")) or (rep.get("urgent") and now - st.get("sent", 0) > URGENT_REPEAT_SECS)
        if due:
            head = "🚨 URGENT: Kinabalu 2027 bookings may be open" if rep.get("urgent") else "ℹ️ Kinabalu page changed"
            send(head + "\n\n" + "\n".join(real) + LINKS)
            st["sig"], st["sent"] = sig, now
            print("alert sent")
    else:
        st["sig"] = None
    CI.write_text(json.dumps(st))
    print(json.dumps(rep)[:500])

main()
