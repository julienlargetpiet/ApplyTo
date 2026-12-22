import re
import secrets
import sqlite3

from contextlib import closing
from functools import wraps
from pathlib import Path

from flask import (
    Blueprint,
    render_template,
    request,
    redirect,
    url_for,
    session,
    g,
)

from werkzeug.security import (
    generate_password_hash,
    check_password_hash,
)


ROOT = Path(__file__).resolve().parent

DATABASE = ROOT / "users.db"

DATA = ROOT / "data"

TEMPLATES = ROOT / "application-templates"


auth = Blueprint(
    "auth",
    __name__,
    url_prefix="/auth",
)

def get_db() -> sqlite3.Connection:

    db = sqlite3.connect(DATABASE)

    db.row_factory = sqlite3.Row

    return db

def init_db():

    with closing(get_db()) as db:

        db.execute("""
            CREATE TABLE IF NOT EXISTS users (

                id INTEGER PRIMARY KEY AUTOINCREMENT,

                username TEXT NOT NULL UNIQUE,

                password_hash TEXT NOT NULL,

                created_at TEXT NOT NULL
                    DEFAULT CURRENT_TIMESTAMP
            )
        """)

        db.commit()

def create_user_directories(username: str):

    directories = [
        DATA / username,
        DATA / username / "cv",
        DATA / username / "cover-letter",
        DATA / username / "instructions",

        TEMPLATES / username,
        TEMPLATES / username / "cv",
        TEMPLATES / username / "cover-letter",
    ]

    created = []

    try:

        for directory in directories:

            directory.mkdir(mode=0o700)

            created.append(directory)

    except OSError:

        for directory in reversed(created):
            directory.rmdir()

        raise

@auth.route("/register", methods=["GET", "POST"])
def register():

    if request.method == "GET":
        return render_template("register.html")

    username = request.form.get("username", "").strip().lower()
    password = request.form.get("password", "")
    confirmation = request.form.get("confirmation", "")

    if not re.fullmatch(r"[a-z0-9_-]{3,32}", username):

        return render_template(
            "register.html",
            error="Invalid username",
        ), 400

    if not 15 <= len(password) <= 256:

        return render_template(
            "register.html",
            error="Password must contain between 15 and 256 characters",
        ), 400

    if password != confirmation:

        return render_template(
            "register.html",
            error="Passwords do not match",
        ), 400

    password_hash = generate_password_hash(password)

    try:

        with closing(get_db()) as db:

            with db:

                db.execute(
                    """
                    INSERT INTO users (username, password_hash)
                    VALUES (?, ?)
                    """,
                    (username, password_hash),
                )

                create_user_directories(username)

    except sqlite3.IntegrityError:

        return render_template(
            "register.html",
            error="Username already exists",
        ), 409

    except FileExistsError:

        return render_template(
            "register.html",
            error="Username unavailable",
        ), 409

    except (OSError, sqlite3.Error):

        return render_template(
            "register.html",
            error="Account creation failed",
        ), 500

    return redirect(
        url_for("auth.login"),
        code=303,
    )

@auth.post("/logout")
def logout():

    session.clear()

    return redirect(
        url_for("auth.login"),
        code=303,
    )


@auth.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "GET":
        return render_template("login.html")

    username = request.form.get("username", "").strip().lower()
    password = request.form.get("password", "")

    with closing(get_db()) as db:

        user = db.execute(
            """
            SELECT id, username, password_hash
            FROM users
            WHERE username = ?
            """,
            (username,),
        ).fetchone()

    if user is None or not check_password_hash(
        user["password_hash"],
        password,
    ):

        return render_template(
            "login.html",
            error="Invalid username or password",
        ), 401

    session.clear()

    session["user_id"] = user["id"]
    session["csrf_token"] = secrets.token_urlsafe(32)

    return redirect(
        url_for("index"),
        code=303,
    )


@auth.before_app_request
def load_user():

    user_id = session.get("user_id")

    g.user = None

    if user_id is None:
        return

    with closing(get_db()) as db:

        g.user = db.execute(
            """
            SELECT id, username
            FROM users
            WHERE id = ?
            """,
            (user_id,),
        ).fetchone()

    if g.user is None:
        session.clear()

def login_required(view):

    @wraps(view)
    def wrapped_view(*args, **kwargs):

        if g.user is None:

            return redirect(
                url_for("auth.login"),
                code=303,
            )

        return view(*args, **kwargs)

    return wrapped_view



