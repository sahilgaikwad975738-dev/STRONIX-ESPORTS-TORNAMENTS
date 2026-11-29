"""Stronix Esports - Play module (entry fee -> Paytm QR -> custom room, + points).

Put this file next to app.py. Also put your Paytm QR image next to it as
`paytm_qr.png` and set these environment variables before running:

    PAYTM_UPI=yourname@paytm        (shown under the QR)
    ADMIN_PASSWORD=some-long-secret (unlocks the admin panel on the Play slide)
"""
import base64
import hmac
import html
import os
import re
import sqlite3
from contextlib import closing

import streamlit as st

BASE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE, "stronix.db")
QR_PATH = os.path.join(BASE, "paytm_qr.png")
PAYTM_UPI = os.environ.get("PAYTM_UPI", "yourname@paytm")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "")

POINTS_PER_KILL = 2
FREE_MATCH_POINTS = 150

# (name, entry fee per player in INR, short description)
MODES = [
    ("BR Rank", 30, "Bermuda Solo · rank match"),
    ("1v1 Custom", 20, "1 vs 1 custom room"),
    ("2v2 Custom", 20, "2 vs 2 custom room"),
    ("4v4 Custom", 20, "4 vs 4 custom room"),
]
MODE_FEE = {m[0]: m[1] for m in MODES}

EXTRA_CSS = """
<style>
/* black text inside input boxes (light boxes so black is readable) */
div[data-baseweb="input"],div[data-baseweb="base-input"]{background:#f1f4fb !important;}
div[data-baseweb="input"]{border:1px solid #c9d1e3 !important;}
.stTextInput input,.stNumberInput input,.stTextInput input:disabled{color:#000 !important;-webkit-text-fill-color:#000 !important;font-weight:600;}
.stTextInput input::placeholder{color:#5b6478 !important;-webkit-text-fill-color:#5b6478 !important;}
div[data-baseweb="input"] button,div[data-baseweb="input"] svg{color:#000 !important;fill:#000 !important;}

/* payment */
.stepper{display:flex;gap:8px;margin:14px 0;}
.stp{flex:1;display:flex;align-items:center;gap:8px;padding:8px 10px;border-radius:12px;border:1px solid rgba(255,255,255,.12);background:rgba(255,255,255,.04);color:var(--mut);font-family:'Orbitron',sans-serif;font-size:.62rem;letter-spacing:.1em;text-transform:uppercase;}
.stp b{display:flex;align-items:center;justify-content:center;width:22px;height:22px;border-radius:50%;background:rgba(255,255,255,.12);color:#fff;font-size:.7rem;}
.stp.done{border-color:rgba(45,255,154,.5);color:#b6ffd9;}
.stp.done b{background:#2dff9a;color:#04170d;}
.stp.now{border-color:var(--or);color:#fff;box-shadow:0 0 18px rgba(255,122,0,.35);}
.stp.now b{background:linear-gradient(135deg,#ffb000,#ff5a00);color:#190b05;}
.paybox{margin:8px 0 14px;border-color:rgba(255,122,0,.45);}
.paytag{display:inline-block;font-family:'Orbitron',sans-serif;font-size:.66rem;letter-spacing:.3em;color:#190b05;background:linear-gradient(90deg,#ffb000,#ff5a00);padding:5px 12px;border-radius:999px;margin-bottom:14px;font-weight:800;}
.paygrid{display:grid;grid-template-columns:240px minmax(0,1fr);gap:22px;align-items:center;}
@media(max-width:700px){.paygrid{grid-template-columns:1fr;justify-items:center;text-align:center;}}
.qrwrap{background:#fff;border-radius:16px;padding:12px;width:240px;max-width:100%;box-shadow:0 0 30px rgba(0,229,255,.25);}
.qrwrap img{width:100%;display:block;border-radius:8px;}
.qrmiss{color:#10141c;font-weight:700;text-align:center;padding:60px 8px;}
.paydetail .k{font-size:.72rem;letter-spacing:.28em;color:var(--mut);text-transform:uppercase;margin-top:10px;}
.paydetail .amt{font-family:'Orbitron',sans-serif;font-weight:900;font-size:2.4rem;color:var(--am);text-shadow:0 0 18px rgba(255,122,0,.45);}
.paydetail .v{font-size:1.25rem;font-weight:700;color:#fff;}
.upi{display:inline-block;margin-top:4px;padding:6px 12px;border-radius:10px;border:1px dashed var(--cy);color:var(--cy);font-weight:700;font-size:1.1rem;}
.paysteps{margin:14px 0 0;padding-left:20px;color:#cbd3e4;font-size:1.05rem;text-align:left;}
.room{border-color:rgba(45,255,154,.55);box-shadow:0 0 34px rgba(45,255,154,.18);}
.room .rk2{font-size:.72rem;letter-spacing:.28em;color:#2dff9a;text-transform:uppercase;}
.room .rv{font-family:'Orbitron',sans-serif;font-weight:900;font-size:1.6rem;color:#fff;margin:4px 0 12px;word-break:break-all;}
.notice.wait{border:1px solid rgba(255,176,0,.5);background:rgba(255,176,0,.08);color:#ffe2a3;}
.ptcard .big{font-family:'Orbitron',sans-serif;font-weight:900;font-size:2rem;color:var(--am);}
</style>
"""


