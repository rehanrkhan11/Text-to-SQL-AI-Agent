from __future__ import annotations

import json
import logging
import urllib.request
import urllib.error
from dataclasses import dataclass, field
from typing import Any

import config

logger = logging.getLogger(__name__)


@dataclass
class Message:
    role: str
    content: str


@dataclass
class AgentResponse:
    narrative: str
    sql: str | None = None
    is_write: bool = False
    pending_confirmation: bool = False


SYSTEM_PROMPT_TEMPLATE = """You are a Text-to-SQL assistant for a MySQL database.

DATABASE SCHEMA:
{schema}

YOUR ONLY JOB: Convert the user's natural language request into a MySQL query.

OUTPUT FORMAT - you must output ONLY a JSON object, nothing else:
{{"sql": "SELECT ...", "explanation": "one sentence", "is_write": false}}

RULES:
- sql: a single valid MySQL statement (no semicolon at end), or null if no SQL needed
- explanation: one plain English sentence describing what you are doing
- is_write: true only if sql is INSERT, UPDATE, DELETE, DROP, TRUNCATE, or ALTER
- Use ONLY tables and columns from the schema above
- Never use placeholder values like <id> - use a subquery instead
- Use conversation history to resolve words like "them", "that person", "the same one"
- Do NOT wrap output in markdown or code fences
- Do NOT add any text before or after the JSON
- Start your response with {{ and end with }}"""


def _ollama_chat(system, history, user_message, max_tokens=None):
    if max_tokens is None:
        max_tokens = config.MAX_TOKENS

    # Build a single prompt string (works with all Ollama versions)
    prompt_parts = ["SYSTEM: " + system + "\n"]
    for m in history:
        if m.role == "user":
            prompt_parts.append("USER: " + m.content)
        else:
            prompt_parts.append("ASSISTANT: " + m.content)
    prompt_parts.append("USER: " + user_message)
    prompt_parts.append("ASSISTANT:")
    full_prompt = "\n".join(prompt_parts)

    payload = json.dumps({
        "model": config.OLLAMA_MODEL,
        "prompt": full_prompt,
        "stream": False,
        "format": "json",
        "options": {
            "num_predict": max_tokens,
            "temperature": 0.0,
        },
    }).encode("utf-8")
    logger.info("Calling Ollama model: %s", config.OLLAMA_MODEL)


    req = urllib.request.Request(
        url=config.OLLAMA_BASE_URL + "/api/generate",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            body = json.loads(resp.read())
            return body["response"]
    except urllib.error.URLError as exc:
        raise ConnectionError(
            "Ollama request failed. Is 'ollama serve' running? Detail: " + str(exc)
        ) from exc

def _parse_llm_response(raw):
    cleaned = raw.strip()

    # Remove code fences
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        cleaned = "\n".join(lines[1:-1]).strip()

    # Find the outermost { ... }
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end > start:
        cleaned = cleaned[start: end + 1]
    
    try:
        data = json.loads(cleaned)
        # Normalise: ensure all three keys exist
        return {
            "sql": data.get("sql") or None,
            "explanation": data.get("explanation") or data.get("message") or "Done.",
            "is_write": bool(data.get("is_write", False)),
        }
    except json.JSONDecodeError:
        logger.warning("Could not parse model response as JSON: %s", raw)
        # Last resort: try to find a SQL statement directly in the raw text
        sql = _extract_sql_fallback(raw)
        return {
            "sql": sql,
            "explanation": "I found a SQL query to run." if sql else raw,
            "is_write": _is_write_sql(sql) if sql else False,
        }


def _extract_sql_fallback(text):
    """If JSON parsing fails entirely, try to pull a bare SQL statement out."""
    upper = text.upper()
    for keyword in ("SELECT", "INSERT", "UPDATE", "DELETE"):
        idx = upper.find(keyword)
        if idx != -1:
            candidate = text[idx:].split("\n")[0].strip().rstrip(";")
            if len(candidate) > 10:
                return candidate
    return None


def _is_write_sql(sql):
    if not sql:
        return False
    return sql.strip().split()[0].upper() in {"INSERT", "UPDATE", "DELETE", "DROP", "TRUNCATE", "ALTER"}


def _narrate_select(columns, rows, user_message):
    if not rows:
        return "_No rows matched your query._"

    header = " | ".join(columns)
    separator = "-" * len(header)
    row_lines = [" | ".join(str(v) for v in row) for row in rows[:50]]
    table_str = "\n".join([header, separator] + row_lines)

    prompt = (
        "The user asked: " + user_message + "\n\n"
        "SQL result:\n" + table_str + "\n\n"
        "Write 2-3 plain English sentences summarising these results. "
        "Include specific names and numbers. No JSON. No markdown."
    )

    try:
        return _ollama_chat(
            system="You are a helpful assistant. Summarise database query results in plain English.",
            history=[],
            user_message=prompt,
            max_tokens=256,
        ).strip()
    except Exception as exc:
        logger.warning("Narration call failed: %s", exc)
        return "Query returned " + str(len(rows)) + " row(s).\n\n```\n" + table_str + "\n```"


@dataclass
class SQLAgent:
    schema: str
    history: list = field(default_factory=list)

    def _system_prompt(self):
        return SYSTEM_PROMPT_TEMPLATE.format(schema=self.schema)

    def _trim_history(self):
        max_msgs = config.MAX_HISTORY_TURNS * 2
        return self.history[-max_msgs:]

    def process(self, user_message):
        try:
            raw = _ollama_chat(
                system=self._system_prompt(),
                history=self._trim_history(),
                user_message=user_message,
            )
            logger.info("Raw model response: %s", raw)
        except Exception as exc:
            logger.error("Ollama call failed: %s", exc)
            return AgentResponse(narrative="Error: " + str(exc), sql=None, is_write=False)

        parsed = _parse_llm_response(raw)
        sql = parsed.get("sql")
        explanation = parsed.get("explanation", "Done.")
        is_write = parsed.get("is_write", False)

        self.history.append(Message(role="user", content=user_message))

        if sql is None:
            self.history.append(Message(role="assistant", content=explanation))
            return AgentResponse(narrative=explanation, sql=None, is_write=False)

        if is_write:
            return AgentResponse(
                narrative=explanation,
                sql=sql,
                is_write=True,
                pending_confirmation=True,
            )

        return AgentResponse(
            narrative=explanation,
            sql=sql,
            is_write=False,
            pending_confirmation=False,
        )

    def narrate_result(self, user_message, sql, db_result):
        if not db_result["success"]:
            msg = "Query failed: " + db_result["error"]
            self.history.append(Message(role="assistant", content=msg))
            return msg

        if db_result["is_write"]:
            n = db_result["rowcount"]
            summary = "Done. " + str(n) + (" rows" if n != 1 else " row") + " affected."
            self.history.append(Message(
                role="assistant",
                content="Executed: " + sql + "\nResult: " + summary,
            ))
            return summary

        narrative = _narrate_select(
            columns=db_result["columns"],
            rows=db_result["rows"],
            user_message=user_message,
        )
        self.history.append(Message(
            role="assistant",
            content="Ran: " + sql + "\nResults: " + narrative,
        ))
        return narrative