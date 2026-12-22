import json
import os
import resource
import subprocess
import sys

from pathlib import Path
from tempfile import TemporaryDirectory

from jinja2 import StrictUndefined
from jinja2.sandbox import ImmutableSandboxedEnvironment


MAX_MEMORY = 512 * 1024**2
MAX_FILE_SIZE = 12 * 1024**2


ESCAPES = str.maketrans({
    "\\": r"\textbackslash{}",
    "&": r"\&",
    "%": r"\%",
    "$": r"\$",
    "#": r"\#",
    "_": r"\_",
    "{": r"\{",
    "}": r"\}",
    "~": r"\textasciitilde{}",
    "^": r"\textasciicircum{}",
    "\u202f": "~",
    "\u00a0": "~",
    "‑": "-",
    "−": "-",
    "→": r"$\to$",
})


def escape(value):

    return value.translate(ESCAPES) if isinstance(value, str) else value


def render_worker() -> None:

    resource.setrlimit(
        resource.RLIMIT_CPU,
        (15, 20),
    )

    resource.setrlimit(
        resource.RLIMIT_AS,
        (MAX_MEMORY, MAX_MEMORY),
    )

    resource.setrlimit(
        resource.RLIMIT_FSIZE,
        (MAX_FILE_SIZE, MAX_FILE_SIZE),
    )

    env = ImmutableSandboxedEnvironment(

        comment_start_string="((#",
        comment_end_string="#))",

        block_start_string="((*",
        block_end_string="*))",

        variable_start_string="(((",
        variable_end_string=")))",

        undefined=StrictUndefined,
        finalize=escape,
        autoescape=False,

        trim_blocks=True,
        lstrip_blocks=True,
    )

    payload = json.load(sys.stdin.buffer)

    source = env.from_string(
        payload["template"]
    ).render(
        **payload["fields"]
    )

    with TemporaryDirectory() as work:

        path = Path(work) / "document.tex"

        path.write_text(source, encoding="utf-8")

        subprocess.run(
            [
                "/usr/bin/pdflatex",
                "-no-shell-escape",
                "-halt-on-error",
                "-interaction=nonstopmode",
                "-file-line-error",
                path.name,
            ],
            cwd=work,
            check=True,
            timeout=23,
            stdin=subprocess.DEVNULL,
            stdout=sys.stderr,
            stderr=sys.stderr,
            env={
                **os.environ,
                "openin_any": "p",
                "openout_any": "p",
            },
        )

        with path.with_suffix(".pdf").open("rb") as pdf:
            data = pdf.read(MAX_FILE_SIZE + 1)

        if len(data) > MAX_FILE_SIZE:
            raise ValueError("PDF too large")

        sys.stdout.buffer.write(data)


if __name__ == "__main__":
    render_worker()


