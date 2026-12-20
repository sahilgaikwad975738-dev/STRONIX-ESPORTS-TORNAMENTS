```python
"""
STRONIX ESPORTS — Web-Ready Python Backend (Flask + SQLite)
---------------------------------------------------------
Serves the STRONIX ESPORTS website (`stronix_esports.html`) and provides
REST API endpoints for daily custom rooms, squad registrations,
and UPI QR (9082244589@fam) UTR verification.

Setup & Run:
    pip install flask
    python stronix_web_app.py

Place `stronix_esports.html` in the same folder as this script.
"""

import os
import sqlite3
from datetime import datetime
from functools import wraps
from flask import Flask, jsonify, request, send_from_directory

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "stronix.db")
ADMIN_KEY = os.environ.get("STRONIX_ADMIN_KEY", "change-this-admin-key")
UPI_ID = "9082244589@fam"

app = Flask(__name__)

# Official STRONIX ESPORTS daily schedule & featured events
TOURNAMENTS = [
    {
        "id": "daily-squad-1530",
        "title": "SQUAD LOBBY (03:30 PM)",
        "code": "#STX-SQ1",
        "mode": "Squad",
        "time": "03:30 PM IST",
        "entry": 40,
        "prize": 350,
        "slots_total": 12,
    },
    {
        "id": "daily-duo-1730",
        "title": "DUO LOBBY (05:30 PM)",
        "code": "#STX-DUO",
        "mode": "Duo",
        "time": "05:30 PM IST",
        "entry": 30,
        "prize": 400,
        "slots_total": 24,
    },
    {
        "id": "daily-solo-2030",
        "title": "SOLO LOBBY (08:30 PM)",
        "code": "#STX-SOL1",
        "mode": "Solo",
        "time": "08:30 PM IST",
        "entry": 20,
        "prize": 500,
        "slots_total": 48,
    },
    {
        "id": "daily-squad-2130",
        "title": "SQUAD LOBBY (09:30 PM)",
        "code": "#STX-SQ2",
        "mode": "Squad",
        "time": "09:30 PM IST",
        "entry": 49,
        "prize": 450,
        "slots_total": 12,
    },
    {
        "id": "daily-solo-2230",
        "title": "2ND SOLO LOBBY (10:30 PM)",
        "code": "#STX-SOL2",
        "mode": "Solo",
        "time": "10:30 PM IST",
        "entry": 20,
        "prize": 500,
        "slots_total": 48,
    },
    {
        "id": "mega-winter-2026",
        "title": "MEGA WINTER CHAMPIONSHIP",
        "code": "#20261225",
        "mode": "Squad",
        "time": "25-26 Dec 2026 • 10:45 AM - 10:30 PM IST",
        "entry": 49,
        "prize": 10000,
        "slots_total": 216,
    },
]

LEADERBOARD = [
    {"squad": "STRONIX ALPHA", "region": "Jaipur, RJ", "matches": 18, "booyahs": 7, "kills": 142, "points": 284},
    {"squad": "MARWAR KINGS", "region": "Jodhpur, RJ", "matches": 18, "booyahs": 5, "kills": 128, "points": 249},
    {"squad": "VEYROX ESPORTS", "region": "Udaipur, RJ", "matches": 16, "booyahs": 5, "kills": 119, "points": 236},
    {"squad": "DESERT STORM", "region": "Bikaner, RJ", "matches": 17, "booyahs": 4, "kills": 108, "points": 215},
    {"squad": "APEX RAIDERS", "region": "Kota, RJ", "matches": 15, "booyahs": 3, "kills": 99, "points": 194},
]


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with get_db() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS registrations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tournament_id TEXT NOT NULL,
                squad_name TEXT NOT NULL,
                captain_uid TEXT NOT NULL,
                whatsapp TEXT NOT NULL,
                pay_method TEXT NOT NULL,
                utr TEXT DEFAULT '',
                status TEXT NOT NULL DEFAULT 'PENDING',
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS upi_payments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                amount INTEGER NOT NULL,
                utr TEXT NOT NULL UNIQUE,
                whatsapp TEXT DEFAULT '',
                status TEXT NOT NULL DEFAULT 'PENDING',
                created_at TEXT NOT NULL
            )
            """
        )
        conn.commit
