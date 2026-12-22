import base64
import json
import secrets
import subprocess

from pathlib import Path

from flask import (
    Flask,
    render_template,
    request,
    jsonify,
    session,
    abort,
    g,
)

from jinja2 import TemplateError
from openai import OpenAI, OpenAIError

from gen import generate
from docs import build_documents
from auth import auth, init_db, login_required
from files import files, get_user_directories, list_files, TEMPLATES

ROOT = Path(__file__).resolve().parent

DATA = ROOT / "data"

TEMPLATES = ROOT / "application-templates"

app = Flask(
    __name__,
    static_folder="static",
    template_folder="templates"
)

app.config.update(
    SECRET_KEY=(ROOT / "secret.key").read_text(encoding="utf-8").strip(),
    MAX_CONTENT_LENGTH=512 * 1024,
    SESSION_COOKIE_NAME="applyto_session",
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=True,
)

init_db()

app.register_blueprint(auth)
app.register_blueprint(files)






@app.context_processor
def inject_token():

    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_urlsafe(32)

    return {
        "token": session["csrf_token"]
    }

@app.before_request
def check_token():

    if request.method in ("POST", "PUT", "PATCH", "DELETE"):

        expected = session.get("csrf_token")
        received = request.form.get("token", "")

        if not expected or not secrets.compare_digest(
            expected.encode(),
            received.encode(),
        ):
            abort(403, "Invalid CSRF token")


@app.errorhandler(403)
def forbidden(error):

    return jsonify(
        error=error.description
    ), 403

@app.errorhandler(413)
def request_too_large(error):

    return jsonify(
        error="Request body too large"
    ), 413

@app.after_request
def no_cache(response):

    response.headers["Cache-Control"] = "no-store"

    return response


@app.get("/")
@login_required
def index():

    dirs = get_user_directories()

    return render_template(
        "index.html",

        cvs=list_files(
            dirs["cv"], "json"
        ),

        letters=list_files(
            dirs["letter"], "json"
        ),

        instructions=list_files(
            dirs["instructions"], "txt"
        ),

        cv_templates=list_files(
            dirs["cv_templates"], "tex.j2"
        ),

        letter_templates=list_files(
            dirs["letter_templates"], "tex.j2"
        ),
    )


@app.post("/")
@login_required
def submit():

    dirs = get_user_directories()

    model = request.form.get("LLM_MODEL", "").strip()
    api_key = request.form.get("LLM_API", "").strip()
    endpoint = request.form.get("LLM_URL_ENDPOINT", "").strip()

    cv_file = request.form.get("cv", "")
    letter_file = request.form.get("letter", "")
    instructions_file = request.form.get("instructions", "")

    cv_template = request.form.get("cv_template", "")
    letter_template = request.form.get("letter_template", "")

    offer = request.form.get("offer", "").strip()

    if not model:
        return jsonify(error="Missing model name"), 400

    if not api_key:
        return jsonify(error="Missing API key"), 400

    if not endpoint:
        return jsonify(error="Missing API endpoint"), 400

    if not offer or len(offer) > 40000:
        return jsonify(
            error="The job offer must contain between 1 and 40,000 characters"
        ), 400

    if cv_file not in list_files(dirs["cv"], "json"):
        return jsonify(error="Invalid CV file"), 400

    if letter_file not in list_files(dirs["letter"], "json"):
        return jsonify(error="Invalid cover letter file"), 400

    if instructions_file not in list_files(dirs["instructions"], "txt"):
        return jsonify(error="Invalid instructions file"), 400

    if cv_template not in list_files(dirs["cv_templates"], "tex.j2"):
        return jsonify(error="Invalid CV template"), 400

    if letter_template not in list_files(dirs["letter_templates"], "tex.j2"):
        return jsonify(error="Invalid cover letter template"), 400

    try:

        cv = json.loads(
            (dirs["cv"] / cv_file).read_text(encoding="utf-8")
        )["cv"]

        letter = json.loads(
            (dirs["letter"] / letter_file).read_text(encoding="utf-8")
        )["letter"]

        instructions = (
            dirs["instructions"] / instructions_file
        ).read_text(encoding="utf-8")

        with OpenAI(
            api_key=api_key,
            base_url=endpoint,
            timeout=120,
            max_retries=0,
        ) as client:

            result = generate(
                client=client,
                model=model,
                instructions=instructions,
                offer=offer,
                cv=cv,
                letter=letter,
            )

        documents = build_documents(
            cv=cv,
            letter=letter,
            result=result,
            cv_template=cv_template,
            letter_template=letter_template,
            templates_dir=TEMPLATES / g.user["username"],
        )

        return jsonify(
            cv=base64.b64encode(documents.cv).decode("ascii"),
            letter=base64.b64encode(documents.letter).decode("ascii"),
            mail=documents.mail,
        )

    except OpenAIError:

        return jsonify(error="LLM request failed"), 502

    except subprocess.TimeoutExpired:

        return jsonify(error="LaTeX compilation timed out"), 500

    except subprocess.CalledProcessError as err:
    
        diagnostics = (err.stderr or b"").decode(
            "utf-8",
            errors="replace",
        )
    
        app.logger.error(
            "Document compilation failed (exit code %s):\n%s",
            err.returncode,
            diagnostics,
        )
    
        return jsonify(
            error="Document compilation failed"
        ), 500

    except json.JSONDecodeError:

        return jsonify(error="Invalid JSON file"), 500

    except TemplateError:

        return jsonify(error="Template rendering failed"), 500

    except (OSError, KeyError, TypeError, ValueError):

        return jsonify(error="Document generation failed"), 500


if __name__ == "__main__":

    app.run(
        host="127.0.0.1",
        port=8085,
        debug=False,
    )



