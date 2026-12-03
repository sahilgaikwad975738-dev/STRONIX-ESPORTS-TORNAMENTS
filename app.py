"""Stronix Esports - Circuits + Coin Wallet module.

Put this file next to app.py and play.py. Adds two slides:
  * Circuits - daily tournaments (time, fee, prize, slots, timeline, book slot, room)
  * Wallet   - Stronix Coins (1 coin = Rs 1): balance, buy, withdraw, passbook
Reuses the Paytm QR / UPI / ADMIN_PASSWORD settings from play.py.
Optional env var: SUPPORT_EMAIL
"""
import html
import os
import re
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone

import streamlit as st
import play

IST = timezone(timedelta(hours=5, minutes=30))
SUPPORT_EMAIL = os.environ.get("SUPPORT_EMAIL", "support@stronix.example")
MIN_TOPUP = 10
MIN_WITHDRAW = 50
REG_CLOSE_MIN = 20     # booking closes this many minutes before start
ROOM_OPEN_MIN = 15     # room details unlock this many minutes before start
MODES = ["BR Solo", "BR Duo", "BR Squad", "CS 1v1", "CS 2v2", "CS 4v4"]

connect = play.connect
_h = play._h

HUB_CSS = """
<style>
.cc{padding:16px;border-radius:18px;margin-bottom:8px;}
.cc-top{display:flex;gap:12px;align-items:flex-start;justify-content:space-between;}
.cc-no{flex:0 0 auto;width:42px;height:42px;border-radius:12px;display:flex;align-items:center;justify-content:center;font-family:'Orbitron',sans-serif;font-weight:900;color:#190b05;background:linear-gradient(135deg,#ffb000,#ff5a00);box-shadow:0 0 16px rgba(255,122,0,.4);}
.cc-meta{flex:1;min-width:0;}
.cc-mode{font-size:.66rem;letter-spacing:.2em;color:var(--cy);text-transform:uppercase;}
.cc-title{font-family:'Orbitron',sans-serif;font-weight:700;font-size:1.05rem;color:#fff;margin-top:2px;line-height:1.25;}
.pill{flex:0 0 auto;font-family:'Orbitron',sans-serif;font-size:.58rem;letter-spacing:.12em;padding:5px 9px;border-radius:8px;border:1px solid;}
.pill.up{color:#2dff9a;border-color:rgba(45,255,154,.5);background:rgba(45,255,154,.08);}
.pill.live{color:#ff5a6e;border-color:rgba(255,90,110,.6);background:rgba(255,90,110,.1);}
.pill.end{color:var(--mut);border-color:rgba(255,255,255,.2);}
.cc-tag{display:inline-block;margin:12px 0 4px;font-size:.78rem;letter-spacing:.12em;color:#ffe2a3;border:1px solid rgba(255,176,0,.4);background:rgba(255,176,0,.07);padding:5px 10px;border-radius:8px;}
.cc-grid{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-top:10px;}
.cc-box{border:1px solid rgba(255,255,255,.1);background:rgba(8,10,22,.55);border-radius:12px;padding:10px 12px;}
.cc-box .k{font-size:.64rem;letter-spacing:.2em;color:var(--mut);text-transform:uppercase;}
.cc-box .v{font-family:'Orbitron',sans-serif;font-weight:700;font-size:.92rem;color:#fff;margin-top:4px;}
.cc-box .v.fee{color:var(--cy);} .cc-box .v.pz{color:var(--am);}
.cc-tl{margin-top:10px;border:1px solid rgba(255,255,255,.1);background:rgba(8,10,22,.55);border-radius:12px;padding:10px 12px;}
.cc-tl .hd{display:flex;justify-content:space-between;font-size:.66rem;letter-spacing:.14em;color:var(--mut);text-transform:uppercase;}
.cc-tl .hd b{color:var(--cy);font-weight:600;}
.cc-tl .row{display:grid;grid-template-columns:repeat(3,1fr);gap:6px;margin-top:8px;}
.cc-tl .row div{text-align:center;border-radius:8px;background:rgba(255,255,255,.05);padding:6px 2px;font-size:.62rem;letter-spacing:.06em;color:#cbd3e4;}
.cc-tl .row div b{display:block;font-family:'Orbitron',sans-serif;color:var(--am);font-size:.7rem;margin-top:2px;}
.cc-slots{display:flex;justify-content:space-between;margin-top:12px;font-size:.66rem;letter-spacing:.14em;color:var(--mut);text-transform:uppercase;}
.cc-slots b{font-family:'Orbitron',sans-serif;color:#fff;font-size:.8rem;}
.wbal{text-align:center;}
.wbal .k{font-size:.72rem;letter-spacing:.3em;color:var(--mut);text-transform:uppercase;}
.wbal .big{font-family:'Orbitron',sans-serif;font-weight:900;font-size:clamp(1.8rem,6vw,3rem);color:var(--am);text-shadow:0 0 22px rgba(255,122,0,.45);margin:6px 0;}
.wbal .sm{color:var(--mut);font-size:.95rem;}
.amtpos{color:#2dff9a;font-weight:700;} .amtneg{color:#ff6b7d;font-weight:700;}
.sup{position:fixed;right:16px;bottom:16px;z-index:50;display:flex;align-items:center;gap:8px;padding:9px 14px;border-radius:999px;border:1px solid rgba(0,229,255,.5);background:rgba(8,10,22,.92);color:var(--cy) !important;font-family:'Orbitron',sans-serif;font-size:.6rem;letter-spacing:.12em;text-decoration:none;box-shadow:0 0 18px rgba(0,229,255,.25);}
.sup i{width:8px;height:8px;border-radius:50%;background:#2dff9a;display:block;}
@media(max-width:640px){.cc-grid{grid-template-columns:1fr 1fr;}.sup span{display:none;}}
</style>
"""


