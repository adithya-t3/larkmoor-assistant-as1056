"""How an answer is scored against evaluation/questions.yml. Plain Python, no MLflow, so the
unit tests can check the rules; run_eval.py wraps these as MLflow scorers.

Two checks per answer:
- facts:   every expected fact appears in the answer
- sources: the Sources line cites what it should ("Sources: none" for a decline)
An answer is correct when both pass.
"""
import re
from pathlib import Path

import yaml

QUESTIONS_FILE = Path(__file__).resolve().parent / "questions.yml"
NONE_PREFIX = "Sources: none"


def load_questions(path: Path = QUESTIONS_FILE) -> list[dict]:
    return yaml.safe_load(path.read_text())["questions"]


def normalise(text: str) -> str:
    """Lower case, no thousands separators, "2.0%" as "2%", plain spaces."""
    text = (text or "").lower().replace("\u00a0", " ").replace("\u2019", "'")
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)
    return re.sub(r"(\d)\.0(?!\d)", r"\1", text)


def has_fact(answer: str, fact: str) -> bool:
    """A fact must stand alone as a number: "61" doesn't match "161" or "2061"."""
    pattern = re.escape(normalise(fact))
    if fact[:1].isdigit():
        pattern = r"(?<![\d.])" + pattern
    if fact[-1:].isdigit():
        pattern += r"(?!\d)"
    return re.search(pattern, normalise(answer)) is not None


def sources_line(answer: str) -> str:
    """The answer's last line that starts "Sources:", or ""."""
    for line in reversed((answer or "").strip().splitlines()):
        if line.strip().startswith("Sources:"):
            return line.strip()
    return ""


def check_facts(answer: str, question: dict) -> tuple[bool, str]:
    missing = []
    for entry in question.get("facts", []):
        options = entry if isinstance(entry, list) else [entry]
        if not any(has_fact(answer, option) for option in options):
            missing.append(" or ".join(options))
    if missing:
        return False, "missing: " + ", ".join(missing)
    return True, "all facts present" if question.get("facts") else "no facts expected"


def check_sources(answer: str, question: dict) -> tuple[bool, str]:
    line = sources_line(answer)
    if not line:
        return False, "no Sources line"
    if question["kind"] == "decline":
        ok = line.startswith(NONE_PREFIX)
        return ok, "declined" if ok else f"should decline, cited: {line}"
    if line.startswith(NONE_PREFIX):
        return False, "declined a question it should answer"
    missing = []
    for entry in question.get("sources", []):
        options = entry if isinstance(entry, list) else [entry]
        if not any(option in line for option in options):
            missing.append(" or ".join(options))
    if missing:
        return False, f"Sources line lacks {'; '.join(missing)}: {line}"
    return True, line


def score(answer: str, question: dict) -> dict:
    facts_ok, facts_why = check_facts(answer, question)
    sources_ok, sources_why = check_sources(answer, question)
    return {"facts": facts_ok, "facts_why": facts_why, "sources": sources_ok,
            "sources_why": sources_why, "correct": facts_ok and sources_ok}
