"""Stronix Esports - Inferno Cup tournament site (Streamlit + SQLite).

Run locally:
    pip install -r requirements.txt
    streamlit run app.py
"""
import base64
import hashlib
import hmac
import html
import io
import os
import re
import secrets
import sqlite3
from contextlib import closing
from datetime import datetime, timezone, timedelta

import streamlit as st
import play

BASE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE, "stronix.db")

MAX_SQUADS = 48
IST = timezone(timedelta(hours=5, minutes=30))
START = datetime(2026, 12, 20, 18, 0, tzinfo=IST)

SCHEDULE = [("Qualifiers", "20 Dec 2026", "Bermuda", "6:00 PM"),
            ("Semi-finals", "21 Dec 2026", "Purgatory", "6:00 PM"),
            ("Grand final", "22 Dec 2026", "Kalahari", "7:00 PM")]
# Sample standings. Put the PLAYER name of each winner here (not the team name):
# (rank, player name, points, kills)
LEADERBOARD = [(1, "SHADOW_X", 74, 188), (2, "Vikram77", 69, 171),
               (3, "NightFury", 61, 160), (4, "ZoneKing", 52, 144)]
RULES = [
    "Squads have 4 players plus 1 optional substitute.",
    "Every player joins on their own account. Account sharing means disqualification.",
    "Hacks, emulator macros and teaming with other squads are banned.",
    "Join the custom room 10 minutes before the match. Late squads lose the match.",
    "Points: 1 per kill, plus placement points (Booyah = 12). Admin decisions are final.",
]
CUSTOM_SETTINGS = [
    ("Mode", "Battle Royale · Squad"),
    ("Squad size", "4 players + 1 sub"),
    ("Slots", f"{MAX_SQUADS} squads"),
    ("Map pool", "Bermuda · Purgatory · Kalahari"),
    ("Room join", "10 min before match"),
    ("Scoring", "1 per kill + placement"),
]
CUSTOM_STEPS = [
    ("01", "Register", "Create your account and lock in your squad before the slots run out."),
    ("02", "Get the room", "Room ID and password are shared with registered squads before every match."),
    ("03", "Join and win", "Be inside the custom room 10 minutes early. Late squads lose the match."),
]
BASE_SLIDES = ["Home", "Tournament", "Custom", "Entry Fees", "Rules", "Register"]
SLIDES = BASE_SLIDES + ["Play"]  # "Play" tab is shown only after login
SOLO_FEE = 30  # Bermuda Solo, per player
# (mode, players per side, entry fee per player, total prize for the winning side)
CUSTOM_MODES = [("1v1 Custom", 1, 20, 30),
                ("2v2 Custom", 2, 20, 60),
                ("4v4 Custom", 4, 20, 120)]

# Logo (transparent PNG) embedded so the app never fails on a missing image file.
LOGO_B64 = (
    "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"
    "1whEl5JzAAAAAElFTkSuQmCC"
)
ICON_B64 = (
    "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"
)


def _page_icon():
    try:
        from PIL import Image
        return Image.open(io.BytesIO(base64.b64decode("".join(ICON_B64))))
    except Exception:
        return "🔥"


st.set_page_config(page_title="Stronix Esports - Inferno Cup",
                   page_icon=_page_icon(), layout="wide")