@st.cache_resource
def init_hub_db():
    with closing(connect()) as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS coin_wallet(
            user_id INTEGER PRIMARY KEY,
            bought INTEGER NOT NULL DEFAULT 0,
            won INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS coin_ledger(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            kind TEXT NOT NULL,
            amount INTEGER NOT NULL,
            note TEXT,
            created TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS topups(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            amount INTEGER NOT NULL,
            utr TEXT UNIQUE NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            created TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS withdrawals(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            amount INTEGER NOT NULL,
            upi TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            created TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS circuits(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            mode TEXT NOT NULL,
            start TEXT NOT NULL,
            duration INTEGER NOT NULL DEFAULT 30,
            fee INTEGER NOT NULL,
            prize TEXT NOT NULL,
            slots INTEGER NOT NULL,
            note TEXT,
            room_id TEXT,
            room_pass TEXT,
            active INTEGER NOT NULL DEFAULT 1);
        CREATE TABLE IF NOT EXISTS bookings(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            circuit_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            fee INTEGER NOT NULL,
            created TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(circuit_id, user_id));
        """)
        c.commit()
    return True


# ---------- helpers ----------
def _start(r):
    return datetime.fromisoformat(r["start"])


def _fmt(dt):
    return dt.strftime("%I:%M %p")


def _ist(ts):
    try:
        d = datetime.strptime(ts, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
        return d.astimezone(IST).strftime("%d %b, %I:%M %p")
    except (ValueError, TypeError):
        return ts or ""


def _state(r, now):
    s = _start(r)
    if now >= s + timedelta(minutes=r["duration"]):
        return "ENDED", "end"
    if now >= s:
        return "LIVE NOW", "live"
    return "UPCOMING", "up"


def _ledger(c, uid, kind, amount, note):
    c.execute("INSERT INTO coin_ledger(user_id,kind,amount,note) VALUES(?,?,?,?)",
              (uid, kind, amount, note))


def get_wallet(uid):
    with closing(connect()) as c:
        r = c.execute("SELECT bought,won FROM coin_wallet WHERE user_id=?", (uid,)).fetchone()
    return (r["bought"], r["won"]) if r else (0, 0)


# ---------- player actions ----------
def submit_topup(uid, amount, utr):
    utr = utr.strip()
    if amount < MIN_TOPUP:
        return f"Minimum top-up is {MIN_TOPUP} coins."
    if not re.fullmatch(r"\d{12}", utr):
        return "Transaction ID (UTR) must be exactly 12 digits."
    try:
        with closing(connect()) as c:
            c.execute("INSERT INTO topups(user_id,amount,utr) VALUES(?,?,?)", (uid, amount, utr))
            c.commit()
        return None
    except sqlite3.IntegrityError:
        return "This transaction ID was already used."


def request_withdraw(uid, amount, upi):
    upi = upi.strip()
    if amount < MIN_WITHDRAW:
        return f"Minimum withdrawal is {MIN_WITHDRAW} coins."
    if not re.fullmatch(r"[\w.\-]{2,}@[A-Za-z]{2,}", upi):
        return "Enter a valid UPI ID like name@paytm."
    try:
        with closing(connect()) as c:
            c.execute("BEGIN IMMEDIATE")
            c.execute("INSERT OR IGNORE INTO coin_wallet(user_id) VALUES(?)", (uid,))
            w = c.execute("SELECT won FROM coin_wallet WHERE user_id=?", (uid,)).fetchone()
            if w["won"] < amount:
                c.rollback()
                return "You can only withdraw from your winnings coins."
            c.execute("UPDATE coin_wallet SET won=won-? WHERE user_id=?", (amount, uid))
            c.execute("INSERT INTO withdrawals(user_id,amount,upi) VALUES(?,?,?)", (uid, amount, upi))
            _ledger(c, uid, "withdraw", -amount, f"Withdrawal to {upi} (pending)")
            c.commit()
        return None
    except sqlite3.Error:
        return "Something went wrong. Try again."


def book_slot(uid, cid):
    try:
        with closing(connect()) as c:
            c.execute("BEGIN IMMEDIATE")
            r = c.execute("SELECT * FROM circuits WHERE id=? AND active=1", (cid,)).fetchone()
            if not r:
                c.rollback()
                return "This match is no longer available."
            if datetime.now(IST) >= _start(r) - timedelta(minutes=REG_CLOSE_MIN):
                c.rollback()
                return "Registration for this match is closed."
            if c.execute("SELECT 1 FROM bookings WHERE circuit_id=? AND user_id=?", (cid, uid)).fetchone():
                c.rollback()
                return "You already booked this match."
            n = c.execute("SELECT COUNT(*) FROM bookings WHERE circuit_id=?", (cid,)).fetchone()[0]
            if n >= r["slots"]:
                c.rollback()
                return "All slots are filled."
            c.execute("INSERT OR IGNORE INTO coin_wallet(user_id) VALUES(?)", (uid,))
            w = c.execute("SELECT bought,won FROM coin_wallet WHERE user_id=?", (uid,)).fetchone()
            fee = r["fee"]
            if w["bought"] + w["won"] < fee:
                c.rollback()
                return f"Not enough coins. This match costs {fee} coins. Buy coins in the Wallet."
            use_b = min(w["bought"], fee)
            c.execute("UPDATE coin_wallet SET bought=bought-?, won=won-? WHERE user_id=?",
                      (use_b, fee - use_b, uid))
            c.execute("INSERT INTO bookings(circuit_id,user_id,fee) VALUES(?,?,?)", (cid, uid, fee))
            _ledger(c, uid, "entry", -fee, f"Entry: {r['title']}")
            c.commit()
        return None
    except sqlite3.Error:
        return "Something went wrong. Try again."


# ---------- admin actions ----------
def admin_topup(tid, approve):
    with closing(connect()) as c:
        c.execute("BEGIN IMMEDIATE")
        t = c.execute("SELECT * FROM topups WHERE id=? AND status='pending'", (tid,)).fetchone()
        if t:
            if approve:
                c.execute("INSERT OR IGNORE INTO coin_wallet(user_id) VALUES(?)", (t["user_id"],))
                c.execute("UPDATE coin_wallet SET bought=bought+? WHERE user_id=?",
                          (t["amount"], t["user_id"]))
                _ledger(c, t["user_id"], "topup", t["amount"], f"Coins bought (UTR {t['utr']})")
            c.execute("UPDATE topups SET status=? WHERE id=?",
                      ("approved" if approve else "rejected", tid))
        c.commit()


def admin_withdrawal(wid, paid):
    with closing(connect()) as c:
        c.execute("BEGIN IMMEDIATE")
        w = c.execute("SELECT * FROM withdrawals WHERE id=? AND status='pending'", (wid,)).fetchone()
        if w:
            if paid:
                _ledger(c, w["user_id"], "info", 0, f"Withdrawal of {w['amount']} paid to {w['upi']}")
            else:
                c.execute("INSERT OR IGNORE INTO coin_wallet(user_id) VALUES(?)", (w["user_id"],))
                c.execute("UPDATE coin_wallet SET won=won+? WHERE user_id=?", (w["amount"], w["user_id"]))
                _ledger(c, w["user_id"], "refund", w["amount"], "Withdrawal rejected, coins returned")
            c.execute("UPDATE withdrawals SET status=? WHERE id=?", ("paid" if paid else "rejected", wid))
        c.commit()


def admin_add_winnings(email, amount, note):
    email = email.strip().lower()
    with closing(connect()) as c:
        u = c.execute("SELECT id,nick FROM users WHERE email=?", (email,)).fetchone()
        if not u:
            return "No player with that email.", None
        c.execute("INSERT OR IGNORE INTO coin_wallet(user_id) VALUES(?)", (u["id"],))
        c.execute("UPDATE coin_wallet SET won=won+? WHERE user_id=?", (amount, u["id"]))
        _ledger(c, u["id"], "win", amount, note.strip() or "Tournament winnings")
        c.commit()
    return None, f"{u['nick']} got +{amount} winnings coins."


def admin_create_circuit(title, mode, start_iso, duration, fee, prize, slots, note):
    with closing(connect()) as c:
        c.execute("INSERT INTO circuits(title,mode,start,duration,fee,prize,slots,note) "
                  "VALUES(?,?,?,?,?,?,?,?)",
                  (title.strip(), mode, start_iso, duration, fee, prize.strip(), slots, note.strip()))
        c.commit()


def admin_save_room(cid, room_id, room_pass):
    with closing(connect()) as c:
        c.execute("UPDATE circuits SET room_id=?, room_pass=? WHERE id=?",
                  (room_id.strip(), room_pass.strip(), cid))
        c.commit()


def admin_cancel_circuit(cid):
    """Cancel a match and refund every booking to purchased coins."""
    with closing(connect()) as c:
        c.execute("BEGIN IMMEDIATE")
        r = c.execute("SELECT title FROM circuits WHERE id=? AND active=1", (cid,)).fetchone()
        if r:
            for b in c.execute("SELECT user_id,fee FROM bookings WHERE circuit_id=?", (cid,)).fetchall():
                c.execute("INSERT OR IGNORE INTO coin_wallet(user_id) VALUES(?)", (b["user_id"],))
                c.execute("UPDATE coin_wallet SET bought=bought+? WHERE user_id=?", (b["fee"], b["user_id"]))
                _ledger(c, b["user_id"], "refund", b["fee"], f"Refund: {r['title']} cancelled")
            c.execute("DELETE FROM bookings WHERE circuit_id=?", (cid,))
            c.execute("UPDATE circuits SET active=0 WHERE id=?", (cid,))
        c.commit()


# ---------- UI: shared ----------
def _support():
    return (f'<a class="sup" href="mailto:{html.escape(SUPPORT_EMAIL)}"><i></i>'
            f'<span>24/7 MAIL SUPPORT</span></a>')


def _flash():
    msg = st.session_state.pop("hub_msg", None)
    if msg:
        (st.success if msg[0] == "ok" else st.error)(msg[1])


def _card_html(r, booked, now):
    s = _start(r)
    label, cls = _state(r, now)
    left = max(r["slots"] - booked, 0)
    pct = int(round(booked / r["slots"] * 100)) if r["slots"] else 0
    note = f'<div class="cc-tag">{html.escape(r["note"])}</div>' if r["note"] else ""
    end = s + timedelta(minutes=r["duration"])
    return f"""
    <div class="glass cc">
      <div class="cc-top">
        <div class="cc-no">{r["id"]:02d}</div>
        <div class="cc-meta"><div class="cc-mode">{html.escape(r["mode"])} · {s.strftime("%d-%m-%y")}</div>
          <div class="cc-title">{html.escape(r["title"])}</div></div>
        <div class="pill {cls}">{label}</div>
      </div>
      {note}
      <div class="cc-grid">
        <div class="cc-box"><div class="k">Match time</div><div class="v">{_fmt(s)}</div></div>
        <div class="cc-box"><div class="k">Entry fee</div><div class="v fee">{r["fee"]} COINS</div></div>
        <div class="cc-box"><div class="k">Prize / reward</div><div class="v pz">{html.escape(r["prize"])}</div></div>
        <div class="cc-box"><div class="k">Available slots</div><div class="v">{left} / {r["slots"]}</div></div>
      </div>
      <div class="cc-tl"><div class="hd"><span>Timeline</span><b>{_fmt(s)} - {_fmt(end)}</b></div>
        <div class="row">
          <div>Reg closes<b>{_fmt(s - timedelta(minutes=REG_CLOSE_MIN))}</b></div>
          <div>Room details<b>{_fmt(s - timedelta(minutes=ROOM_OPEN_MIN))}</b></div>
          <div>Match live<b>{_fmt(s)}</b></div></div></div>
      <div class="cc-slots"><span>Slot booking status</span><b>{left} left</b></div>
      <div class="bar"><i style="width:{pct}%"></i></div>
    </div>"""


# ---------- UI: circuits ----------
def circuits_page(user, goto):
    now = datetime.now(IST)
    _h(f"""
    <div class="slide">
      <div class="sec-title">DAILY <em>CIRCUITS</em></div>
      <div class="sec-sub">Book a slot with coins. Room ID unlocks {ROOM_OPEN_MIN} minutes before kick-off.</div>
    </div>{_support()}""")
    _flash()

    with closing(connect()) as c:
        rows = [r for r in c.execute("SELECT * FROM circuits WHERE active=1 ORDER BY start").fetchall()
                if now < _start(r) + timedelta(minutes=r["duration"])]
        counts = {r["id"]: c.execute("SELECT COUNT(*) FROM bookings WHERE circuit_id=?",
                                     (r["id"],)).fetchone()[0] for r in rows}
        mine = set()
        if user:
            mine = {b[0] for b in c.execute("SELECT circuit_id FROM bookings WHERE user_id=?",
                                            (user["id"],)).fetchall()}

    if not rows:
        _h('<div class="notice wait">No matches scheduled right now. Check back soon.</div>')
    for i in range(0, len(rows), 3):
        cols = st.columns(3)
        for col, r in zip(cols, rows[i:i + 3]):
            with col:
                _h(_card_html(r, counts[r["id"]], now))
                _action(user, r, counts[r["id"]], r["id"] in mine, now, goto)

    _coin_admin()


def _action(user, r, booked, is_mine, now, goto):
    cid = r["id"]
    s = _start(r)
    if not user:
        st.button("LOG IN TO BOOK", key=f"lg{cid}", on_click=goto, args=("Register",))
        return
    if is_mine:
        if now >= s - timedelta(minutes=ROOM_OPEN_MIN) and r["room_id"]:
            _h(f"""<div class="glass room"><div class="rk2">✓ Booked · Room ID</div>
            <div class="rv">{html.escape(r["room_id"])}</div><div class="rk2">Password</div>
            <div class="rv">{html.escape(r["room_pass"] or "-")}</div></div>""")
        else:
            _h(f'<div class="notice wait">✓ Slot booked. Room details appear at '
               f'{_fmt(s - timedelta(minutes=ROOM_OPEN_MIN))}. Refresh then.</div>')
        return
    closed = now >= s - timedelta(minutes=REG_CLOSE_MIN)
    full = booked >= r["slots"]
    label = "REGISTRATION CLOSED" if closed else ("SLOTS FULL" if full else f"BOOK SLOT · {r['fee']} COINS")
    if st.button(label, key=f"bk{cid}", type="primary", disabled=closed or full):
        err = book_slot(user["id"], cid)
        st.session_state["hub_msg"] = ("err", err) if err else ("ok", f"Slot booked for {r['title']}.")
        st.rerun()


# ---------- UI: wallet ----------
def wallet_page(user, goto):
    if not user:
        _h("""<div class="slide"><div class="sec-title">COIN <em>WALLET</em></div>
        <div class="sec-sub">Log in to see your coins, buy more and withdraw winnings.</div></div>""")
        st.button("GO TO LOGIN  →", type="primary", on_click=goto, args=("Register",), key="wl_login")
        return
    uid = user["id"]
    bought, won = get_wallet(uid)
    _h(f"""
    <div class="slide">
      <div class="sec-title">COIN <em>WALLET</em></div>
      <div class="sec-sub">{html.escape(user["nick"])} · {html.escape(user["email"])} · 1 coin = ₹1</div>
      <div class="glass wbal"><div class="k">Total coins balance</div>
        <div class="big">{bought + won} COINS</div>
        <div class="sm">Usable for match entries</div></div>
      <div class="grid g2" style="margin-top:14px">
        <div class="glass stat"><div class="k">Winnings coins</div><div class="v or">{won}</div>
          <div class="sec-sub" style="margin:6px 0 0;font-size:.95rem">✓ Withdrawable to UPI</div></div>
        <div class="glass stat"><div class="k">Purchased coins</div><div class="v">{bought}</div>
          <div class="sec-sub" style="margin:6px 0 0;font-size:.95rem">✓ Usable for matches</div></div>
      </div>
    </div>{_support()}""")
    _flash()

    t_buy, t_wd, t_pb = st.tabs(["BUY COINS", "WITHDRAW", "PASSBOOK"])
    with t_buy:
        amt = st.number_input("Coins to buy (1 coin = ₹1)", min_value=MIN_TOPUP, value=50,
                              step=10, key="topup_amt")
        _h(f"""
        <div class="glass paybox"><div class="paytag">PAY ₹{int(amt)}</div>
          <div class="paygrid"><div class="qrwrap">{play._qr_html()}</div>
            <div class="paydetail"><div class="k">Paytm / UPI ID</div>
              <div class="upi">{html.escape(play.PAYTM_UPI)}</div>
              <ol class="paysteps"><li>Scan the QR and pay exactly ₹{int(amt)}.</li>
              <li>Copy the 12-digit UTR from the receipt.</li>
              <li>Submit it below. Coins are added after verification.</li></ol>
            </div></div></div>""")
        with st.form("topup_form"):
            utr = st.text_input("Transaction ID (UTR, 12 digits)", max_chars=12,
                                placeholder="e.g. 412345678901")
            if st.form_submit_button("I HAVE PAID · SUBMIT", type="primary"):
                err = submit_topup(uid, int(amt), utr)
                st.session_state["hub_msg"] = ("err", err) if err else \
                    ("ok", "Payment received. Waiting for admin verification.")
                st.rerun()
        with closing(connect()) as c:
            pend = c.execute("SELECT amount,utr FROM topups WHERE user_id=? AND status='pending' "
                             "ORDER BY id DESC", (uid,)).fetchall()
        for p in pend:
            _h(f'<div class="notice wait">Pending: {p["amount"]} coins · UTR {html.escape(p["utr"])}</div>')

    with t_wd:
        st.caption(f"Only winnings coins can be withdrawn. Minimum {MIN_WITHDRAW} coins. You have {won}.")
        with st.form("wd_form"):
            wamt = st.number_input("Coins to withdraw", min_value=0, value=0, step=10)
            upi = st.text_input("Your UPI ID", placeholder="name@paytm")
            if st.form_submit_button("REQUEST WITHDRAWAL", type="primary"):
                err = request_withdraw(uid, int(wamt), upi)
                st.session_state["hub_msg"] = ("err", err) if err else \
                    ("ok", "Withdrawal requested. It is paid after admin review.")
                st.rerun()

    with t_pb:
        with closing(connect()) as c:
            led = c.execute("SELECT kind,amount,note,created FROM coin_ledger WHERE user_id=? "
                            "ORDER BY id DESC LIMIT 50", (uid,)).fetchall()
        if not led:
            st.caption("No transactions yet.")
        else:
            body = "".join(
                f'<tr><td>{html.escape(_ist(r["created"]))}</td><td>{html.escape(r["note"] or "")}</td>'
                f'<td class="{"amtpos" if r["amount"] > 0 else "amtneg" if r["amount"] < 0 else ""}">'
                f'{r["amount"]:+d}</td></tr>' for r in led)
            _h(f'<div class="glass lbwrap"><table class="lb"><tr><th>Date (IST)</th><th>Details</th>'
               f'<th>Coins</th></tr>{body}</table></div>')


# ---------- UI: admin ----------
def _coin_admin():
    with st.expander("COIN & CIRCUIT ADMIN"):
        if not play.ADMIN_PASSWORD:
            st.info("Set the ADMIN_PASSWORD environment variable to enable this panel.")
            return
        if not st.session_state.get("is_admin"):
            pw = st.text_input("Admin password", type="password", key="hub_adm_pw")
            if st.button("UNLOCK", key="hub_adm_unlock"):
                if play.hmac.compare_digest(pw.encode(), play.ADMIN_PASSWORD.encode()):
                    st.session_state["is_admin"] = True
                    st.rerun()
                else:
                    st.error("Wrong password.")
            return

        with closing(connect()) as c:
            tops = c.execute("SELECT t.id,t.amount,t.utr,u.nick,u.email FROM topups t JOIN users u "
                             "ON u.id=t.user_id WHERE t.status='pending' ORDER BY t.id").fetchall()
            wds = c.execute("SELECT w.id,w.amount,w.upi,u.nick,u.email FROM withdrawals w JOIN users u "
                            "ON u.id=w.user_id WHERE w.status='pending' ORDER BY w.id").fetchall()
            cirs = c.execute("SELECT id,title FROM circuits WHERE active=1 ORDER BY start").fetchall()

        st.markdown("**Pending coin purchases** (verify UTR in your Paytm app first)")
        if not tops:
            st.caption("None.")
        for t in tops:
            a, b, d = st.columns([4, 1, 1])
            a.markdown(f"**{html.escape(t['nick'])}** · {html.escape(t['email'])}  \n"
                       f"{t['amount']} coins · UTR `{t['utr']}`")
            if b.button("APPROVE", key=f"ta{t['id']}"):
                admin_topup(t["id"], True); st.rerun()
            if d.button("REJECT", key=f"tr{t['id']}"):
                admin_topup(t["id"], False); st.rerun()

        st.markdown("**Pending withdrawals** (send the money by UPI, then mark paid)")
        if not wds:
            st.caption("None.")
        for w in wds:
            a, b, d = st.columns([4, 1, 1])
            a.markdown(f"**{html.escape(w['nick'])}** · {html.escape(w['email'])}  \n"
                       f"₹{w['amount']} to `{html.escape(w['upi'])}`")
            if b.button("PAID", key=f"wp{w['id']}"):
                admin_withdrawal(w["id"], True); st.rerun()
            if d.button("REJECT", key=f"wr{w['id']}"):
                admin_withdrawal(w["id"], False); st.rerun()

        st.markdown("**Create a circuit match**")
        with st.form("new_circuit"):
            title = st.text_input("Title", placeholder="Solo Per Kill Tournament")
            c1, c2 = st.columns(2)
            mode = c1.selectbox("Mode", MODES)
            note = c2.text_input("Tag line (optional)", placeholder="Strictly no revive")
            d1, d2, d3 = st.columns(3)
            day = d1.date_input("Date", value=datetime.now(IST).date())
            tm = d2.time_input("Start time (IST)", value=datetime.now(IST).replace(
                minute=0, second=0, microsecond=0).time())
            dur = d3.number_input("Duration (min)", min_value=10, value=30, step=5)
            e1, e2, e3 = st.columns(3)
            fee = e1.number_input("Entry fee (coins)", min_value=0, value=20, step=5)
            slots = e2.number_input("Slots", min_value=1, value=20, step=1)
            prize = e3.text_input("Prize / reward", placeholder="15 coins/kill + 20 Booyah")
            if st.form_submit_button("CREATE MATCH", type="primary"):
                if not title.strip() or not prize.strip():
                    st.error("Title and prize are required.")
                else:
                    start = datetime.combine(day, tm, tzinfo=IST).isoformat()
                    admin_create_circuit(title, mode, start, int(dur), int(fee), prize, int(slots), note)
                    st.success("Match created.")
                    st.rerun()

        if cirs:
            st.markdown("**Room details / cancel**")
            names = {f"#{r['id']} · {r['title']}": r["id"] for r in cirs}
            pick = names[st.selectbox("Match", list(names), key="hub_cir_pick")]
            rid = st.text_input("Room ID", key=f"hub_rid_{pick}")
            rpw = st.text_input("Room password", key=f"hub_rpw_{pick}")
            x1, x2 = st.columns(2)
            if x1.button("SAVE ROOM", key="hub_save_room"):
                admin_save_room(pick, rid, rpw)
                st.success("Room saved.")
            if x2.button("CANCEL MATCH + REFUND", key="hub_cancel"):
                admin_cancel_circuit(pick)
                st.rerun()

        st.markdown("**Credit winnings** (withdrawable coins)")
        em = st.text_input("Player email", key="hub_win_em")
        wc = st.number_input("Coins", min_value=1, value=10, step=5, key="hub_win_amt")
        wn = st.text_input("Note", placeholder="Solo Per Kill - 1st place", key="hub_win_note")
        if st.button("CREDIT COINS", key="hub_win_go"):
            err, ok = admin_add_winnings(em, int(wc), wn)
            st.error(err) if err else st.success(ok)

        if st.button("LOCK ADMIN", key="hub_lock"):
            st.session_state.pop("is_admin", None)
            st.rerun()
