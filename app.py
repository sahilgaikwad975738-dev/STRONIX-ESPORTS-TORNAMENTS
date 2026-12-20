"""Stronix Esports - ONE FILE: Google login (first slide) + Play module + Home + Leaderboard.

Files needed:
    app.py                    (this file - nothing else is required)
    .streamlit/secrets.toml   (Google OAuth settings, see bottom of this file)

Install:  pip install "streamlit>=1.42" Authlib
Run:      streamlit run app.py

Optional environment variables:
    PAYTM_UPI=yourname@upi          (shown under the QR, default 9082244589@fam)
    OWNER_EMAIL=you@gmail.com       (YOU: the only owner, can add/remove other admins)
    ADMIN_PASSWORD=some-long-secret (needed to unlock the admin panel, for owner and admins)
  (On Streamlit Cloud put both lines in Secrets, at the top, outside [auth].)

>>> IMPORTANT: paste your payment QR text into QR_B64 below (search for "PASTE YOUR QR HERE").
    Or put a file called paytm_qr.png next to app.py and it will be used instead.
"""
import base64
import hashlib
import hmac
import html
import os
import re
import secrets
import sqlite3
import uuid
from contextlib import closing

import streamlit as st

st.set_page_config(page_title="Stronix Esports", page_icon="🎮", layout="wide")

BASE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE, "stronix.db")
QR_PATH = os.path.join(BASE, "paytm_qr.png")
PAYTM_UPI = os.environ.get("PAYTM_UPI", "9082244589@fam")


def cfg(name, default=""):
    """Read a setting from environment variables or Streamlit Secrets."""
    v = os.environ.get(name, "")
    if not v:
        try:
            v = str(st.secrets.get(name, ""))
        except Exception:
            v = ""
    return v or default


ADMIN_PASSWORD = cfg("ADMIN_PASSWORD")
OWNER_EMAIL = cfg("OWNER_EMAIL").strip().lower()

# =====================================================================
# PASTE YOUR QR HERE
# Open your old play.py, copy everything between the brackets of
#     QR_B64 = (  ...  )
# and replace the empty "" below with it. Keep the brackets.
# =====================================================================
try:                                   # reuse the QR from your old play.py if it is still here
    from play import QR_B64 as _OLD_QR
except Exception:
    _OLD_QR = ""
QR_B64 = _OLD_QR or (
    ""
)

POINTS_PER_KILL = 2
FREE_MATCH_POINTS = 150

# Official STRONIX daily schedule + featured event (from the website)
TOURNAMENTS = [
    {"title": "SQUAD LOBBY (03:30 PM)", "code": "#STX-SQ1", "mode": "Squad", "time": "03:30 PM IST", "entry": 40, "prize": 350, "slots": 12},
    {"title": "DUO LOBBY (05:30 PM)", "code": "#STX-DUO", "mode": "Duo", "time": "05:30 PM IST", "entry": 30, "prize": 400, "slots": 24},
    {"title": "SOLO LOBBY (08:30 PM)", "code": "#STX-SOL1", "mode": "Solo", "time": "08:30 PM IST", "entry": 20, "prize": 500, "slots": 48},
    {"title": "SQUAD LOBBY (09:30 PM)", "code": "#STX-SQ2", "mode": "Squad", "time": "09:30 PM IST", "entry": 49, "prize": 450, "slots": 12},
    {"title": "2ND SOLO LOBBY (10:30 PM)", "code": "#STX-SOL2", "mode": "Solo", "time": "10:30 PM IST", "entry": 20, "prize": 500, "slots": 48},
    {"title": "MEGA WINTER CHAMPIONSHIP", "code": "#20261225", "mode": "Squad", "time": "25-26 Dec 2026 · 10:45 AM - 10:30 PM IST", "entry": 49, "prize": 10000, "slots": 216},
]
# (name, entry fee per player in INR, short description) - used by the whole app
MODES = [(t["title"], t["entry"], f'{t["mode"]} · {t["time"]} · Prize ₹{t["prize"]}') for t in TOURNAMENTS]
TOURNEY = {t["title"]: t for t in TOURNAMENTS}

SQUADS = [
    ("STRONIX ALPHA", "Jaipur, RJ", 18, 7, 142, 284),
    ("MARWAR KINGS", "Jodhpur, RJ", 18, 5, 128, 249),
    ("VEYROX ESPORTS", "Udaipur, RJ", 16, 5, 119, 236),
    ("DESERT STORM", "Bikaner, RJ", 17, 4, 108, 215),
    ("APEX RAIDERS", "Kota, RJ", 15, 3, 99, 194),
]
MODE_FEE = {m[0]: m[1] for m in MODES}

SLIDES = ["Login", "Home", "Tournaments", "Leaderboard", "Wallet"]   # Login is the FIRST slide