LOGO_B64 = "".join(LOGO_B64)
ICON_B64 = "".join(ICON_B64)

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Orbitron:wght@500;700;900&family=Rajdhani:wght@400;500;600;700&display=swap');
:root{--or:#ff7a00;--am:#ffb000;--cy:#00e5ff;--vi:#8b5cf6;--mg:#ff2d95;--tx:#e9edf7;--mut:#8f9ab3;}
.stApp{
  background:
    radial-gradient(900px 520px at 92% -5%, rgba(255,122,0,.30), transparent 60%),
    radial-gradient(800px 560px at -5% 10%, rgba(139,92,246,.30), transparent 60%),
    radial-gradient(760px 520px at 50% 118%, rgba(0,229,255,.17), transparent 60%),
    linear-gradient(rgba(255,255,255,.035) 1px, transparent 1px),
    linear-gradient(90deg, rgba(255,255,255,.035) 1px, transparent 1px),
    linear-gradient(160deg,#07080f 0%,#0b0d1c 55%,#0a0716 100%);
  background-size:auto,auto,auto,46px 46px,46px 46px,auto;
  background-attachment:fixed;
  color:var(--tx);
  font-family:'Rajdhani',sans-serif;
}
header[data-testid="stHeader"]{background:transparent;}
#MainMenu,footer{visibility:hidden;}
.block-container{max-width:1100px;padding:1.2rem 1.2rem 3rem;}
.stApp label,.stApp label p,.stApp [data-testid="stWidgetLabel"] p{color:#cfd6e6 !important;font-family:'Rajdhani',sans-serif;font-weight:600;letter-spacing:.04em;}
[data-testid="InputInstructions"]{display:none;}

/* top bar */
.topbar{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:10px 18px;margin-bottom:16px;border:1px solid rgba(255,255,255,.09);border-radius:16px;background:rgba(14,16,32,.55);backdrop-filter:blur(10px);}
.brand{display:flex;align-items:center;gap:12px;}
.brand img{height:42px;filter:drop-shadow(0 0 10px rgba(255,122,0,.5));}
.brand b{display:block;font-family:'Orbitron',sans-serif;letter-spacing:.14em;font-size:1.02rem;color:#fff;}
.brand small{display:block;color:var(--or);letter-spacing:.46em;font-size:.66rem;font-weight:700;}
.chips{display:flex;gap:8px;flex-wrap:wrap;justify-content:flex-end;}
.chip{font-family:'Orbitron',sans-serif;font-size:.66rem;letter-spacing:.14em;padding:7px 12px;border-radius:999px;border:1px solid rgba(255,122,0,.5);color:var(--am);background:rgba(255,122,0,.08);}
.chip.cy{border-color:rgba(0,229,255,.5);color:var(--cy);background:rgba(0,229,255,.07);}
.slidetag{display:inline-flex;align-items:center;gap:9px;font-family:'Orbitron',sans-serif;font-weight:800;font-size:.8rem;letter-spacing:.16em;padding:8px 16px;border-radius:999px;color:#190b05;background:linear-gradient(90deg,#ffb000,#ff5a00);box-shadow:0 0 24px rgba(255,98,0,.55);animation:tagIn .7s cubic-bezier(.2,.8,.2,1) both;}
.slidetag i{width:8px;height:8px;border-radius:50%;background:#190b05;display:block;animation:pulse 1.4s ease-in-out infinite;}
@keyframes tagIn{from{opacity:0;transform:translateX(70px);letter-spacing:.7em;filter:blur(6px);}to{opacity:1;transform:none;letter-spacing:.16em;filter:none;}}
@keyframes pulse{0%,100%{opacity:1;transform:scale(1);}50%{opacity:.35;transform:scale(.6);}}

/* slide nav (radio) */
div[role="radiogroup"]{gap:8px;justify-content:center;flex-wrap:wrap;}
div[role="radiogroup"] label{background:rgba(255,255,255,.05);border:1px solid rgba(255,255,255,.12);border-radius:999px;padding:8px 18px;cursor:pointer;transition:.2s;margin:0;}
div[role="radiogroup"] label>div:first-of-type{display:none;}
div[role="radiogroup"] label:hover{border-color:var(--or);}
div[role="radiogroup"] label:has(input:checked){background:linear-gradient(90deg,#ff9a00,#ff5a00);border-color:transparent;box-shadow:0 0 22px rgba(255,122,0,.45);}
div[role="radiogroup"] label p{font-family:'Orbitron',sans-serif;font-size:.72rem;letter-spacing:.12em;margin:0;color:#dfe5f3 !important;}
div[role="radiogroup"] label:has(input:checked) p{color:#190b05 !important;font-weight:800;}

/* slides */
.slide{animation:slideIn .55s cubic-bezier(.2,.8,.2,1) both;}
@keyframes slideIn{from{opacity:0;transform:translateX(42px);}to{opacity:1;transform:none;}}
.glass{background:linear-gradient(160deg,rgba(255,255,255,.075),rgba(255,255,255,.02));border:1px solid rgba(255,255,255,.10);border-radius:18px;padding:20px;backdrop-filter:blur(10px);box-shadow:0 10px 40px rgba(0,0,0,.35);}
.sec-title{font-family:'Orbitron',sans-serif;font-size:1.55rem;font-weight:700;color:#fff;letter-spacing:.08em;margin:22px 0 2px;}
.sec-title em{font-style:normal;color:var(--or);}
.sec-sub{color:var(--mut);font-size:1.08rem;margin-bottom:16px;}
.grid{display:grid;gap:14px;margin-bottom:6px;}
.g4{grid-template-columns:repeat(4,minmax(0,1fr));}
.g3{grid-template-columns:repeat(3,minmax(0,1fr));}
.g2{grid-template-columns:repeat(2,minmax(0,1fr));}
@media(max-width:820px){.g4{grid-template-columns:repeat(2,minmax(0,1fr));}.g3,.g2{grid-template-columns:1fr;}}

/* hero */
.hero{text-align:center;padding:18px 10px 4px;}
.hero img{width:200px;max-width:55%;filter:drop-shadow(0 0 34px rgba(255,122,0,.45));}
.kicker{font-family:'Orbitron',sans-serif;letter-spacing:.42em;font-size:.74rem;color:var(--cy);margin-top:6px;}
.title{font-family:'Orbitron',sans-serif;font-weight:900;font-size:clamp(2rem,6vw,4rem);line-height:1.08;margin:8px 0;background:linear-gradient(90deg,#ffb000,#ff5a00 45%,#ff2d95);-webkit-background-clip:text;background-clip:text;color:transparent;-webkit-text-fill-color:transparent;}
.sub{color:var(--mut);font-size:1.18rem;max-width:660px;margin:0 auto;}
.cd{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;max-width:620px;margin:20px auto 18px;}
.cdbox{text-align:center;padding:14px 6px;border-radius:16px;border:1px solid rgba(255,122,0,.35);background:rgba(10,12,26,.65);box-shadow:inset 0 0 24px rgba(255,122,0,.08),0 0 24px rgba(255,122,0,.10);}
.cdbox .num{font-family:'Orbitron',sans-serif;font-weight:900;font-size:clamp(1.5rem,5vw,2.4rem);color:#fff;text-shadow:0 0 18px rgba(255,122,0,.7);}
.cdbox .lbl{font-size:.74rem;letter-spacing:.3em;color:var(--mut);margin-top:2px;text-transform:uppercase;}
.cd-live{text-align:center;font-family:'Orbitron',sans-serif;color:#2dff9a;letter-spacing:.3em;font-size:1.3rem;margin:24px 0;}
.stat .k{font-size:.75rem;letter-spacing:.28em;color:var(--mut);text-transform:uppercase;}
.stat .v{font-family:'Orbitron',sans-serif;font-weight:700;font-size:1.5rem;color:#fff;margin-top:6px;}
.stat .v.or{color:var(--am);}
.bar{height:8px;border-radius:99px;background:rgba(255,255,255,.1);overflow:hidden;margin-top:12px;}
.bar i{display:block;height:100%;border-radius:99px;background:linear-gradient(90deg,var(--cy),var(--or));}

/* schedule / custom cards */
.stage{border-left:3px solid var(--or);}
.stage .n{font-family:'Orbitron',sans-serif;font-size:.7rem;letter-spacing:.3em;color:var(--or);}
.stage .nm{font-family:'Orbitron',sans-serif;font-weight:700;font-size:1.15rem;color:#fff;margin:6px 0 10px;}
.stage .ln{color:#cbd3e4;font-size:1.05rem;}
.stage .ln b{color:#fff;}
.set .k{font-size:.72rem;letter-spacing:.28em;color:var(--cy);text-transform:uppercase;}
.set .v{font-size:1.25rem;font-weight:700;color:#fff;margin-top:6px;}
.step .big{font-family:'Orbitron',sans-serif;font-weight:900;font-size:2rem;color:rgba(255,122,0,.9);}
.step .nm{font-family:'Orbitron',sans-serif;font-weight:700;color:#fff;margin:4px 0 6px;letter-spacing:.06em;}
.step .tx{color:#bcc5d8;font-size:1.05rem;}

/* leaderboard */
.lbwrap{overflow-x:auto;}
.lb{width:100%;border-collapse:collapse;}
.lb th{text-align:left;font-size:.72rem;letter-spacing:.26em;color:var(--mut);text-transform:uppercase;padding:8px 12px;border-bottom:1px solid rgba(255,255,255,.12);}
.lb td{padding:13px 12px;border-bottom:1px solid rgba(255,255,255,.06);color:#e9edf7;font-size:1.1rem;}
.lb tr:last-child td{border-bottom:none;}
.rk{display:inline-block;min-width:30px;text-align:center;padding:3px 0;border-radius:8px;font-family:'Orbitron',sans-serif;font-size:.85rem;background:rgba(255,255,255,.08);}
.rk.r1{background:#ffc400;color:#1b1200;}
.rk.r2{background:#cfd8e8;color:#10141c;}
.rk.r3{background:#ff9b5c;color:#1c0d03;}

/* fees */
.fee{text-align:center;}
.fee .nm{font-family:'Orbitron',sans-serif;font-weight:700;font-size:1rem;color:#fff;letter-spacing:.06em;}
.fee .amt{font-family:'Orbitron',sans-serif;font-weight:900;font-size:2rem;color:var(--am);margin:10px 0 0;text-shadow:0 0 18px rgba(255,122,0,.45);}
.fee .per{font-size:.74rem;letter-spacing:.3em;color:var(--mut);text-transform:uppercase;}
.fee .note{margin-top:12px;color:#bcc5d8;font-size:1.05rem;}
.fee.solo{border-color:rgba(0,229,255,.45);}
.fee.solo .amt{color:var(--cy);text-shadow:0 0 18px rgba(0,229,255,.4);}
.lb td.hl{color:var(--am);font-weight:700;}
/* rules */
.rule{display:flex;gap:16px;align-items:flex-start;margin-bottom:12px;padding:16px 18px;}
.rule .no{flex:0 0 auto;width:42px;height:42px;border-radius:12px;display:flex;align-items:center;justify-content:center;font-family:'Orbitron',sans-serif;font-weight:900;color:#190b05;background:linear-gradient(135deg,#ffb000,#ff5a00);box-shadow:0 0 18px rgba(255,122,0,.4);}
.rule .tx{font-size:1.18rem;color:#e3e8f4;padding-top:6px;}

/* auth */
.authhead{text-align:center;margin-top:6px;}
.authhead img{width:150px;filter:drop-shadow(0 0 28px rgba(255,122,0,.5));}
.authhead .sec-title{margin-top:8px;}
.notice{padding:14px 18px;border-radius:14px;margin:10px 0;font-size:1.12rem;}
.notice.ok{border:1px solid rgba(45,255,154,.45);background:rgba(45,255,154,.08);color:#b6ffd9;}
.me{font-size:1.1rem;color:#cfd6e6;}
.me b{color:#fff;}

/* widgets */
[data-testid="stForm"]{background:rgba(255,255,255,.04);border:1px solid rgba(255,255,255,.10);border-radius:18px;padding:18px;}
div[data-baseweb="input"],div[data-baseweb="base-input"]{background:rgba(255,255,255,.06) !important;border-radius:12px !important;}
div[data-baseweb="input"]{border:1px solid rgba(255,255,255,.14) !important;}
div[data-baseweb="input"]:focus-within{border-color:var(--or) !important;box-shadow:0 0 0 1px var(--or);}
.stTextInput input{color:#fff !important;-webkit-text-fill-color:#fff;font-family:'Rajdhani',sans-serif;font-size:1.05rem;}
.stTextInput input::placeholder{color:#7d88a3;-webkit-text-fill-color:#7d88a3;}
button[data-baseweb="tab"]{font-family:'Orbitron',sans-serif;letter-spacing:.1em;}
button[data-baseweb="tab"] p{font-size:.78rem;color:#cfd6e6 !important;}
button[data-baseweb="tab"][aria-selected="true"] p{color:var(--or) !important;}
div[data-baseweb="tab-highlight"]{background:var(--or) !important;}
.stButton>button,[data-testid="stFormSubmitButton"]>button{width:100%;border-radius:12px;font-family:'Orbitron',sans-serif;letter-spacing:.1em;padding:.6rem 1rem;border:1px solid rgba(255,255,255,.18);background:rgba(255,255,255,.06);color:#fff;transition:.2s;}
.stButton>button p,[data-testid="stFormSubmitButton"]>button p{color:inherit !important;font-family:'Orbitron',sans-serif;font-size:.78rem;letter-spacing:.1em;}
.stButton>button:hover,[data-testid="stFormSubmitButton"]>button:hover{border-color:var(--or);box-shadow:0 0 18px rgba(255,122,0,.35);color:#fff;}
.stButton>button:disabled{opacity:.35;}
button[kind="primary"],button[kind="primaryFormSubmit"],button[data-testid="stBaseButton-primary"],button[data-testid="stBaseButton-primaryFormSubmit"]{background:linear-gradient(90deg,#ff9a00,#ff4d00) !important;border:none !important;color:#190b05 !important;font-weight:800;box-shadow:0 0 22px rgba(255,98,0,.4);}
button[kind="primary"]:hover,button[kind="primaryFormSubmit"]:hover,button[data-testid="stBaseButton-primary"]:hover,button[data-testid="stBaseButton-primaryFormSubmit"]:hover{filter:brightness(1.1);color:#190b05 !important;}


.champ{text-align:center;border-color:rgba(255,196,0,.6);box-shadow:0 0 34px rgba(255,176,0,.2);margin-bottom:14px;}
.champ .k{font-size:.74rem;letter-spacing:.34em;color:var(--cy);text-transform:uppercase;}
.champ .nm{font-family:'Orbitron',sans-serif;font-weight:900;font-size:clamp(1.5rem,5vw,2.3rem);color:#ffc400;margin:6px 0 2px;text-shadow:0 0 22px rgba(255,176,0,.5);}
.champ .pts{color:var(--mut);letter-spacing:.14em;font-size:.95rem;}

/* mobile */
html,body,.stApp,[data-testid="stMain"]{overflow-x:hidden;}
.st-key-navrow [data-testid="stHorizontalBlock"]{flex-wrap:nowrap !important;gap:.5rem !important;align-items:center;}
.st-key-navrow [data-testid="stColumn"],.st-key-navrow [data-testid="column"]{min-width:0 !important;}
@media(max-width:820px){.stApp{background-attachment:scroll;}}
@media(max-width:640px){
.block-container{padding:.6rem .7rem 2.5rem !important;}
.topbar{padding:8px 12px;margin-bottom:12px;}
.brand img{height:34px;}
.brand b{font-size:.9rem;}
.brand small{font-size:.58rem;letter-spacing:.38em;}
.chip.evt,.chip.usr{display:none;}
.slidetag{font-size:.64rem;padding:6px 12px;letter-spacing:.1em;}
div[role="radiogroup"]{gap:6px;}
div[role="radiogroup"] label{padding:6px 11px;}
div[role="radiogroup"] label p{font-size:.58rem;letter-spacing:.08em;}
.sec-title{font-size:1.2rem;margin-top:16px;}
.sec-sub{font-size:1rem;}
.glass{padding:14px;border-radius:14px;}
.hero img{width:150px;}
.kicker{letter-spacing:.2em;font-size:.62rem;}
.sub{font-size:1.05rem;}
.cd{gap:8px;}
.cdbox{padding:10px 2px;border-radius:12px;}
.cdbox .lbl{font-size:.56rem;letter-spacing:.1em;}
.fee .amt{font-size:1.5rem;}
.lb th{letter-spacing:.1em;font-size:.6rem;padding:6px 8px;white-space:nowrap;}
.lb td{padding:10px 8px;font-size:1rem;white-space:nowrap;}
.rule{padding:12px;gap:12px;}
.rule .no{width:36px;height:36px;}
.rule .tx{font-size:1.05rem;padding-top:4px;}
.authhead img{width:120px;}
[data-testid="stForm"]{padding:12px;}
.stButton>button,[data-testid="stFormSubmitButton"]>button{padding:.55rem .4rem;}
.stButton>button p,[data-testid="stFormSubmitButton"]>button p{font-size:.64rem;letter-spacing:.06em;}
.dots{gap:5px;}
.dots i.on{width:22px;}
}

/* slide dots + footer */
.dots{display:flex;gap:8px;justify-content:center;align-items:center;padding-top:14px;}
.dots i{width:8px;height:8px;border-radius:50%;background:rgba(255,255,255,.22);display:block;}
.dots i.on{width:30px;border-radius:99px;background:var(--or);box-shadow:0 0 14px rgba(255,122,0,.7);}
.foot{text-align:center;color:#6f7a95;font-size:.9rem;letter-spacing:.12em;margin-top:26px;}
</style>
"""


def H(markup):
    """Render raw HTML. Lines are stripped and joined so markdown never
    mistakes indented HTML for a code block."""
    st.markdown("".join(line.strip() for line in markup.splitlines()),
                unsafe_allow_html=True)


# ---------- database ----------
def connect():
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    return conn


@st.cache_resource
def init_db():
    with closing(connect()) as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS users(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT UNIQUE NOT NULL,
            nick TEXT NOT NULL,
            pw TEXT NOT NULL,
            created TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS squads(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER UNIQUE NOT NULL REFERENCES users(id),
            name TEXT NOT NULL,
            leader_uid TEXT NOT NULL,
            created TEXT DEFAULT CURRENT_TIMESTAMP);
        """)
        c.commit()
    return True


init_db()
play.init_play_db()


# ---------- helpers ----------
def hash_pw(pw):
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), 200_000)
    return f"{salt}${digest.hex()}"


def check_pw(pw, stored):
    try:
        salt, digest = stored.split("$", 1)
    except ValueError:
        return False
    test = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), 200_000)
    return hmac.compare_digest(test.hex(), digest)


def squad_count():
    with closing(connect()) as c:
        return c.execute("SELECT COUNT(*) FROM squads").fetchone()[0]


def current_user():
    uid = st.session_state.get("uid")
    if not uid:
        return None
    with closing(connect()) as c:
        return c.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()


def my_squad(user_id):
    with closing(connect()) as c:
        return c.execute("SELECT * FROM squads WHERE user_id=?",
                         (user_id,)).fetchone()


def do_signup(nick, email, pw):
    nick, email = nick.strip(), email.strip().lower()
    if not nick:
        return "Enter your in-game name."
    if not re.match(r"^\S+@\S+\.\S+$", email):
        return "Enter a valid email address."
    if len(pw) < 6:
        return "Use a password with at least 6 characters."
    try:
        with closing(connect()) as c:
            cur = c.execute("INSERT INTO users(email,nick,pw) VALUES(?,?,?)",
                            (email, nick[:32], hash_pw(pw)))
            c.commit()
            st.session_state["uid"] = cur.lastrowid
            st.session_state["go_play"] = True
        return None
    except sqlite3.IntegrityError:
        return "That email already has an account. Log in instead."


def do_login(email, pw):
    email = email.strip().lower()
    if "," in email:
        return "Your email has a comma (,) instead of a dot (.). Use a dot, like name@gmail.com."
    with closing(connect()) as c:
        row = c.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
    if row and check_pw(pw, row["pw"]):
        st.session_state["uid"] = row["id"]
        st.session_state["go_play"] = True
        return None
    return "Email or password is wrong. Check both and try again."


def do_register(user_id, name, uid):
    name, uid = name.strip()[:24], uid.strip()
    if not name:
        return "Enter a squad name."
    if not re.fullmatch(r"\d{8,12}", uid):
        return "Free Fire UID must be 8 to 12 digits."
    try:
        with closing(connect()) as c:
            c.execute("BEGIN IMMEDIATE")  # lock so the slot limit can't be beaten
            count = c.execute("SELECT COUNT(*) FROM squads").fetchone()[0]
            if count >= MAX_SQUADS:
                c.rollback()
                return f"All {MAX_SQUADS} slots are filled."
            c.execute("INSERT INTO squads(user_id,name,leader_uid) VALUES(?,?,?)",
                      (user_id, name, uid))
            c.commit()
        return None
    except sqlite3.IntegrityError:
        return "You have already registered a squad."


# ---------- Google login (Streamlit built-in OIDC) ----------
def google_ready():
    """True only when Streamlit supports st.login and [auth] secrets exist."""
    try:
        return hasattr(st, "login") and "auth" in st.secrets
    except Exception:
        return False


def google_sync():
    """If the visitor signed in with Google, log them into our own account
    (created automatically the first time, matched by verified email)."""
    if st.session_state.get("uid") or not google_ready():
        return
    try:
        u = st.user
        if not getattr(u, "is_logged_in", False):
            return
        email = (u.get("email") or "").strip().lower()
        if not email or u.get("email_verified") is False:
            return
        nick = (u.get("name") or email.split("@")[0]).strip()[:32]
    except Exception:
        return
    with closing(connect()) as c:
        row = c.execute("SELECT id FROM users WHERE email=?", (email,)).fetchone()
        if row:
            uid = row["id"]
        else:
            cur = c.execute("INSERT INTO users(email,nick,pw) VALUES(?,?,?)",
                            (email, nick, hash_pw(secrets.token_urlsafe(32))))
            c.commit()
            uid = cur.lastrowid
    st.session_state["uid"] = uid
    st.session_state["go_play"] = True


def do_logout():
    st.session_state.pop("uid", None)
    if google_ready() and getattr(st.user, "is_logged_in", False):
        st.logout()  # also clears the Google session and reruns


# ---------- navigation ----------
def go(delta):
    i = SLIDES.index(st.session_state["slide"]) + delta
    st.session_state["slide"] = SLIDES[min(max(i, 0), len(SLIDES) - 1)]


def goto(name):
    st.session_state["slide"] = name


# ---------- UI pieces ----------
def logo_img(cls=""):
    return f'<img class="{cls}" src="data:image/png;base64,{LOGO_B64}" alt="Stronix Esports">'


def slots_html(left):
    left = max(left, 0)
    pct = int(round((MAX_SQUADS - left) / MAX_SQUADS * 100))
    return (f'<div class="bar"><i style="width:{pct}%"></i></div>'
            f'<div class="sec-sub" style="margin:8px 0 0;font-size:.95rem">'
            f'{left} of {MAX_SQUADS} slots left</div>')


def slide_home(left):
    H(f"""
    <div class="slide hero">
      {logo_img()}
      <div class="kicker">FREE FIRE · SQUAD SHOWDOWN</div>
      <div class="title">INFERNO CUP 2026</div>
      <div class="sub">{MAX_SQUADS} squads. {len(SCHEDULE)} maps. One Booyah.
      Register your squad and fight for the Inferno Cup.</div>
    </div>""")
    H(f"""
    <div class="slide grid g3">
      <div class="glass stat"><div class="k">Format</div><div class="v or">4 + 1 SUB</div></div>
      <div class="glass stat"><div class="k">Squad slots</div><div class="v">{max(left, 0)} / {MAX_SQUADS}</div>
        <div class="bar"><i style="width:{int(round((MAX_SQUADS - max(left, 0)) / MAX_SQUADS * 100))}%"></i></div></div>
      <div class="glass stat"><div class="k">Kick-off</div><div class="v">{START.strftime("%d %b")} · {START.strftime("%I:%M %p").lstrip("0")} IST</div></div>
    </div>""")
    _, mid, _ = st.columns([2, 1.4, 2])
    with mid:
        st.button("REGISTER YOUR SQUAD  →", type="primary", on_click=goto,
                  args=("Register",), key="cta_register")


def slide_tournament():
    stages = "".join(
        f'<div class="glass stage"><div class="n">STAGE {i:02d}</div>'
        f'<div class="nm">{html.escape(nm)}</div>'
        f'<div class="ln"><b>Date</b> · {html.escape(dt)}</div>'
        f'<div class="ln"><b>Map</b> · {html.escape(mp)}</div>'
        f'<div class="ln"><b>Time</b> · {html.escape(tm)} IST</div></div>'
        for i, (nm, dt, mp, tm) in enumerate(SCHEDULE, 1))
    rows = "".join(
        f'<tr><td><span class="rk r{r}">{r}</span></td><td>{html.escape(n)}</td>'
        f'<td>{p}</td><td>{k}</td></tr>' for r, n, p, k in LEADERBOARD)
    top = LEADERBOARD[0]
    champ = (f'<div class="glass champ"><div class="k">Current leader</div>'
             f'<div class="nm">{html.escape(top[1])}</div>'
             f'<div class="pts">{top[2]} PTS · {top[3]} KILLS</div></div>')
    H(f"""
    <div class="slide">
      <div class="sec-title">THE <em>TOURNAMENT</em></div>
      <div class="sec-sub">Match schedule and live standings.</div>
      <div class="sec-title" style="font-size:1.15rem">SCHEDULE</div>
      <div class="grid g3">{stages}</div>
      <div class="sec-title" style="font-size:1.15rem">LEADERBOARD</div>
      {champ}
      <div class="glass lbwrap"><table class="lb">
        <tr><th>Rank</th><th>Player</th><th>Points</th><th>Kills</th></tr>{rows}
      </table></div>
    </div>""")


def slide_custom():
    sets = "".join(
        f'<div class="glass set"><div class="k">{html.escape(k)}</div>'
        f'<div class="v">{html.escape(v)}</div></div>' for k, v in CUSTOM_SETTINGS)
    steps = "".join(
        f'<div class="glass step"><div class="big">{n}</div>'
        f'<div class="nm">{html.escape(t)}</div><div class="tx">{html.escape(d)}</div></div>'
        for n, t, d in CUSTOM_STEPS)
    H(f"""
    <div class="slide">
      <div class="sec-title">CUSTOM <em>ROOM</em></div>
      <div class="sec-sub">Match settings and how to get into the lobby.</div>
      <div class="grid g3">{sets}</div>
      <div class="sec-title" style="font-size:1.15rem">HOW IT WORKS</div>
      <div class="grid g3">{steps}</div>
    </div>""")


def slide_fees():
    cards = (
        f'<div class="glass fee solo"><div class="nm">Bermuda Solo</div>'
        f'<div class="amt">₹{SOLO_FEE}</div><div class="per">per player</div>'
        f'<div class="note">Prize announced soon</div></div>')
    cards += "".join(
        f'<div class="glass fee"><div class="nm">{html.escape(nm)}</div>'
        f'<div class="amt">₹{fee}</div><div class="per">per player</div>'
        f'<div class="note">{team * 2} players</div></div>'
        for nm, team, fee, _ in CUSTOM_MODES)
    rows = "".join(
        f'<tr><td>{html.escape(nm)}</td><td>{team * 2}</td>'
        f'<td>₹{team * 2 * fee}</td><td class="hl">₹{prize}</td>'
        f'<td>₹{prize // team}</td></tr>'
        for nm, team, fee, prize in CUSTOM_MODES)
    H(f"""
    <div class="slide">
      <div class="sec-title">ENTRY <em>FEES</em></div>
      <div class="sec-sub">Pick your mode. Fees are per player.</div>
      <div class="grid g4">{cards}</div>
      <div class="sec-title" style="font-size:1.15rem">CUSTOM PRIZE BREAKDOWN</div>
      <div class="glass lbwrap"><table class="lb">
        <tr><th>Mode</th><th>Players</th><th>Total collection</th><th>Winner prize</th><th>Per winner</th></tr>{rows}
      </table></div>
      <div class="sec-sub" style="margin-top:12px">The winning side shares the winner prize equally.</div>
    </div>""")


def slide_rules():
    items = "".join(
        f'<div class="glass rule"><div class="no">{i}</div>'
        f'<div class="tx">{html.escape(r)}</div></div>'
        for i, r in enumerate(RULES, 1))
    H(f"""
    <div class="slide">
      <div class="sec-title">TOURNAMENT <em>RULES</em></div>
      <div class="sec-sub">Read these before you register. Admin decisions are final.</div>
      {items}
    </div>""")


def auth_forms():
    if google_ready():
        st.button("G  CONTINUE WITH GOOGLE", type="primary", on_click=st.login,
                  key="google_login")
        H('<div class="sec-sub" style="text-align:center;margin:8px 0 0">'
          'or use your email</div>')
    t_login, t_signup = st.tabs(["LOG IN", "SIGN UP"])
    with t_login:
        with st.form("login_form"):
            # autocomplete hints let the browser / Google Password Manager save and fill
            email = st.text_input("Email", key="login_email", autocomplete="username")
            pw = st.text_input("Password", type="password", key="login_pw",
                               autocomplete="current-password")
            if st.form_submit_button("LOG IN", type="primary"):
                err = do_login(email, pw)
                if err:
                    st.error(err)
                else:
                    st.rerun()
    with t_signup:
        with st.form("signup_form"):
            nick = st.text_input("In-game name", max_chars=32)
            email = st.text_input("Email", key="signup_email", autocomplete="username")
            pw = st.text_input("Password (min 6 characters)", type="password",
                               key="signup_pw", autocomplete="new-password")
            if st.form_submit_button("CREATE ACCOUNT", type="primary"):
                err = do_signup(nick, email, pw)
                if err:
                    st.error(err)
                else:
                    st.rerun()


def slide_register(user, left):
    if not user:
        _, mid, _ = st.columns([1, 1.6, 1])
        with mid:
            H(f"""
            <div class="slide authhead">
              {logo_img()}
              <div class="sec-title">PLAYER <em>LOGIN</em></div>
              <div class="sec-sub">Log in or create an account to register your squad.</div>
              {slots_html(left)}
            </div>""")
            auth_forms()
        return

    H(f"""
    <div class="slide">
      <div class="sec-title">SQUAD <em>REGISTRATION</em></div>
      <div class="sec-sub">Lock in your squad before all {MAX_SQUADS} slots are gone.</div>
      <div class="glass">{slots_html(left)}</div>
    </div>""")

    who, out = st.columns([4, 1])
    with who:
        H(f'<div class="me">Logged in as <b>{html.escape(user["nick"])}</b></div>')
    if out.button("LOG OUT", key="logout"):
        do_logout()
        st.rerun()

    flash = st.session_state.pop("flash", None)
    if flash:
        H(f'<div class="notice ok">✓ Squad “{html.escape(flash)}” is registered. '
          f'See you on {START.strftime("%d %B")}.</div>')

    st.button("CHOOSE MATCH & PAY  →", type="primary", on_click=goto,
              args=("Play",), key="cta_play")

    squad = my_squad(user["id"])
    if squad:
        H(f"""
        <div class="glass" style="margin-top:12px">
          <div class="set"><div class="k">Your squad</div>
          <div class="v">{html.escape(squad["name"])}</div></div>
          <div class="sec-sub" style="margin:10px 0 0">Leader UID {html.escape(squad["leader_uid"])}
          · See you on {START.strftime("%d %B")}.</div>
        </div>""")
        return

    if left <= 0:
        st.error(f"All {MAX_SQUADS} slots are filled.")
        return

    c1, c2, c3 = st.columns([1, 2, 1])
    with c2:
        with st.form("squad_form"):
            name = st.text_input("Squad name", max_chars=24)
            uid = st.text_input("Leader's Free Fire UID (8 to 12 digits)",
                                max_chars=12)
            if st.form_submit_button("REGISTER SQUAD", type="primary"):
                err = do_register(user["id"], name, uid)
                if err:
                    st.error(err)
                else:
                    st.session_state["flash"] = name.strip()[:24]
                    st.rerun()


# ---------- page ----------
H(CSS + play.EXTRA_CSS)
google_sync()
st.session_state.setdefault("slide", SLIDES[0])
if st.session_state.pop("go_play", False):  # just logged in -> open the Play page
    st.session_state["slide"] = "Play"

user = current_user()
if st.session_state.get("uid") and not user:
    st.session_state.pop("uid", None)
SLIDES = BASE_SLIDES + (["Play"] if user else [])
if st.session_state["slide"] not in SLIDES:
    st.session_state["slide"] = SLIDES[0]
left = MAX_SQUADS - squad_count()

chips = '<span class="chip evt">INFERNO CUP 2026</span>'
if user:
    chips = f'<span class="chip cy usr">{html.escape(user["nick"])}</span>' + chips
slide_name = st.session_state["slide"]
chips += (f'<span class="slidetag"><i></i>{SLIDES.index(slide_name) + 1:02d} · '
          f'{html.escape(slide_name.upper())}</span>')
H(f"""
<div class="topbar">
  <div class="brand"><img src="data:image/png;base64,{ICON_B64}" alt="">
    <div><b>STRONIX</b><small>ESPORTS</small></div></div>
  <div class="chips">{chips}</div>
</div>""")

st.radio("Slides", SLIDES, key="slide", horizontal=True,
         label_visibility="collapsed",
         format_func=lambda s: s.upper())

current = st.session_state["slide"]
if current == "Home":
    slide_home(left)
elif current == "Tournament":
    slide_tournament()
elif current == "Custom":
    slide_custom()
elif current == "Entry Fees":
    slide_fees()
elif current == "Rules":
    slide_rules()
elif current == "Register":
    slide_register(user, left)
else:
    play.play_page(user, goto)

idx = SLIDES.index(current)
with st.container(key="navrow"):
    prev_col, dot_col, next_col = st.columns([1, 2, 1])
    prev_col.button("←  PREV", on_click=go, args=(-1,), disabled=idx == 0,
                    key="prev_slide")
    dots = "".join(f'<i class="{"on" if i == idx else ""}"></i>'
                   for i in range(len(SLIDES)))
    with dot_col:
        H(f'<div class="dots">{dots}</div>')
    next_col.button("NEXT  →", on_click=go, args=(1,),
                    disabled=idx == len(SLIDES) - 1, key="next_slide")

H('<div class="foot">© 2026 STRONIX ESPORTS · FREE FIRE TOURNAMENTS</div>')
