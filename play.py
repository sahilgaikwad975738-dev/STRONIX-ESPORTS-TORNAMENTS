"""Stronix Esports - Play module (entry fee -> UPI QR -> custom room, + points).

Your payment QR is built into this file (QR_B64), so it always shows.
Optional: put a `paytm_qr.png` next to app.py to override the built-in QR.

Optional environment variables:

    PAYTM_UPI=yourname@upi          (shown under the QR, default 9082244589@fam)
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
PAYTM_UPI = os.environ.get("PAYTM_UPI", "9082244589@fam")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "")

# Built-in payment QR (PNG, base64).
QR_B64 = (
    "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"
    "jdrohlp97ZPY2qZvu/PVXQ8+RYdzDWdL4qeegl87g3/qKOOhy8RHLz1U+7nnCxb8XV6nK2aWzztivixPJG9fwhrsDbcy/wmqDB+b"
    "tsll4ovzzZgQC/42r1O4fptJEXXl7k4JU3/fubUmb9QPuebL8LIKaA89yq01xJl49QO5Jfvxo92w8ke7cX+4zodvYRxDOhFMl2lU"
    "smmN1x9/CTv6oTtfbmO9T3zycnvtKrbMFebcJDPQ5t4O8fD1WfcuLGi1aiK3tZ8vt8Ds4NxCufb2rfTIqJVeicN7Mfn7nC7vp+gv"
    "JVQ3CNmTDPVLA3t0wujzWq1shvPjNx66jHg7GYOu180gPoS5XMTwrsNP+I91cjnJh6Df2E/FTRbL6sMPgbfjOtWjJQYFwT4JIlH+"
    "yRjmEHuf/7OHzI9vPGSeUzsWcqLzRVR8rqsMDWdYzvcdg0OWjRrbzojde02iuwMZkKz3fmw32P/suNuI6nODjiPZkk2BBK5+t1EA"
    "TFOKq9YU4rNDgu8WiN17CQ7+P7NHPqqTJ1a2tk70d1IqOBOBOeoNENzvJ1lSov0PVlCaAfZXJm79h93gy/EKwf11B01TP9FPOp4j"
    "VEZVCFXuj1eY+50U77vjYXC/n1RwQM9eNq9/pJnI2ttsQ9WnibIEkxM9LOE8ukzCiS0sJsiWavivOs85cCbtkae65HFTytUvhQ6h"
    "1Gpe24LNvi6lYuhLdLm2x+Vi9baAzvOb299QuZzkRWkrJXd4bIMqZbgVlmsyNVtSaDQ5aCU0OQKywvplkwiIJkp1zLYWNhETAhi0"
    "HE/Uu1G1JSX6mDyBffXlD4iLJnQ6ifCZanhLnA83tUJDiWjy6HaWShgjzbm+sCHXWtd1dyxKDz9L6B18MyyQOwgvlExt+W8/hJrQ"
    "7A4vlk0MQX/N96hx23sxY+TVdaGIWU0oIpo0feJDx4ADgvWzM8+LjJImDaAXAzGCOg8W5z2kzgEbHxVY3dJlnAsAmuCpNx/nLlFE"
    "MEonEpXMLBo6aT2UlAxtco4IuMre5P/eMowf28t1S7TZQfy2RkP2Lucvf6qJDLUF8dwPf1iaiKre56sXPB0sw3e1vUNHJrlUp/NC"
    "yZnRTsdnCCrvKPBpW5DspsMwnv/WxsEj4KX0Ez11+d16Mt/HrJxO2d7vTVplXhEfAV6BP917BPRwv0fWXzaa11dmdX5p0uAPS5IV"
    "CHa5PboCc+/ftYZWLCB0JztI2XpofZLMZexw+T4OaiV2j4cmpxPAiaQaTzk5TybRuASGfmVd4+ejislsWl2nxJZkhb4Yx7n/pKl2"
    "LcZLKiwVsFbML6BNEpCkj6xAWiWWZPTt3trJ2hPePzo5/x5ZniOkHKUJsHpA9jW+hNGBvDDhVXVOWCZWfvbRZnumTkmM6lp0GpCt"
    "rOwdtyq/0S42c6KpgUyt4EAEkmMayrIiM2chyrJvLVQ8a1P6+YlkZIqYJpOd12z3I7szoihRbub1bPW1Xf5RV2BMa77pFuaYTFCj"
    "mMgemfC2QP1yU2MpRzVFQzAHHBoJIiY5lknmOTSVXi1uR3jupknHU2muz/BJLvBCETb5RfQkztf55oZwi9pNTOoageeG+rRZb4s1"
    "2b5DQ3u1i+qY5U2ymoQJmnozZ/A4o9RdWkTZge70RUWUMq9sDIfEVZa3nQ9LijhY3mKV/GHzGp2rvmo0N9lEO3kkqolmVZvZs2X7"
    "rEuU8yzDhu6UtI/sCaBm+CK7MkuA10mahSdSICxr7/zdWy1xeyK5el+XD3j1fBEB8y5hj/7Sfv0+2WfcZ5Fp7bP0l5Irr5bAhbOZ"
    "n/BWPzvM+3lcu6V56TiqE4M+/gK86l5ozPk9LtJpS5u/edYYdrg73nrfp3TubVC0U7pchzsbvYXmimiUmqC6vynept5cic4pKp55"
    "C6xhRQalSwj4djtfz4C4y7+snJAOMZG/TUkhJgQA23YBT3dm4S3c3Q5RNqH0h9ttI6SiE1VsYCXL3u6yqTY1WKc/V7b4OxlTULju"
    "X4ajrDyAD5Ba6nT09gbedL7Msm0v/vKJrDUT7Xl4l28ioi3ZtMUiLrMM5EiPbAr1ygjRt9n50Vu4s+rL/rcx2bNHOX2bI1/hh8V2"
    "b+gNUZgkYf9HksvTmD4JqJRUz1J/3qqQ2h6hPGuI/Lc1fuk7MOoA/x/QcpN7XSjomwAAAABJRU5ErkJggg=="
)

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
    """Use paytm_qr.png if present, otherwise the built-in QR."""
    try:
        with open(QR_PATH, "rb") as f:
            b64 = base64.b64encode(f.read()).decode()
    except OSError:
        b64 = "".join(QR_B64)
    if not b64:
        return '<div class="qrmiss">QR not available</div>'
    return f'<img src="data:image/png;base64,{b64}" alt="Payment QR">'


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

        st.markdown("**Pending payments** (check the UTR in your UPI app first)")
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
          <div class="k">UPI ID</div><div class="upi">{html.escape(PAYTM_UPI)}</div>
          <ol class="paysteps">
            <li>Scan the QR with any UPI app and pay exactly ₹{fee}.</li>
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