BASE_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Chakra+Petch:wght@500;600;700&family=Inter:wght@400;500;600;700;800&display=swap');
:root{--or:#ff7a00;--am:#ffb703;--cy:#ffb703;--mut:#a1a1aa;--bg:#070709;--panel:#0d0d12;--line:rgba(255,145,0,.16);}
html,body,[data-testid="stAppViewContainer"],.stApp{background:#070709 !important;color:#f4f4f6;font-family:'Inter',sans-serif;}
.stApp:before{content:"";position:fixed;inset:0;pointer-events:none;z-index:0;
 background-image:linear-gradient(rgba(255,122,0,.045) 1px,transparent 1px),linear-gradient(90deg,rgba(255,122,0,.045) 1px,transparent 1px);background-size:40px 40px;}
[data-testid="stHeader"]{background:transparent;}
#MainMenu,footer{visibility:hidden;}
.block-container{max-width:1180px;padding-top:0 !important;position:relative;z-index:1;}
::-webkit-scrollbar{width:8px;height:8px}::-webkit-scrollbar-track{background:#0d0d12}::-webkit-scrollbar-thumb{background:#2d2d3b;border-radius:99px}::-webkit-scrollbar-thumb:hover{background:#ff7a00}

/* ticker */
@keyframes ticker{0%{transform:translateX(0)}100%{transform:translateX(-50%)}}
.ticker{background:linear-gradient(90deg,#c94600,#ff7a00,#ffb703);color:#000;font-weight:800;font-size:.72rem;letter-spacing:.08em;text-transform:uppercase;overflow:hidden;padding:7px 0;margin:0 -5rem 0;border-bottom:1px solid rgba(255,200,80,.4);}
.ticker .tk{display:flex;width:max-content;animation:ticker 28s linear infinite;}
.ticker .tk:hover{animation-play-state:paused;}
.ticker .tk span{padding-right:32px;white-space:nowrap;}

/* header */
.hdr{display:flex;align-items:center;justify-content:space-between;gap:14px;padding:12px 0;border-bottom:1px solid rgba(255,255,255,.1);}
.brand{display:flex;align-items:center;gap:12px;}
.brand svg{width:42px;height:42px;filter:drop-shadow(0 0 12px rgba(255,122,0,.55));}
.brand .nm{font-family:'Chakra Petch',sans-serif;font-weight:700;font-size:1.3rem;letter-spacing:.04em;color:#fff;line-height:1;}
.brand .nm em{font-style:normal;color:#ff7a00;}
.brand .sb{font-size:.62rem;letter-spacing:.2em;text-transform:uppercase;color:#a1a1aa;margin-top:5px;}
.rj{font-size:.6rem;font-weight:700;letter-spacing:.15em;padding:2px 6px;border-radius:5px;background:rgba(255,122,0,.15);color:#ffb703;border:1px solid rgba(255,122,0,.3);margin-left:8px;vertical-align:middle;}
.coinpill{display:inline-flex;align-items:center;gap:7px;padding:6px 12px;border-radius:99px;background:#1a1a24;border:1px solid rgba(255,122,0,.3);font-weight:700;font-size:.78rem;color:#ffb703;}
.coinpill i{width:17px;height:17px;border-radius:50%;background:linear-gradient(135deg,#fcd34d,#ea580c);color:#000;font-style:normal;font-weight:900;font-size:.62rem;display:flex;align-items:center;justify-content:center;}
.coinpill small{color:#a1a1aa;font-weight:500;}

/* nav tabs (radio) */
div[role="radiogroup"]{gap:4px !important;}
div[role="radiogroup"] label{background:transparent;border-radius:10px;padding:7px 14px;font-weight:600;color:#d4d4d8;}
div[role="radiogroup"] label:hover{background:rgba(255,255,255,.05);}
div[role="radiogroup"] label:has(input:checked){background:rgba(255,122,0,.12);color:#ffb703;}
div[role="radiogroup"] label > div:first-child{display:none;}

/* generic */
.slide{margin:10px 0 18px;}
.sec-title{font-family:'Chakra Petch',sans-serif;font-weight:700;font-size:2.1rem;letter-spacing:.04em;color:#fff;text-transform:uppercase;}
.sec-title em{font-style:normal;color:#ff7a00;}
.sec-sub{color:#a1a1aa;font-size:1.02rem;margin:4px 0 14px;}
.glass{background:linear-gradient(180deg,rgba(22,22,30,.88),rgba(13,13,18,.94));border:1px solid rgba(255,145,0,.16);border-radius:16px;padding:18px 20px;backdrop-filter:blur(12px);margin:10px 0;transition:border-color .2s;}
.glass:hover{border-color:rgba(255,145,0,.42);}
.notice{border-radius:14px;padding:14px 16px;margin:10px 0;font-size:1.02rem;}
.stat .k{font-size:.7rem;letter-spacing:.25em;color:#a1a1aa;text-transform:uppercase;}
.bar{height:10px;border-radius:99px;background:rgba(255,255,255,.1);overflow:hidden;margin-top:8px;}
.bar i{display:block;height:100%;background:linear-gradient(90deg,#ffb703,#ff5a00);}
.lb{width:100%;border-collapse:collapse;}
.lb td,.lb th{padding:10px 8px;border-bottom:1px solid rgba(255,255,255,.08);text-align:left;}
.lb th{color:#a1a1aa;font-size:.7rem;letter-spacing:.25em;text-transform:uppercase;}
.stButton>button[kind="primary"],.stFormSubmitButton>button[kind="primary"]{background:linear-gradient(135deg,#ff9900,#ff5e00);color:#09090b;border:0;font-family:'Chakra Petch',sans-serif;font-weight:700;letter-spacing:.08em;text-transform:uppercase;border-radius:10px;box-shadow:0 6px 24px rgba(255,106,0,.35);}
.stButton>button[kind="primary"]:hover{filter:brightness(1.06);transform:translateY(-2px);}
.stButton>button{border-radius:10px;font-family:'Chakra Petch',sans-serif;font-weight:700;letter-spacing:.06em;}
.stButton>button:not([kind="primary"]),.stButton>button:not([kind="primary"]) p{color:#09090b !important;font-weight:700;}

/* hero */
@keyframes glowPulse{0%,100%{box-shadow:0 0 22px rgba(255,122,0,.28)}50%{box-shadow:0 0 38px rgba(255,183,3,.5)}}
.hero{position:relative;overflow:hidden;border:1px solid rgba(255,145,0,.2);border-radius:20px;padding:44px 28px;margin:18px 0;
 background:radial-gradient(700px 300px at 85% 0%,rgba(255,122,0,.28),transparent 60%),radial-gradient(600px 300px at 0% 100%,rgba(201,70,0,.25),transparent 60%),linear-gradient(180deg,#13131a,#0d0d12);animation:glowPulse 3.5s ease-in-out infinite;}
.hero .tag{display:inline-block;font-size:.68rem;font-weight:800;letter-spacing:.2em;text-transform:uppercase;padding:5px 12px;border-radius:99px;background:rgba(255,122,0,.15);color:#ffb703;border:1px solid rgba(255,122,0,.35);}
.hero h1{font-family:'Chakra Petch',sans-serif;font-weight:700;font-size:clamp(2rem,5vw,3.6rem);line-height:1.05;margin:14px 0 10px;color:#fff;}
.hero h1 em{font-style:normal;background:linear-gradient(90deg,#ffb703,#ff5e00);-webkit-background-clip:text;background-clip:text;color:transparent;}
.hero p{color:#cbd0dc;font-size:1.1rem;max-width:640px;}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin-top:22px;}
.stbox{background:rgba(255,255,255,.04);border:1px solid rgba(255,145,0,.18);border-radius:14px;padding:12px 14px;}
.stbox b{display:block;font-family:'Chakra Petch',sans-serif;font-size:1.6rem;color:#ffb703;}
.stbox span{font-size:.7rem;letter-spacing:.18em;text-transform:uppercase;color:#a1a1aa;}
.mgrid{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:14px;}
.mcard{background:linear-gradient(180deg,rgba(22,22,30,.88),rgba(13,13,18,.94));border:1px solid rgba(255,145,0,.18);border-radius:16px;padding:16px;transition:all .2s;}
.mcard:hover{border-color:rgba(255,145,0,.5);transform:translateY(-3px);}
.mcard .n{font-family:'Chakra Petch',sans-serif;font-weight:700;color:#fff;font-size:1.1rem;}
.mcard .f{font-family:'Chakra Petch',sans-serif;font-weight:700;font-size:1.9rem;color:#ffb703;}
.mcard .d{color:#a1a1aa;font-size:.92rem;}
button[data-baseweb="tab"] p{color:#d4d4d8 !important;font-weight:700;letter-spacing:.08em;}
button[data-baseweb="tab"][aria-selected="true"] p{color:#ffb703 !important;}
.pill{display:inline-block;padding:3px 10px;border-radius:99px;font-size:.72rem;font-weight:800;letter-spacing:.08em;}
.pill.paid{background:rgba(45,255,154,.14);color:#2dff9a;border:1px solid rgba(45,255,154,.5);}
.pill.wait{background:rgba(255,176,0,.12);color:#ffcf6b;border:1px solid rgba(255,176,0,.5);}
.login-wrap{max-width:520px;margin:20px auto 0;text-align:center;}
.gnote{color:#a1a1aa;font-size:.9rem;margin-top:8px;text-align:center;}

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
.stp.now{border-color:#ff7a00;color:#fff;box-shadow:0 0 18px rgba(255,122,0,.35);}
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


def goto(name):
    """Button callback: switch slide (play code sends people to 'Register' = Login)."""
    st.session_state["slide"] = {"Register": "Login", "Play": "Tournaments"}.get(name, name)


# =====================================================================
# DATABASE
# =====================================================================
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
            password_hash TEXT,
            created TEXT DEFAULT CURRENT_TIMESTAMP);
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
        CREATE TABLE IF NOT EXISTS admins(
            email TEXT PRIMARY KEY);
        """)
        cols = [r["name"] for r in c.execute("PRAGMA table_info(users)").fetchall()]
        if "password_hash" not in cols:          # old database -> add the new column
            c.execute("ALTER TABLE users ADD COLUMN password_hash TEXT")
        wcols = [r["name"] for r in c.execute("PRAGMA table_info(wallet)").fetchall()]
        if "kills" not in wcols:
            c.execute("ALTER TABLE wallet ADD COLUMN kills INTEGER NOT NULL DEFAULT 0")
        c.commit()
    return True


# =====================================================================
# GOOGLE LOGIN
# =====================================================================
def get_or_create_user(email, name):
    email = email.strip().lower()
    nick = (name or email.split("@")[0]).strip()[:24] or "Player"
    with closing(connect()) as c:
        row = c.execute("SELECT id,email,nick FROM users WHERE email=?", (email,)).fetchone()
        if row:
            return dict(row)
        try:
            c.execute("INSERT INTO users(email,nick) VALUES(?,?)", (email, nick))
            c.commit()
        except sqlite3.IntegrityError:
            pass
        row = c.execute("SELECT id,email,nick FROM users WHERE email=?", (email,)).fetchone()
        return dict(row)


AUTH_KEYS = ("redirect_uri", "cookie_secret", "client_id", "client_secret", "server_metadata_url")


def auth_problems():
    """Return a list of reasons why Google login cannot work yet (empty list = ready)."""
    problems = []
    try:
        major, minor = (int(x) for x in st.__version__.split(".")[:2])
        if (major, minor) < (1, 42):
            problems.append(f"Streamlit {st.__version__} is too old. Use `streamlit>=1.42` in requirements.txt.")
    except Exception:
        pass
    try:
        import authlib  # noqa: F401
    except ImportError:
        problems.append("`Authlib` is not installed. Add `Authlib` to requirements.txt.")
    try:
        auth = st.secrets["auth"]
    except Exception:
        problems.append("The `[auth]` section is missing in Secrets "
                        "(Streamlit Cloud: Manage app > Settings > Secrets).")
        return problems
    for k in AUTH_KEYS:
        try:
            v = str(auth[k]).strip()
        except Exception:
            v = ""
        if not v or "xxxx" in v.lower() or "your-app" in v.lower() or "put-a-long" in v.lower():
            problems.append(f"`{k}` is missing or still a placeholder in `[auth]`.")
    return problems


def guest_allowed():
    """Guest (testing) login is shown only while Google login is not ready,
    or when GUEST_LOGIN=1 is set in Secrets / environment."""
    flag = os.environ.get("GUEST_LOGIN", "")
    try:
        flag = flag or str(st.secrets.get("GUEST_LOGIN", ""))
    except Exception:
        pass
    return flag == "1"


def current_user():
    """Return {'id','email','nick'} for a Google user (or a testing guest), else None."""
    u = getattr(st, "user", None)
    if u and getattr(u, "is_logged_in", False):
        email = getattr(u, "email", "") or ""
        if email:
            cached = st.session_state.get("google_user")
            if not cached or cached.get("email") != email.strip().lower():
                st.session_state["google_user"] = get_or_create_user(
                    email, getattr(u, "name", "") or "")
            return st.session_state["google_user"]
    st.session_state.pop("google_user", None)
    return st.session_state.get("pw_user") or st.session_state.get("guest_user")


def do_google_login():
    try:
        st.login()      # one provider in [auth] -> goes straight to Google
    except Exception as e:
        st.error("Google login failed to start.")
        st.code(f"{type(e).__name__}: {e}")


def do_logout():
    was_google = "google_user" in st.session_state
    st.session_state.pop("google_user", None)
    st.session_state.pop("guest_user", None)
    st.session_state.pop("pw_user", None)
    st.session_state.pop("is_admin", None)
    if was_google:
        st.logout()


def guest_login(nick):
    nick = (nick or "").strip()[:24]
    if len(nick) < 2:
        return "Enter a name (at least 2 letters)."
    email = f"guest-{uuid.uuid4().hex[:10]}@guest.local"
    st.session_state["guest_user"] = get_or_create_user(email, nick)
    return None


def guest_cb():
    """Button callback (runs before widgets are drawn, so it may change the slide)."""
    err = guest_login(st.session_state.get("guest_nick", ""))
    st.session_state["guest_err"] = err or ""
    if not err:
        goto("Play")


# ---------- email + password accounts ----------
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def hash_password(pw, salt=None):
    salt = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), 200_000)
    return f"{salt}${dk.hex()}"


def check_password(pw, stored):
    try:
        salt, _ = stored.split("$", 1)
    except (ValueError, AttributeError):
        return False
    return hmac.compare_digest(hash_password(pw, salt), stored)


def register_user(nick, email, pw, pw2):
    nick = (nick or "").strip()[:24]
    email = (email or "").strip().lower()
    if len(nick) < 2:
        return "Enter a gamer name (at least 2 letters).", None
    if not EMAIL_RE.match(email):
        return "Enter a valid email address.", None
    if len(pw or "") < 6:
        return "Password must be at least 6 characters.", None
    if pw != pw2:
        return "Passwords do not match.", None
    with closing(connect()) as c:
        row = c.execute("SELECT id,password_hash FROM users WHERE email=?", (email,)).fetchone()
        if row:
            if row["password_hash"]:
                return "This email is already registered. Please login.", None
            return "This email was used with Google login. Use Continue with Google.", None
        c.execute("INSERT INTO users(email,nick,password_hash) VALUES(?,?,?)",
                  (email, nick, hash_password(pw)))
        c.commit()
        row = c.execute("SELECT id,email,nick FROM users WHERE email=?", (email,)).fetchone()
    return None, dict(row)


def password_login(email, pw):
    email = (email or "").strip().lower()
    with closing(connect()) as c:
        row = c.execute("SELECT id,email,nick,password_hash FROM users WHERE email=?",
                        (email,)).fetchone()
    if not row or not row["password_hash"] or not check_password(pw or "", row["password_hash"]):
        return "Wrong email or password.", None
    return None, {"id": row["id"], "email": row["email"], "nick": row["nick"]}


def login_cb():
    err, u = password_login(st.session_state.get("li_email", ""), st.session_state.get("li_pw", ""))
    st.session_state["li_err"] = err or ""
    if u:
        st.session_state["pw_user"] = u
        st.session_state["li_pw"] = ""
        goto("Play")


def register_cb():
    err, u = register_user(st.session_state.get("rg_nick", ""), st.session_state.get("rg_email", ""),
                           st.session_state.get("rg_pw", ""), st.session_state.get("rg_pw2", ""))
    st.session_state["rg_err"] = err or ""
    if u:
        st.session_state["pw_user"] = u
        st.session_state["rg_pw"] = ""
        st.session_state["rg_pw2"] = ""
        goto("Play")


def slide_login(user):
    if user:
        _h(f"""
        <div class="login-wrap">
          <div class="login-logo">STRO<em>NIX</em></div>
          <div class="sec-sub">Welcome back, <b style="color:#fff">{html.escape(user['nick'])}</b>
          {'<span class="rj">GUEST</span>' if user['email'].endswith('@guest.local') else ''}</div>
        </div>""")
        _, mid, _ = st.columns([1, 2, 1])
        with mid:
            st.button("PLAY NOW  →", type="primary", key="login_play",
                      on_click=goto, args=("Play",), use_container_width=True)
            st.button("LOG OUT", key="login_out", on_click=do_logout,
                      use_container_width=True)
        return

    problems = auth_problems()
    _h("""
    <div class="login-wrap">
      <div class="login-logo">STRO<em>NIX</em></div>
      <div class="sec-title">LOG <em>IN</em></div>
      <div class="sec-sub">Sign in to join matches and collect points.</div>
    </div>""")
    _, mid, _ = st.columns([1, 2, 1])
    with mid:
        if st.button("Continue with Google", type="primary", key="google_login",
                     icon=":material/login:", use_container_width=True):
            if problems:
                st.warning("Google login is not set up yet. Please use guest login below.")
            else:
                do_google_login()
        if not problems:
            _h('<div class="gnote">You will be taken to Google to choose your account.</div>')

        # Email + password login / register
        _h('<div class="gnote" style="margin-top:14px">— or use email &amp; password —</div>')
        tab_in, tab_reg = st.tabs(["LOGIN", "REGISTER"])
        with tab_in:
            st.text_input("Email", key="li_email", placeholder="Your email (e.g. name@gmail.com)",
                          label_visibility="collapsed")
            st.text_input("Password", key="li_pw", type="password", placeholder="Your password",
                          label_visibility="collapsed")
            st.button("LOGIN", key="li_btn", type="primary", use_container_width=True,
                      on_click=login_cb)
            if st.session_state.get("li_err"):
                st.error(st.session_state["li_err"])
        with tab_reg:
            st.text_input("Gamer name", key="rg_nick", placeholder="Your gamer name",
                          label_visibility="collapsed")
            st.text_input("Email", key="rg_email", placeholder="Your email (e.g. name@gmail.com)",
                          label_visibility="collapsed")
            st.text_input("Password", key="rg_pw", type="password",
                          placeholder="Create password (min 6 characters)",
                          label_visibility="collapsed")
            st.text_input("Confirm password", key="rg_pw2", type="password",
                          placeholder="Confirm password", label_visibility="collapsed")
            st.button("REGISTER", key="rg_btn", type="primary", use_container_width=True,
                      on_click=register_cb)
            if st.session_state.get("rg_err"):
                st.error(st.session_state["rg_err"])

        # Testing-only guest login: shown while Google is not ready, or if GUEST_LOGIN=1
        if problems or guest_allowed():
            _h('<div class="gnote" style="margin-top:14px">'
               + ('— or play as guest —' if not problems else 'Type your gamer name and press the button')
               + '</div>')
            nick = st.text_input("Guest name", key="guest_nick", placeholder="Your gamer name",
                                 label_visibility="collapsed")
            st.button("PLAY AS GUEST", key="guest_btn", type="primary",
                      use_container_width=True, on_click=guest_cb)
            if st.session_state.get("guest_err"):
                st.error(st.session_state["guest_err"])
            st.caption("Guest accounts are for testing. Data is lost when you log out or refresh.")


# =====================================================================
# PLAY: data
# =====================================================================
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


def slots_taken(mode):
    with closing(connect()) as c:
        r = c.execute("SELECT COUNT(*) n FROM entries WHERE mode=? AND status IN ('pending','approved')",
                      (mode,)).fetchone()
    return r["n"] if r else 0


def submit_payment(uid, mode, utr):
    utr = utr.strip()
    if mode not in MODE_FEE:
        return "Pick a valid match."
    if not re.fullmatch(r"\d{12}", utr):
        return "Transaction ID (UTR) must be exactly 12 digits."
    if active_entry(uid, mode):
        return "You already have an entry for this match."
    if slots_taken(mode) >= TOURNEY[mode]["slots"]:
        return "This lobby is full."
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
        kills = int(kills)
        pts = kills * POINTS_PER_KILL
        c.execute("INSERT INTO wallet(user_id,points,kills) VALUES(?,?,?) "
                  "ON CONFLICT(user_id) DO UPDATE SET points=points+?, kills=kills+?",
                  (u["id"], pts, kills, pts, kills))
        c.commit()
    return None, f"{u['nick']} got +{kills} kills (+{pts} points)."


def is_admin_user(user):
    """True for the owner (OWNER_EMAIL) and for emails the owner added as admins."""
    if not user:
        return False
    email = user["email"].strip().lower()
    if email.endswith("@guest.local"):
        return False
    if OWNER_EMAIL and email == OWNER_EMAIL:
        return True
    with closing(connect()) as c:
        return c.execute("SELECT 1 FROM admins WHERE email=?", (email,)).fetchone() is not None


def is_owner(user):
    return bool(user and OWNER_EMAIL and user["email"].strip().lower() == OWNER_EMAIL)


def list_admins():
    with closing(connect()) as c:
        return [r["email"] for r in c.execute("SELECT email FROM admins ORDER BY email").fetchall()]


def add_admin(email):
    email = (email or "").strip().lower()
    if not EMAIL_RE.match(email):
        return "Enter a valid email address."
    if email == OWNER_EMAIL:
        return "That is already the owner."
    with closing(connect()) as c:
        c.execute("INSERT OR IGNORE INTO admins(email) VALUES(?)", (email,))
        c.commit()
    return None


def remove_admin(email):
    with closing(connect()) as c:
        c.execute("DELETE FROM admins WHERE email=?", (email,))
        c.commit()


# =====================================================================
# PLAY: UI
# =====================================================================
def _qr_html():
    """Use paytm_qr.png if present, otherwise the QR pasted in QR_B64."""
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


def _admin_panel(user):
    if not is_admin_user(user):          # normal players never see this panel
        return
    with st.expander("ADMIN PANEL"):
        if not ADMIN_PASSWORD:
            st.info("Set ADMIN_PASSWORD in Secrets to unlock this panel.")
            return
        me = user["email"].strip().lower()
        if st.session_state.get("is_admin") != me:
            pw = st.text_input("Admin password", type="password", key="adm_pw")
            if st.button("UNLOCK", key="adm_unlock"):
                if hmac.compare_digest(pw.encode(), ADMIN_PASSWORD.encode()):
                    st.session_state["is_admin"] = me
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

        st.markdown(f"**Add kills** for players of the match selected above ({POINTS_PER_KILL} points per kill). "
                    "They appear on the Leaderboard.")
        with closing(connect()) as c:
            plist = c.execute(
                "SELECT DISTINCT u.email, u.nick FROM entries e JOIN users u ON u.id=e.user_id "
                "WHERE e.mode=? AND e.status IN ('approved','done') ORDER BY u.nick",
                (rm,)).fetchall()
        if not plist:
            st.caption("No approved players in this match yet.")
        else:
            label = {p["email"]: f"{p['nick']} · {p['email']}" for p in plist}
            who = st.selectbox("Player", list(label.keys()), key=f"adm_who_{rm}",
                               format_func=lambda e: label[e])
            kills = st.number_input("Kills", min_value=0, step=1, key=f"adm_kills_{rm}")
            if st.button("ADD KILLS", key="adm_pts"):
                err, ok = award_kills(who, kills)
                st.error(err) if err else st.success(ok)

        if is_owner(user):
            st.markdown("**Admins** (only you, the owner, can add or remove admins)")
            adm = list_admins()
            if not adm:
                st.caption("No extra admins yet.")
            for e in adm:
                a, b = st.columns([4, 1])
                a.write(e)
                if b.button("REMOVE", key=f"rmadm_{e}"):
                    remove_admin(e)
                    st.rerun()
            new = st.text_input("Give admin access to this email", key="adm_new",
                                placeholder="friend@gmail.com")
            if st.button("ADD ADMIN", key="adm_add"):
                err = add_admin(new)
                if err:
                    st.error(err)
                else:
                    st.success("Admin added. They must also know the admin password.")
                    st.rerun()

        if st.button("LOCK ADMIN", key="adm_lock"):
            st.session_state.pop("is_admin", None)
            st.rerun()


def slide_play(user):
    if not user:
        _h("""
        <div class="slide">
          <div class="sec-title">PLAY <em>NOW</em></div>
          <div class="sec-sub">Log in first to pick a match and pay the entry fee.</div>
        </div>""")
        st.button("GO TO LOGIN  →", type="primary", on_click=goto,
                  args=("Login",), key="play_login")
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


def match_players(mode):
    """Players who joined this match: paid (approved) or waiting for admin check (pending)."""
    with closing(connect()) as c:
        return c.execute(
            "SELECT u.nick, e.status, e.free FROM entries e JOIN users u ON u.id=e.user_id "
            "WHERE e.mode=? AND e.status IN ('pending','approved') ORDER BY e.id",
            (mode,)).fetchall()


def players_joined(mode):
    rows = match_players(mode)
    total = TOURNEY[mode]["slots"]
    paid = sum(1 for r in rows if r["status"] == "approved")
    if not rows:
        body = '<div class="sec-sub" style="margin:8px 0 0">No players yet. Be the first to join!</div>'
    else:
        trs = ""
        for i, r in enumerate(rows, 1):
            if r["status"] == "approved":
                badge = '<span class="pill paid">✓ FREE ENTRY</span>' if r["free"] else '<span class="pill paid">✓ PAID</span>'
            else:
                badge = '<span class="pill wait">⏳ PAYMENT CHECKING</span>'
            trs += f"<tr><td>{i}</td><td><b>{html.escape(r['nick'])}</b></td><td>{badge}</td></tr>"
        body = (f'<table class="lb"><tr><th>#</th><th>Player</th><th>Status</th></tr>{trs}</table>')
    _h(f"""
    <div class="glass">
      <div class="stat"><div class="k">Players joined · {html.escape(mode)}</div></div>
      <div class="sec-sub" style="margin:6px 0 4px">{paid} paid · {len(rows)}/{total} slots filled</div>
      {body}
    </div>""")


def play_page(user):
    slide_play(user)
    players_joined(st.session_state.get("play_mode", MODES[0][0]))
    _admin_panel(user)


# =====================================================================
# HEADER (ticker + brand + coins)
# =====================================================================
LOGO_SVG = (
    '<svg viewBox="0 0 100 100" xmlns="http://www.w3.org/2000/svg"><defs>'
    '<linearGradient id="hg" x1="0%" y1="0%" x2="100%" y2="100%">'
    '<stop offset="0%" stop-color="#ffcc00"/><stop offset="50%" stop-color="#ff7a00"/>'
    '<stop offset="100%" stop-color="#d94800"/></linearGradient></defs>'
    '<polygon points="50,4 92,27 92,73 50,96 8,73 8,27" fill="url(#hg)" stroke="#111114" stroke-width="4"/>'
    '<polygon points="50,12 85,31 85,69 50,88 15,69 15,31" fill="none" stroke="#111114" stroke-width="3.2"/>'
    '<text x="50" y="68" text-anchor="middle" font-family="Chakra Petch,Impact,sans-serif" '
    'font-weight="900" font-size="56" fill="#0d0d10" letter-spacing="-2">S</text></svg>'
)

TICKER_ITEMS = (
    "<span>● MEGA WINTER CHAMPIONSHIP • 216 SQUADS • PRIZE POOL UP TO ₹10,000 • STAGE 1 ENTRY ₹49!</span>"
    "<span>•</span>"
    "<span>STRONIX ESPORTS | RAJASTHAN • DAILY FREE FIRE SCRIMS AT 7:00 PM &amp; 10:30 PM IST</span>"
    "<span>•</span>"
    "<span>INSTANT UPI PAYOUTS • 100% FAIR PLAY &amp; ANTI-CHEAT</span>"
    "<span>•</span>"
)


def render_header(user):
    pts = get_points(user["id"]) if user else 0
    _h(f"""
    <div class="ticker"><div class="tk">{TICKER_ITEMS}{TICKER_ITEMS}</div></div>
    <div class="hdr">
      <div class="brand">{LOGO_SVG}
        <div>
          <div class="nm">STRONIX <em>ESPORTS</em><span class="rj">RJ</span></div>
          <div class="sb">Rajasthan Gaming Arena</div>
        </div>
      </div>
      <div class="coinpill"><i>S</i>{pts}<small>Coins</small></div>
    </div>""")


def get_history(uid):
    with closing(connect()) as c:
        return c.execute(
            "SELECT mode,fee,status,free,created FROM entries WHERE user_id=? "
            "ORDER BY id DESC LIMIT 15", (uid,)).fetchall()


def slide_wallet(user):
    if not user:
        _h("""
        <div class="slide"><div class="sec-title">MY <em>WALLET</em></div>
        <div class="sec-sub">Log in to see your coins and match history.</div></div>""")
        st.button("LOG IN  →", type="primary", on_click=goto, args=("Login",), key="wal_login")
        return
    pts = get_points(user["id"])
    pct = int(min(pts, FREE_MATCH_POINTS) / FREE_MATCH_POINTS * 100)
    _h(f"""
    <div class="slide"><div class="sec-title">MY <em>WALLET</em></div>
    <div class="sec-sub">Earn {POINTS_PER_KILL} coins per kill. {FREE_MATCH_POINTS} coins = 1 free match.</div>
    <div class="glass ptcard"><div class="stat"><div class="k">Your coins</div></div>
    <div class="big">{pts} <span style="font-size:1rem;color:#a1a1aa">/ {FREE_MATCH_POINTS}</span></div>
    <div class="bar"><i style="width:{pct}%"></i></div></div></div>""")
    rows = get_history(user["id"])
    if not rows:
        _h('<div class="glass">No matches yet. Join one from Tournaments.</div>')
        return
    body = "".join(
        f"<tr><td>{html.escape(r['mode'])}</td><td>{'FREE' if r['free'] else '₹' + str(r['fee'])}</td>"
        f"<td>{html.escape(r['status'].upper())}</td><td>{html.escape(str(r['created'])[:16])}</td></tr>"
        for r in rows)
    _h(f'<div class="glass"><table class="lb"><tr><th>Match</th><th>Fee</th><th>Status</th>'
       f'<th>Date</th></tr>{body}</table></div>')


# =====================================================================
# HOME + LEADERBOARD
# =====================================================================
def slide_home(user):
    cards = ""
    for t in TOURNAMENTS:
        left = max(t["slots"] - slots_taken(t["title"]), 0)
        cards += (
            f'<div class="mcard"><div class="d" style="font-size:.7rem;letter-spacing:.15em">'
            f'{html.escape(t["code"])} · {html.escape(t["mode"].upper())}</div>'
            f'<div class="n">{html.escape(t["title"])}</div>'
            f'<div class="f">₹{t["entry"]}</div>'
            f'<div class="d">{html.escape(t["time"])}<br>Prize pool ₹{t["prize"]} · {left}/{t["slots"]} slots left</div></div>')
    _h(f"""
    <div class="hero">
      <span class="tag">● Live · Free Fire Tournaments</span>
      <h1>RAJASTHAN'S PREMIER <em>FREE FIRE</em> TOURNAMENT ARENA</h1>
      <p>Pay a small entry fee, get your custom room, win coins and play free matches.
         Daily scrims at 7:00 PM &amp; 10:30 PM IST with instant UPI payouts.</p>
      <div class="stats">
        <div class="stbox"><b>216</b><span>Squads</span></div>
        <div class="stbox"><b>₹10,000</b><span>Prize pool</span></div>
        <div class="stbox"><b>₹20+</b><span>Entry from</span></div>
        <div class="stbox"><b>100%</b><span>Fair play</span></div>
      </div>
    </div>""")
    if user:
        st.button("JOIN A MATCH  →", type="primary", on_click=goto, args=("Tournaments",),
                  key="home_play")
    else:
        st.button("SIGN IN TO PLAY  →", type="primary", on_click=goto, args=("Login",),
                  key="home_login")
    _h(f'<div class="slide"><div class="sec-title">CHOOSE YOUR <em>MATCH</em></div></div>'
       f'<div class="mgrid">{cards}</div>')
    _h(f"""
    <div class="glass">
      <div class="stat"><div class="k">How it works</div></div>
      <ol style="color:#cbd3e4;font-size:1.05rem;padding-left:20px;margin:8px 0 0">
        <li>Sign in with your Google account.</li>
        <li>Pick a match and pay the entry fee by UPI.</li>
        <li>Submit your UTR. After verification, the Room ID and password unlock.</li>
        <li>Earn {POINTS_PER_KILL} coins per kill. {FREE_MATCH_POINTS} coins = 1 free match.</li>
      </ol>
    </div>""")


def slide_leaderboard():
    _h("""
    <div class="slide">
      <div class="sec-title">TOP <em>SQUADS</em></div>
      <div class="sec-sub">Season standings across Rajasthan.</div>
    </div>""")
    body = "".join(
        f"<tr><td>{i}</td><td><b>{html.escape(n)}</b></td><td>{html.escape(r)}</td><td>{m}</td>"
        f"<td>{b}</td><td>{k}</td><td style='color:#ffb703;font-weight:700'>{p}</td></tr>"
        for i, (n, r, m, b, k, p) in enumerate(SQUADS, 1))
    _h(f'<div class="glass"><table class="lb"><tr><th>#</th><th>Squad</th><th>Region</th>'
       f'<th>Matches</th><th>Booyahs</th><th>Kills</th><th>Points</th></tr>{body}</table></div>')

    _h('<div class="slide"><div class="sec-title">TOP <em>PLAYERS</em></div>'
       '<div class="sec-sub">Players who joined a match, ranked by kills.</div></div>')
    with closing(connect()) as c:
        rows = c.execute(
            "SELECT u.nick, COUNT(e.id) AS matches, COALESCE(w.kills,0) AS kills, "
            "COALESCE(w.points,0) AS points "
            "FROM users u JOIN entries e ON e.user_id=u.id AND e.status IN ('approved','done') "
            "LEFT JOIN wallet w ON w.user_id=u.id "
            "GROUP BY u.id ORDER BY kills DESC, points DESC, matches DESC LIMIT 20").fetchall()
    if not rows:
        _h('<div class="glass">No players yet. Players appear here after their payment is approved.</div>')
        return
    body = "".join(
        f"<tr><td>{i}</td><td><b>{html.escape(r['nick'])}</b></td><td>{r['matches']}</td>"
        f"<td>{r['kills']}</td><td style='color:#ffb703;font-weight:700'>{r['points']}</td></tr>"
        for i, r in enumerate(rows, 1))
    _h(f'<div class="glass"><table class="lb"><tr><th>#</th><th>Player</th><th>Matches</th>'
       f'<th>Kills</th><th>Coins</th></tr>{body}</table></div>')


# =====================================================================
# MAIN
# =====================================================================
def main():
    st.markdown(BASE_CSS, unsafe_allow_html=True)
    init_db()
    user = current_user()

    if "slide" not in st.session_state:
        st.session_state["slide"] = "Login"          # first slide

    render_header(user)
    nav, act = st.columns([5, 1])
    with nav:
        st.radio("Menu", SLIDES, key="slide", horizontal=True, label_visibility="collapsed")
    with act:
        if user:
            st.button("LOG OUT", key="top_out", on_click=do_logout, use_container_width=True)
        else:
            st.button("SIGN IN", key="top_in", type="primary", on_click=goto,
                      args=("Login",), use_container_width=True)
    slide = st.session_state["slide"]

    if slide == "Login":
        slide_login(user)
    elif slide == "Home":
        slide_home(user)
    elif slide == "Tournaments":
        play_page(user)
    elif slide == "Leaderboard":
        slide_leaderboard()
    elif slide == "Wallet":
        slide_wallet(user)


main()

# =====================================================================
# .streamlit/secrets.toml  (create this file next to app.py)
# =====================================================================
# [auth]
# redirect_uri = "http://localhost:8501/oauth2callback"   # live: https://yourdomain/oauth2callback
# cookie_secret = "put-a-long-random-string-here"
# client_id = "xxxx.apps.googleusercontent.com"
# client_secret = "xxxx"
# server_metadata_url = "https://accounts.google.com/.well-known/openid-configuration"
