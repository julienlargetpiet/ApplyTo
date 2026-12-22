import json
import os
import stat
import subprocess

from dataclasses import dataclass
from datetime import date
from pathlib import Path

from gen import Application


WORKER = Path(__file__).resolve().with_name("worker.py")

@dataclass
class Documents:
    cv: bytes
    letter: bytes
    mail: str


def read_template(directory: Path, filename: str) -> str:

    if (not filename.endswith(".tex.j2") or filename.startswith(".")
            or Path(filename).name != filename or "\\" in filename
            or not filename.isprintable() or directory.resolve() != directory):
        raise ValueError("Invalid template path")

    fd = os.open(directory / filename, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)

    with os.fdopen(fd, "rb") as stream:

        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError("Invalid template file")

        data = stream.read(512 * 1024 + 1)

    if len(data) > 512 * 1024:
        raise ValueError("Template too large")

    return data.decode("utf-8")


def compile_pdf(directory: Path, 
                filename: str, 
                fields: dict) -> bytes:

    payload = json.dumps({
        "template": read_template(directory, filename),
        "fields": fields,
    }, ensure_ascii=False).encode("utf-8")

    command = [
        "/usr/bin/bwrap", "--unshare-all", "--die-with-parent", "--new-session",
        "--cap-drop", "ALL", "--clearenv",
        "--setenv", "PATH", "/usr/bin",
        "--setenv", "LANG", "C.UTF-8",
        "--setenv", "HOME", "/tmp",
        "--ro-bind", "/usr", "/usr",
        "--tmpfs", "/usr/local",
        "--symlink", "usr/bin", "/bin",
        "--symlink", "usr/lib", "/lib",
        "--symlink", "usr/lib64", "/lib64",
        "--ro-bind", "/etc/texmf", "/etc/texmf",
        "--ro-bind", "/var/lib/texmf", "/var/lib/texmf",
        "--ro-bind", str(WORKER), "/worker.py",
        "--dev", "/dev",
        "--size", str(64 * 1024 * 1024), "--tmpfs", "/tmp",
        "--chdir", "/tmp",
        "--", "/usr/bin/python3", "-I", "/worker.py",
    ]

    completed = subprocess.run(
        command, 
        input=payload, 
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, 
        timeout=30, 
        check=True,
    )

    if not completed.stdout.startswith(b"%PDF-"):
        raise ValueError("Invalid PDF output")

    return completed.stdout


def build_cv(cv: dict, 
             result: Application, 
             template: str, 
             templates_dir: Path) -> bytes:

    fields = {
        **cv,
        **result.cv.model_dump(exclude={"achievements"}),
        "experience": [
            {**job, "achievements": achievements}
            for job, achievements in zip(
                cv["experience"], result.cv.achievements, strict=True
            )
        ],
    }
    return compile_pdf(templates_dir / "cv", template, fields)


def build_letter(letter: dict, 
                 result: Application, 
                 template: str, 
                 templates_dir: Path) -> bytes:

    fields = {**letter, **result.letter.model_dump(exclude_none=True)}
    
    if not fields.get("date"):
        fields["date"] = date.today().isoformat()

    return compile_pdf(templates_dir / "cover-letter", template, fields)


def build_mail(name: str, result: Application) -> str:
    return f"{result.mail.subject.strip()}\n\n{result.mail.body.strip()}\n\n{name}\n"


def build_documents(
    cv: dict,
    letter: dict,
    result: Application,
    cv_template: str,
    letter_template: str,
    templates_dir: Path,
) -> Documents:

    return Documents(

        cv=build_cv(
            cv, 
            result, 
            cv_template, 
            templates_dir
        ),

        letter=build_letter(
            letter, 
            result, 
            letter_template, 
            templates_dir
        ),

        mail=build_mail(letter["name"], 
                        result
        ),

    )



