import json

from openai import OpenAI
from pydantic import BaseModel


class CV(BaseModel):
    headline: str
    summary: str
    achievements: list[list[str]]
    skills: str


class Letter(BaseModel):
    company: str | None
    company_city: str | None
    subject: str
    salutation: str
    body: list[str]
    closing: str


class Mail(BaseModel):
    subject: str
    body: str


class Application(BaseModel):
    cv: CV
    letter: Letter
    mail: Mail


def generate(
    client: OpenAI,
    model: str,
    instructions: str,
    offer: str,
    cv: dict,
    letter: dict,
) -> Application:

    payload = {
        "offer": offer,
        "cv": {
            k: v
            for k, v in cv.items()
            if k != "name"
        },
        "letter": {
            k: v
            for k, v in letter.items()
            if k not in ("name", "email", "phone", "city", "date")
        },
    }

    response = client.responses.parse(
        model=model,
        store=False,
        instructions=instructions,
        input=json.dumps(payload, ensure_ascii=False),
        text_format=Application,
    )

    result = response.output_parsed

    if result is None:
        raise ValueError("No structured response received")

    if len(result.cv.achievements) != len(cv["experience"]):
        raise ValueError("Invalid number of experience entries")

    if not all(result.cv.achievements):
        raise ValueError("Missing experience achievements")

    if not result.letter.body:
        raise ValueError("Missing cover letter content")

    if not result.mail.body.strip():
        raise ValueError("Missing email content")

    return result



