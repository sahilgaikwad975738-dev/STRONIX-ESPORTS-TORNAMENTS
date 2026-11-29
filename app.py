"""Stronix Esports - Inferno Cup tournament site (Streamlit + SQLite).

Run locally:
    pip install -r requirements.txt
    streamlit run app.py
"""
import hashlib
import hmac
import os
import re
import secrets
import sqlite3
from contextlib import closing
from datetime import datetime, timezone, timedelta

import streamlit as st

BASE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE, "stronix.db")

MAX_SQUADS = 48
IST = timezone(timedelta(hours=5, minutes=30))
START = datetime(2026, 12, 20, 18, 0, tzinfo=IST)

PRIZES = [("₹50,000", "1st place"), ("₹25,000", "2nd place"),
          ("₹10,000", "3rd place"), ("₹5,000", "Most kills")]
SCHEDULE = [("Qualifiers", "20 Dec 2026", "Bermuda", "6:00 PM"),
            ("Semi-finals", "21 Dec 2026", "Purgatory", "6:00 PM"),
            ("Grand final", "22 Dec 2026", "Kalahari", "7:00 PM")]
LEADERBOARD = [(1, "Desi Dragons", 74, 188), (2, "Mumbai Mavericks", 69, 171),
               (3, "Headshot Hustlers", 61, 160), (4, "Zone Runners", 52, 144)]
RULES = [
    "Squads have 4 players plus 1 optional substitute.",
    "Every player joins on their own account. Account sharing means disqualification.",
    "Hacks, emulator macros and teaming with other squads are banned.",
    "Join the custom room 10 minutes before the match. Late squads lose the match.",
    "Points: 1 per kill, plus placement points (Booyah = 12). Admin decisions are final.",
]

st.set_page_config(page_title="Stronix Esports - Inferno Cup",
                   page_icon="🔥", layout="centered")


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


# ---------- helpers ----------
def hash_pw(pw: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), 200_000)
    return f"{salt}${digest.hex()}"


def check_pw(pw: str, stored: str) -> bool:
    try:
        salt, digest = stored.split("$", 1)
    except ValueError:
        return False
    test = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), 200_000)
    return hmac.compare_digest(test.hex(), digest)


def esc(text: str) -> str:
    """Escape markdown characters in user-supplied text."""
    return re.sub(r"([\\`*_{}\[\]()#+\-.!|<>~$])", r"\\\1", text)


def squad_count() -> int:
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
        return None
    except sqlite3.IntegrityError:
        return "That email already has an account. Log in instead."


def do_login(email, pw):
    email = email.strip().lower()
    with closing(connect()) as c:
        row = c.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
    if row and check_pw(pw, row["pw"]):
        st.session_state["uid"] = row["id"]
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
            c.execute("BEGIN IMMEDIATE")  # lock so the 48-slot limit can't be beaten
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


# ---------- UI pieces ----------
def _countdown_body():
    left = START - datetime.now(IST)
    if left.total_seconds() <= 0:
        st.success("The Inferno Cup is live!")
        return
    h, rem = divmod(left.seconds, 3600)
    m, s = divmod(rem, 60)
    cols = st.columns(4)
    for col, (val, label) in zip(cols, [(left.days, "Days"), (h, "Hours"),
                                        (m, "Minutes"), (s, "Seconds")]):
        col.metric(label, f"{val:02d}")


if hasattr(st, "fragment"):
    countdown = st.fragment(run_every=1)(_countdown_body)
else:
    countdown = _countdown_body


def home_tab():
    st.subheader("Starts in")
    countdown()

    st.subheader("Prize pool")
    cols = st.columns(len(PRIZES))
    for col, (amount, label) in zip(cols, PRIZES):
        col.metric(label, amount)

    st.subheader("Schedule")
    st.dataframe(
        [{"Round": a, "Date": b, "Map": c, "Time (IST)": d}
         for a, b, c, d in SCHEDULE],
        hide_index=True, use_container_width=True)

    st.subheader("Leaderboard")
    st.dataframe(
        [{"Rank": r, "Squad": n, "Points": p, "Kills": k}
         for r, n, p, k in LEADERBOARD],
        hide_index=True, use_container_width=True)


def rules_tab():
    st.subheader("Rules")
    for i, rule in enumerate(RULES, 1):
        st.markdown(f"**{i}.** {rule}")


def auth_box():
    st.info("Create an account or log in to register your squad.")
    t_signup, t_login = st.tabs(["Sign up", "Log in"])
    with t_signup:
        with st.form("signup_form"):
            nick = st.text_input("In-game name", max_chars=32)
            email = st.text_input("Email")
            pw = st.text_input("Password (min 6 characters)", type="password")
            if st.form_submit_button("Create account"):
                err = do_signup(nick, email, pw)
                if err:
                    st.error(err)
                else:
                    st.rerun()
    with t_login:
        with st.form("login_form"):
            email = st.text_input("Email", key="login_email")
            pw = st.text_input("Password", type="password", key="login_pw")
            if st.form_submit_button("Log in"):
                err = do_login(email, pw)
                if err:
                    st.error(err)
                else:
                    st.rerun()


def register_tab():
    left = MAX_SQUADS - squad_count()
    st.subheader("Squad registration")
    st.progress(min(1.0, (MAX_SQUADS - left) / MAX_SQUADS),
                text=f"{max(left, 0)} of {MAX_SQUADS} slots left")

    user = current_user()
    if not user:
        st.session_state.pop("uid", None)
        auth_box()
        return

    top = st.columns([3, 1])
    top[0].write(f"Logged in as **{esc(user['nick'])}**")
    if top[1].button("Log out"):
        st.session_state.clear()
        st.rerun()

    if st.session_state.get("flash"):
        st.success(st.session_state.pop("flash"))

    squad = my_squad(user["id"])
    if squad:
        st.success(f"Your squad **{esc(squad['name'])}** is registered "
                   f"(leader UID {squad['leader_uid']}). See you on 20 December.")
        return

    if left <= 0:
        st.error(f"All {MAX_SQUADS} slots are filled.")
        return

    with st.form("squad_form"):
        name = st.text_input("Squad name", max_chars=24)
        uid = st.text_input("Leader's Free Fire UID (8 to 12 digits)", max_chars=12)
        if st.form_submit_button("Register squad"):
            err = do_register(user["id"], name, uid)
            if err:
                st.error(err)
            else:
                st.session_state["flash"] = (
                    f"Squad “{esc(name.strip()[:24])}” is registered. "
                    "See you on 20 December.")
                st.rerun()


# ---------- page ----------
st.title("🔥 Stronix Esports")
st.caption("Inferno Cup · Free Fire squad tournament")

tab_home, tab_rules, tab_reg = st.tabs(["Home", "Rules", "Register"])
with tab_home:
    home_tab()
with tab_rules:
    rules_tab()
with tab_reg:
    register_tab()
