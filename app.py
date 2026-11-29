"""Stronix Esports - Inferno Cup tournament site (Flask + SQLite).

Run:
    pip install -r requirements.txt
    python app.py
Then open http://127.0.0.1:5000
"""
import os
import re
import secrets
import sqlite3
from datetime import datetime, timezone, timedelta

from flask import (Flask, g, render_template, request, redirect,
                   url_for, session, flash, abort)
from werkzeug.security import generate_password_hash, check_password_hash

BASE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE, "stronix.db")
KEY_PATH = os.path.join(BASE, ".secret_key")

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

app = Flask(__name__)


def load_secret():
    if os.environ.get("SECRET_KEY"):
        return os.environ["SECRET_KEY"]
    if not os.path.exists(KEY_PATH):
        with open(KEY_PATH, "w") as f:
            f.write(secrets.token_hex(32))
    with open(KEY_PATH) as f:
        return f.read().strip()


app.secret_key = load_secret()
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax")


# ---------- database ----------
def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(_):
    conn = g.pop("db", None)
    if conn:
        conn.close()


def init_db():
    with sqlite3.connect(DB_PATH) as c:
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


# ---------- helpers ----------
@app.before_request
def load_user():
    g.user = None
    uid = session.get("uid")
    if uid:
        g.user = db().execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()


@app.before_request
def csrf_protect():
    if request.method == "POST":
        sent = request.form.get("csrf_token", "")
        if not sent or not secrets.compare_digest(sent, session.get("csrf", "")):
            abort(400, "Invalid form token. Reload the page and try again.")


@app.context_processor
def inject():
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(16)
    return {"csrf_token": session["csrf"], "user": g.get("user")}


def squad_count():
    return db().execute("SELECT COUNT(*) FROM squads").fetchone()[0]


# ---------- routes ----------
@app.route("/")
def index():
    my_squad = None
    if g.user:
        my_squad = db().execute("SELECT * FROM squads WHERE user_id=?",
                                (g.user["id"],)).fetchone()
    return render_template(
        "index.html", prizes=PRIZES, schedule=SCHEDULE, board=LEADERBOARD,
        rules=RULES, my_squad=my_squad, slots_left=MAX_SQUADS - squad_count(),
        max_squads=MAX_SQUADS, start_ms=int(START.timestamp() * 1000))


@app.route("/signup", methods=["GET", "POST"])
def signup():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        nick = request.form.get("nick", "").strip()
        pw = request.form.get("password", "")
        error = None
        if not nick:
            error = "Enter your in-game name."
        elif not re.match(r"^\S+@\S+\.\S+$", email):
            error = "Enter a valid email address."
        elif len(pw) < 6:
            error = "Use a password with at least 6 characters."
        if not error:
            try:
                cur = db().execute(
                    "INSERT INTO users(email,nick,pw) VALUES(?,?,?)",
                    (email, nick[:32], generate_password_hash(pw)))
                db().commit()
                session.clear()
                session["uid"] = cur.lastrowid
                return redirect(url_for("index") + "#register")
            except sqlite3.IntegrityError:
                error = "That email already has an account. Log in instead."
        flash(error, "err")
    return render_template("auth.html", mode="signup")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        pw = request.form.get("password", "")
        row = db().execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        if row and check_password_hash(row["pw"], pw):
            session.clear()
            session["uid"] = row["id"]
            return redirect(url_for("index"))
        flash("Email or password is wrong. Check both and try again.", "err")
    return render_template("auth.html", mode="login")


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("index"))


@app.route("/register", methods=["POST"])
def register():
    if not g.user:
        return redirect(url_for("login"))
    name = request.form.get("squad", "").strip()[:24]
    uid = request.form.get("uid", "").strip()
    if not name:
        flash("Enter a squad name.", "err")
    elif not re.fullmatch(r"\d{8,12}", uid):
        flash("Free Fire UID must be 8 to 12 digits.", "err")
    elif squad_count() >= MAX_SQUADS:
        flash("All 48 slots are filled.", "err")
    else:
        try:
            db().execute(
                "INSERT INTO squads(user_id,name,leader_uid) VALUES(?,?,?)",
                (g.user["id"], name, uid))
            db().commit()
            flash(f"Squad “{name}” is registered. See you on 20 December.", "ok")
        except sqlite3.IntegrityError:
            flash("You have already registered a squad.", "err")
    return redirect(url_for("index") + "#register")


init_db()

if __name__ == "__main__":
    app.run(debug=True)
    