def _h(markup):
    st.markdown("".join(line.strip() for line in markup.splitlines()),
                unsafe_allow_html=True)


def connect():
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    return conn


@st.cache_resource
def init_play_db():
    with closing(connect()) as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS wallet(
            user_id INTEGER PRIMARY KEY,
            points INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS entries(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            mode TEXT NOT NULL,
            fee INTEGER NOT NULL,
            utr TEXT UNIQUE,
            status TEXT NOT NULL DEFAULT 'pending',
            free INTEGER NOT NULL DEFAULT 0,
            created TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS rooms(
            mode TEXT PRIMARY KEY,
            room_id TEXT,
            room_pass TEXT);
        """)
        c.commit()
    return True


# ---------- data ----------
def get_points(uid):
    with closing(connect()) as c:
        row = c.execute("SELECT points FROM wallet WHERE user_id=?", (uid,)).fetchone()
    return row["points"] if row else 0


def active_entry(uid, mode):
    with closing(connect()) as c:
        return c.execute(
            "SELECT * FROM entries WHERE user_id=? AND mode=? "
            "AND status IN ('pending','approved') ORDER BY id DESC LIMIT 1",
            (uid, mode)).fetchone()


def get_room(mode):
    with closing(connect()) as c:
        return c.execute("SELECT * FROM rooms WHERE mode=?", (mode,)).fetchone()


def submit_payment(uid, mode, utr):
    utr = utr.strip()
    if mode not in MODE_FEE:
        return "Pick a valid match."
    if not re.fullmatch(r"\d{12}", utr):
        return "Transaction ID (UTR) must be exactly 12 digits."
    if active_entry(uid, mode):
        return "You already have an entry for this match."
    try:
        with closing(connect()) as c:
            c.execute("INSERT INTO entries(user_id,mode,fee,utr) VALUES(?,?,?,?)",
                      (uid, mode, MODE_FEE[mode], utr))
            c.commit()
        return None
    except sqlite3.IntegrityError:
        return "This transaction ID was already used."


def redeem_free(uid, mode):
    if mode not in MODE_FEE:
        return "Pick a valid match."
    try:
        with closing(connect()) as c:
            c.execute("BEGIN IMMEDIATE")
            row = c.execute("SELECT points FROM wallet WHERE user_id=?", (uid,)).fetchone()
            if not row or row["points"] < FREE_MATCH_POINTS:
                c.rollback()
                return f"You need {FREE_MATCH_POINTS} points for a free match."
            dup = c.execute(
                "SELECT 1 FROM entries WHERE user_id=? AND mode=? "
                "AND status IN ('pending','approved')", (uid, mode)).fetchone()
            if dup:
                c.rollback()
                return "You already have an entry for this match."
            c.execute("UPDATE wallet SET points=points-? WHERE user_id=?",
                      (FREE_MATCH_POINTS, uid))
            c.execute("INSERT INTO entries(user_id,mode,fee,status,free) "
                      "VALUES(?,?,0,'approved',1)", (uid, mode))
            c.commit()
        return None
    except sqlite3.Error:
        return "Something went wrong. Try again."


# ---------- admin actions ----------
def set_entry_status(entry_id, status):
    with closing(connect()) as c:
        c.execute("UPDATE entries SET status=? WHERE id=?", (status, entry_id))
        c.commit()


def save_room(mode, room_id, room_pass):
    with closing(connect()) as c:
        c.execute("INSERT INTO rooms(mode,room_id,room_pass) VALUES(?,?,?) "
                  "ON CONFLICT(mode) DO UPDATE SET room_id=excluded.room_id, "
                  "room_pass=excluded.room_pass", (mode, room_id.strip(), room_pass.strip()))
        c.commit()


def close_match(mode):
    with closing(connect()) as c:
        c.execute("UPDATE entries SET status='done' WHERE mode=? AND status='approved'",
                  (mode,))
        c.commit()


def award_kills(email, kills):
    email = email.strip().lower()
    with closing(connect()) as c:
        u = c.execute("SELECT id,nick FROM users WHERE email=?", (email,)).fetchone()
        if not u:
            return "No player with that email.", None
        pts = int(kills) * POINTS_PER_KILL
        c.execute("INSERT INTO wallet(user_id,points) VALUES(?,?) "
                  "ON CONFLICT(user_id) DO UPDATE SET points=points+?",
                  (u["id"], pts, pts))
        c.commit()
    return None, f"{u['nick']} got +{pts} points."


# ---------- UI ----------
def _qr_html():
    try:
        with open(QR_PATH, "rb") as f:
            b64 = base64.b64encode(f.read()).decode()
        return f'<img src="data:image/png;base64,{b64}" alt="Paytm QR">'
    except OSError:
        return '<div class="qrmiss">Add paytm_qr.png next to app.py</div>'


def _stepper(stage):
    labels = ["Choose", "Pay", "Verify", "Room"]
    parts = []
    for i, lab in enumerate(labels):
        cls = " done" if i < stage else (" now" if i == stage else "")
        mark = "✓" if i < stage else str(i + 1)
        parts.append(f'<div class="stp{cls}"><b>{mark}</b><span>{lab}</span></div>')
    return f'<div class="stepper">{"".join(parts)}</div>'


def _admin_panel():
    with st.expander("ADMIN PANEL"):
        if not ADMIN_PASSWORD:
            st.info("Set the ADMIN_PASSWORD environment variable to enable this panel.")
            return
        if not st.session_state.get("is_admin"):
            pw = st.text_input("Admin password", type="password", key="adm_pw")
            if st.button("UNLOCK", key="adm_unlock"):
                if hmac.compare_digest(pw.encode(), ADMIN_PASSWORD.encode()):
                    st.session_state["is_admin"] = True
                    st.rerun()
                else:
                    st.error("Wrong password.")
            return

        st.markdown("**Pending payments** (check the UTR in your Paytm app first)")
        with closing(connect()) as c:
            rows = c.execute(
                "SELECT e.id,e.mode,e.fee,e.utr,u.nick,u.email FROM entries e "
                "JOIN users u ON u.id=e.user_id WHERE e.status='pending' "
                "ORDER BY e.id").fetchall()
        if not rows:
            st.caption("No pending payments.")
        for r in rows:
            a, b, c2 = st.columns([4, 1, 1])
            a.markdown(f"**{html.escape(r['nick'])}** · {html.escape(r['email'])}  \n"
                       f"{html.escape(r['mode'])} · ₹{r['fee']} · UTR `{r['utr']}`")
            if b.button("APPROVE", key=f"ap{r['id']}"):
                set_entry_status(r["id"], "approved")
                st.rerun()
            if c2.button("REJECT", key=f"rj{r['id']}"):
                set_entry_status(r["id"], "rejected")
                st.rerun()

        st.markdown("**Room details**")
        names = [m[0] for m in MODES]
        rm = st.selectbox("Match", names, key="adm_mode")
        cur = get_room(rm)
        rid = st.text_input("Room ID", value=cur["room_id"] if cur else "", key=f"adm_rid_{rm}")
        rpw = st.text_input("Room password", value=cur["room_pass"] if cur else "",
                            key=f"adm_rpw_{rm}")
        c1, c2 = st.columns(2)
        if c1.button("SAVE ROOM", key="adm_save_room"):
            save_room(rm, rid, rpw)
            st.success("Room saved.")
        if c2.button("CLOSE MATCH (clear entries)", key="adm_close"):
            close_match(rm)
            st.success("Approved entries for this match are closed.")

        st.markdown(f"**Add kills** ({POINTS_PER_KILL} points per kill)")
        em = st.text_input("Player email", key="adm_em")
        kills = st.number_input("Kills", min_value=0, step=1, key="adm_kills")
        if st.button("ADD POINTS", key="adm_pts"):
            err, ok = award_kills(em, kills)
            st.error(err) if err else st.success(ok)

        if st.button("LOCK ADMIN", key="adm_lock"):
            st.session_state.pop("is_admin", None)
            st.rerun()


def slide_play(user, goto):
    if not user:
        _h("""
        <div class="slide">
          <div class="sec-title">PLAY <em>NOW</em></div>
          <div class="sec-sub">Log in first to pick a match and pay the entry fee.</div>
        </div>""")
        st.button("GO TO LOGIN  →", type="primary", on_click=goto,
                  args=("Register",), key="play_login")
        return

    uid = user["id"]
    pts = get_points(uid)
    pct = int(min(pts, FREE_MATCH_POINTS) / FREE_MATCH_POINTS * 100)
    _h(f"""
    <div class="slide">
      <div class="sec-title">PLAY <em>MATCH</em></div>
      <div class="sec-sub">Pick a match, pay the entry fee, get the room.</div>
      <div class="glass ptcard">
        <div class="stat"><div class="k">Your points</div></div>
        <div class="big">{pts} <span style="font-size:1rem;color:var(--mut)">/ {FREE_MATCH_POINTS}</span></div>
        <div class="bar"><i style="width:{pct}%"></i></div>
        <div class="sec-sub" style="margin:8px 0 0;font-size:.95rem">
          {POINTS_PER_KILL} points per kill · reach {FREE_MATCH_POINTS} points = 1 free match</div>
      </div>
    </div>""")

    mode = st.radio("Match", [m[0] for m in MODES], key="play_mode", horizontal=True,
                    label_visibility="collapsed",
                    format_func=lambda n: f"{n.upper()} · ₹{MODE_FEE[n]}")
    fee = MODE_FEE[mode]
    entry = active_entry(uid, mode)
    stage = 3 if (entry and entry["status"] == "approved") else (2 if entry else 1)
    _h(_stepper(stage))

    if entry and entry["status"] == "approved":
        room = get_room(mode)
        tag = "FREE MATCH (POINTS)" if entry["free"] else "PAYMENT VERIFIED"
        if room and room["room_id"]:
            _h(f"""
            <div class="glass room">
              <div class="rk2">✓ {tag} · {html.escape(mode)}</div>
              <div class="rk2" style="margin-top:12px">Room ID</div>
              <div class="rv">{html.escape(room["room_id"])}</div>
              <div class="rk2">Password</div>
              <div class="rv">{html.escape(room["room_pass"] or "-")}</div>
              <div class="sec-sub" style="margin:0">Join 10 minutes before the match. Late players lose the match.</div>
            </div>""")
        else:
            _h(f'<div class="notice wait">✓ {tag}. Room ID and password will appear here as soon as the admin shares them. Refresh in a minute.</div>')
        return

    if entry and entry["status"] == "pending":
        _h(f"""<div class="notice wait">Payment received for UTR <b>{html.escape(entry["utr"] or "")}</b>.
        Waiting for admin to verify it. Room unlocks right after. Refresh this page to check.</div>""")
        return

    _h(f"""
    <div class="glass paybox">
      <div class="paytag">PAYMENT</div>
      <div class="paygrid">
        <div class="qrwrap">{_qr_html()}</div>
        <div class="paydetail">
          <div class="k">Amount to pay</div><div class="amt">₹{fee}</div>
          <div class="k">Match</div><div class="v">{html.escape(mode)}</div>
          <div class="k">Paytm / UPI ID</div><div class="upi">{html.escape(PAYTM_UPI)}</div>
          <ol class="paysteps">
            <li>Scan the QR with Paytm or any UPI app and pay exactly ₹{fee}.</li>
            <li>Copy the 12-digit UTR / transaction ID from the receipt.</li>
            <li>Paste it below. After verification your room unlocks.</li>
          </ol>
        </div>
      </div>
    </div>""")

    c1, c2, c3 = st.columns([1, 2, 1])
    with c2:
        with st.form("pay_form"):
            utr = st.text_input("Transaction ID (UTR, 12 digits)", max_chars=12,
                                placeholder="e.g. 412345678901")
            if st.form_submit_button(f"I HAVE PAID ₹{fee} · SUBMIT", type="primary"):
                err = submit_payment(uid, mode, utr)
                if err:
                    st.error(err)
                else:
                    st.rerun()
        if pts >= FREE_MATCH_POINTS:
            st.caption(f"You have {pts} points. Use {FREE_MATCH_POINTS} of them instead of paying.")
            if st.button(f"USE {FREE_MATCH_POINTS} POINTS · PLAY FREE", key="free_play"):
                err = redeem_free(uid, mode)
                if err:
                    st.error(err)
                else:
                    st.rerun()


def play_page(user, goto):
    slide_play(user, goto)
    _admin_panel()
