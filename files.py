import json
import re

from pathlib import Path

from flask import (
    Blueprint,
    abort,
    g,
    redirect,
    render_template,
    request,
    url_for,
)


ROOT = Path(__file__).resolve().parent

DATA = ROOT / "data"

TEMPLATES = ROOT / "application-templates"


files = Blueprint(
    "files",
    __name__,
    url_prefix="/manage-files",
)


FOLDERS = {
    "cv": ("cv", ".json"),
    "cover-letter": ("letter", ".json"),
    "instructions": ("instructions", ".txt"),
    "templates/cv": ("cv_templates", ".tex.j2"),
    "templates/cover-letter": ("letter_templates", ".tex.j2"),
}



def get_folder(folder: str) -> tuple[Path, str]:

    if folder not in FOLDERS:
        abort(404, "Invalid directory")

    key, extension = FOLDERS[folder]

    return get_user_directories()[key], extension


def list_files(
    directory: Path,
    extension: str,
) -> list[str]:

    suffix = "." + extension.lstrip(".")

    return sorted(
        path.name
        for path in directory.iterdir()
        if valid_filename(path.name, suffix)
        and not path.is_symlink()
        and path.is_file()
    )


def valid_filename(filename: str, extension: str) -> bool:

    return (
        filename.endswith(extension)
        and len(filename) > len(extension)
        and not filename.startswith(".")
        and "/" not in filename
        and "\\" not in filename
        and filename.isprintable()
        and filename == filename.strip()
        and len(filename.encode("utf-8")) <= 255
    )


def get_file(folder: str, filename: str) -> Path:

    directory, extension = get_folder(folder)

    if not valid_filename(filename, extension):
        abort(400, "Invalid filename")

    path = directory / filename

    if path.is_symlink() or not path.is_file():
        abort(404, "File not found")

    return path


def get_user_directories() -> dict[str, Path]:

    if g.user is None:
        abort(401, "Authentication required")

    username = g.user["username"]

    if not re.fullmatch(r"[a-z0-9_-]{3,32}", username):
        abort(403, "Invalid account name")

    data = DATA / username

    templates = TEMPLATES / username

    dirs = {
        "cv": data / "cv",
        "letter": data / "cover-letter",
        "instructions": data / "instructions",
        "cv_templates": templates / "cv",
        "letter_templates": templates / "cover-letter",
    }

    for directory in dirs.values():

        if not directory.is_dir() or directory.resolve() != directory:
            abort(404, "Account directory unavailable")

    return dirs


@files.before_request
def require_user():

    if g.user is None:
        return redirect(
            url_for("auth.login"),
            code=303,
        )


@files.get("/")
def index():

    return render_template(
        "manage.html",
        menu={
            "cv": "data/cv",
            "cover-letter": "data/cover-letter",
            "instructions": "data/instructions",
            "templates": "application-templates",
        },
    )


@files.get("/templates/")
def templates():

    return render_template(
        "manage.html",
        folder="templates",
        menu={
            "templates/cv": "cv",
            "templates/cover-letter": "cover-letter",
        },
    )


@files.get("/<path:folder>/")
def browse(folder: str):

    directory, extension = get_folder(folder)

    return render_template(
        "manage.html",
        folder=folder,
        filenames=list_files(directory, extension),
        extension=extension,
    )

@files.get("/<path:folder>/view/<filename>")
def view(folder: str, filename: str):

    path = get_file(folder, filename)

    try:
        content = path.read_text(encoding="utf-8")

    except UnicodeDecodeError:
        abort(400, "Invalid UTF-8 content")

    return render_template(
        "manage.html",
        folder=folder,
        filename=filename,
        content=content,
    )


@files.post("/<path:folder>/delete/<filename>")
def delete(folder: str, filename: str):

    path = get_file(folder, filename)

    path.unlink()

    return redirect(
        url_for("files.browse", folder=folder),
        code=303,
    )


@files.post("/<path:folder>/upload")
def upload(folder: str):

    directory, extension = get_folder(folder)

    uploaded = request.files.get("file")

    if not uploaded or not uploaded.filename:
        abort(400, "No file provided")

    filename = uploaded.filename

    if not valid_filename(filename, extension):
        abort(400, "Invalid filename or extension")

    data = uploaded.read()

    try:

        content = data.decode("utf-8")

        if not content.strip() or "\x00" in content:
            abort(400, "Invalid text content")

        if extension == ".json":

            obj = json.loads(content)

            key = "cv" if folder == "cv" else "letter"

            if not isinstance(obj, dict) or not isinstance(
                obj.get(key), dict
            ):
                abort(400, "Invalid JSON structure")

    except UnicodeDecodeError:
        abort(400, "Invalid UTF-8 content")

    except (ValueError, RecursionError):
        abort(400, "Invalid JSON content")

    path = directory / filename

    try:

        with path.open("xb") as file:
            file.write(data)

    except FileExistsError:
        abort(409, "File already exists")

    return redirect(
        url_for("files.browse", folder=folder),
        code=303,
    )



