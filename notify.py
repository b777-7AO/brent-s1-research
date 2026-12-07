"""Alert when the morning check shows a signal. Runs in the scheduled job, so it works while every computer is off.
- always: opens a GitHub issue (GitHub e-mails everyone watching the repository)
- if MAIL_USERNAME, MAIL_PASSWORD and MAIL_TO are set as repository secrets: sends an e-mail as well
Each session is announced once; the state is kept in research/notified.json."""
import json, os, smtplib, subprocess, sys
from email.message import EmailMessage
from pathlib import Path
HERE = Path(__file__).resolve().parent
live = json.load(open(HERE / "research" / "live.json")); state_f = HERE / "research" / "notified.json"
state = json.load(open(state_f)) if state_f.exists() else {}
status, session = live.get("status"), live.get("session")
if not live.get("ok") or status not in ("signal", "unconfirmed") or state.get(session) == status:
    print("nothing to announce:", status, session); sys.exit(0)
page = os.environ.get("PAGE_URL", "")
if status == "signal":
    subject = f"Brent S1: signal on {session} (overnight move {live['best_gap_pct']:+.2f} %)"
    body = (f"The morning check for {session} shows a signal.\n\nBrent 17:00 previous session: {live['prev_1700']:.2f}\nBrent 09:00: {live['open_0900']:.2f}\n"
            f"Overnight move: {live['best_gap_pct']:+.2f} % (threshold +5.00 %)\nRestrike since settlement: {'yes' if live['restrike'] else 'no'}\n\n"
            "Still to check by hand: the quoted spread of the product (rule: at most 0.6 %).\n")
else:
    subject = f"Brent S1: unconfirmed reading on {session}, check by hand"
    body = (f"The price source shows {live['gap_pct']:+.2f} % for {session}, but its 17:00 reference hour moved {live['ref_candle_range_pct']:.1f} % in itself.\n"
            f"Measured from after that move the gap is {live['gap_from_ref_close_pct']:+.2f} %. This looks like a data problem, not a signal.\n")
body += f"\nPrices: {live['source']}, checked {live['checked']} German time.\n{page}\n\nAutomatic research notice. Not investment advice, no order was placed."
if os.environ.get("GH_TOKEN"):
    r = subprocess.run(["gh", "issue", "create", "--title", subject, "--body", body], capture_output=True, text=True); print("issue:", (r.stdout or r.stderr).strip()[:200])
user, pw, to = os.environ.get("MAIL_USERNAME"), os.environ.get("MAIL_PASSWORD"), os.environ.get("MAIL_TO")
if user and pw and to:
    m = EmailMessage(); m["Subject"], m["From"], m["To"] = subject, user, to; m.set_content(body)
    with smtplib.SMTP_SSL(os.environ.get("MAIL_HOST", "smtp.gmail.com"), 465, timeout=30) as s:
        s.login(user, pw); s.send_message(m)
    print("mail sent to", len(to.split(",")), "address(es)")
else:
    print("mail settings missing: no e-mail sent")
state[session] = status; json.dump(state, open(state_f, "w"), indent=1)
