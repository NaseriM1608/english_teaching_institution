import json
import logging
import os
import re
import time

from openai import OpenAI
from dotenv import load_dotenv

# -------------------- Setup --------------------
load_dotenv()

logger = logging.getLogger(__name__)

_client = None

MODEL = os.getenv("OPENAI_WRITING_MODEL", "gpt-4o")
MAX_RETRIES = 3
RETRY_BACKOFF_SECONDS = 2  # 2s, 4s, 8s


def get_client():
    """Lazily build the OpenAI-compatible client so a missing key doesn't break import."""
    global _client
    if _client is None:
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            raise RuntimeError("OPENAI_API_KEY environment variable is not set")
        _client = OpenAI(base_url="https://api.gapgpt.app/v1", api_key=api_key)
    return _client


def cefr_level(score: float) -> str:
    """Map a 0..100 writing score onto a CEFR band."""
    if score <= 25:
        return "A1"
    elif score <= 40:
        return "A2"
    elif score <= 60:
        return "B1"
    elif score <= 75:
        return "B2"
    elif score <= 90:
        return "C1"
    return "C2"


def _build_prompt(writing_questions, writing_answers):
    # The prompt must describe exactly the tasks that were answered: students
    # may skip prompts, so a hardcoded "5 tasks with fixed weights" would make
    # the examiner grade against tasks that are not in front of it.
    n = len(writing_questions)
    tasks_text = ""
    for i in range(n):
        tasks_text += f"Task {i + 1}\nQuestion: {writing_questions[i]}\nAnswer: {writing_answers[i]}\n\n"

    plural = "s" if n != 1 else ""
    return f"""
You are a certified English writing examiner following CEFR standards.

A learner completed {n} writing task{plural}. Each task has a specific question and an answer.

Score the overall writing from 0 to 100, weighting all {n} task{plural} equally.
Consider grammar, vocabulary, coherence, task completion, and naturalness. Be strict and consistent.

Return ONLY a JSON object of the exact form:
{{"score": <integer 0-100>, "feedback": "<one or two short sentences of feedback, in Persian>"}}
No markdown, no extra text.

Tasks:
{tasks_text}
"""


def _parse_response(raw: str):
    """Extract (score, feedback) from the model reply.

    Tries JSON first (the requested format), then falls back to the first number
    in the text so a stray non-JSON reply can never crash grading.
    """
    raw = (raw or "").strip()
    # strip a ```json ... ``` fence if the model added one
    fenced = re.search(r"\{.*\}", raw, re.DOTALL)
    if fenced:
        try:
            data = json.loads(fenced.group())
            score = float(data.get("score", 0))
            feedback = str(data.get("feedback", "") or "")
            return max(0.0, min(100.0, score)), feedback
        except (ValueError, TypeError, json.JSONDecodeError):
            pass
    # fallback: first number anywhere in the reply
    match = re.search(r"\d+(?:\.\d+)?", raw)
    score = float(match.group()) if match else 0.0
    return max(0.0, min(100.0, score)), ""


def evaluate_writing(writing_questions, writing_answers):
    """Grade a set of writing answers. Returns (score 0..100, CEFR level, feedback).

    Retries transient API failures with exponential backoff; the caller is still
    responsible for handling a final failure (it raises after the last attempt).
    """
    prompt = _build_prompt(writing_questions, writing_answers)

    last_error = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            response = get_client().chat.completions.create(
                model=MODEL,
                temperature=0,  # grading must be as deterministic as the model allows
                messages=[{"role": "user", "content": prompt}],
            )
            raw = response.choices[0].message.content
            score, feedback = _parse_response(raw)
            return score, cefr_level(score), feedback
        except Exception as exc:  # noqa: BLE001 - retry any API/transport error
            last_error = exc
            logger.warning("evaluate_writing attempt %s/%s failed: %s", attempt, MAX_RETRIES, exc)
            if attempt < MAX_RETRIES:
                time.sleep(RETRY_BACKOFF_SECONDS * attempt)

    # Exhausted retries — let the caller decide how to degrade.
    raise RuntimeError(f"evaluate_writing failed after {MAX_RETRIES} attempts: {last_error}")
