"""Local account server for the reading assistant.

Serves sign-up, sign-in, a dashboard for picking a PDF or pasting text,
and the reader page itself. Accounts live in a local SQLite database
(users.db); passwords are hashed with Werkzeug's PBKDF2 implementation.

This is single-machine, hackathon-scale auth: cookie sessions, no email
verification, no password reset, no rate limiting. It is good enough to
demonstrate a real account flow; it is not meant to sit on the open
internet unmodified.

Runs alongside gaze_server.py, which is unchanged and still owns the
webcam / gaze WebSocket feed on its own port (8765). This server only
handles the web pages, on port 5000.
"""

import os
import sqlite3
from functools import wraps
from pathlib import Path

from flask import Flask, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

BASE_DIR = Path(__file__).parent
DB_PATH = BASE_DIR / "users.db"
SECRET_KEY_PATH = BASE_DIR / "secret.key"

app = Flask(__name__)

# Persist the session secret across restarts, so people don't get
# logged out every time the server is stopped and started again.
if SECRET_KEY_PATH.exists():
    app.secret_key = SECRET_KEY_PATH.read_bytes()
else:
    key = os.urandom(32)
    SECRET_KEY_PATH.write_bytes(key)
    app.secret_key = key


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(exception=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    db = sqlite3.connect(DB_PATH)
    db.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    db.commit()
    db.close()


def current_user():
    uid = session.get("user_id")
    if uid is None:
        return None
    db = get_db()
    return db.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if current_user() is None:
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


@app.route("/")
def index():
    return redirect(url_for("dashboard") if current_user() else url_for("login"))


@app.route("/signup", methods=["GET", "POST"])
def signup():
    if current_user():
        return redirect(url_for("dashboard"))

    error = None
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        confirm = request.form.get("confirm", "")

        if len(username) < 3:
            error = "Username must be at least 3 characters."
        elif len(password) < 6:
            error = "Password must be at least 6 characters."
        elif password != confirm:
            error = "Passwords don't match."
        else:
            db = get_db()
            existing = db.execute(
                "SELECT id FROM users WHERE username = ?", (username,)
            ).fetchone()
            if existing:
                error = "That username is already taken."
            else:
                db.execute(
                    "INSERT INTO users (username, password_hash) VALUES (?, ?)",
                    (username, generate_password_hash(password)),
                )
                db.commit()
                user = db.execute(
                    "SELECT id FROM users WHERE username = ?", (username,)
                ).fetchone()
                session.clear()
                session["user_id"] = user["id"]
                return redirect(url_for("dashboard"))

    return render_template("signup.html", error=error)


@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user():
        return redirect(url_for("dashboard"))

    error = None
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        db = get_db()
        user = db.execute(
            "SELECT * FROM users WHERE username = ?", (username,)
        ).fetchone()

        if user is None or not check_password_hash(user["password_hash"], password):
            error = "Incorrect username or password."
        else:
            session.clear()
            session["user_id"] = user["id"]
            return redirect(url_for("dashboard"))

    return render_template("login.html", error=error)


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/dashboard")
@login_required
def dashboard():
    return render_template("dashboard.html", user=current_user())


@app.route("/reader")
@login_required
def reader():
    return render_template("reader.html", user=current_user())


if __name__ == "__main__":
    init_db()
    print("Account server:  http://localhost:5000")
    print("Remember to also run gaze_server.py in another terminal —")
    print("it still handles the webcam / gaze WebSocket feed on its own.")
    app.run(host="127.0.0.1", port=5000, debug=False)
