# Text-to-SQL AI Agent

A production-grade conversational agent that translates natural language into MySQL queries, built with Python · SQLAlchemy · Anthropic Claude (or OpenAI) · Streamlit.

---

## Project structure

```
text-to-sql-agent/
├── config.py          # All config from .env
├── db_manager.py      # DB connection, schema extraction, query execution
├── agent.py           # LLM logic: SQL generation + result narration
├── app.py             # Streamlit chat UI
├── seed_db.sql        # Sample employees table + data
├── requirements.txt
└── .env.example       # Copy → .env and fill in your values
```

---

## Quick-start

### 1 · Prerequisites

| Tool | Version |
|------|---------|
| Python | 3.10 + |
| MySQL  | 8.0 +  |

### 2 · Clone & install

```bash
git clone <your-repo>
cd text-to-sql-agent

python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

pip install -r requirements.txt
```

### 3 · Create the database

```bash
mysql -u root -p < seed_db.sql
```

### 4 · Configure environment

```bash
cp .env.example .env
```

Edit `.env`:

```dotenv
DB_USER=root
DB_PASSWORD=your_password
DB_HOST=localhost
DB_PORT=3306
DB_NAME=company_db

LLM_PROVIDER=anthropic          # or openai
ANTHROPIC_API_KEY=sk-ant-...
```

### 5 · Run

```bash
streamlit run app.py
```

Open **http://localhost:8501** in your browser.

---

## Usage examples

| User says | What happens |
|-----------|-------------|
| `Who has the highest salary?` | Runs `SELECT … ORDER BY salary DESC LIMIT 1`, narrates the result |
| `Delete them` | Agent resolves "them" from context, generates `DELETE …`, shows a **CONFIRM** button |
| `Show me all engineers hired after 2019` | Executes `SELECT … WHERE department = 'Engineering' AND hire_date > '2019-12-31'` |
| `Give everyone in Marketing a 10 % raise` | Shows `UPDATE … SET salary = salary * 1.10 …`, waits for confirmation |
| `How many departments do we have?` | `SELECT COUNT(DISTINCT department) …` |

---

## Architecture

```
User input
    │
    ▼
agent.process()
    ├─ Builds system prompt with live schema
    ├─ Sends history + message to LLM
    └─ Parses JSON response {sql, explanation, is_write}
          │
          ├─ SELECT  ──► db.execute_query() ──► agent.narrate_result() ──► UI
          │
          └─ WRITE   ──► Display SQL in UI ──► Wait for CONFIRM click
                                                    │
                                                    └─► db.execute_query() ──► UI
```

### Safety guardrails

- **Write confirmation:** any `INSERT / UPDATE / DELETE / DROP / TRUNCATE / ALTER` is surfaced to the user with the exact SQL and two buttons (Confirm / Cancel). Nothing is committed until the user explicitly clicks **CONFIRM**.
- **Connection pooling:** `pool_pre_ping=True` detects stale connections; `pool_recycle=1800` prevents MySQL's wait-timeout from killing idle connections.
- **History trimming:** only the last `MAX_HISTORY_TURNS` (default 20) turn pairs are sent to the LLM to stay within token limits.

---

## Switching to OpenAI

In `.env`:

```dotenv
LLM_PROVIDER=openai
OPENAI_API_KEY=sk-...
OPENAI_MODEL=gpt-4o
```

No code changes needed.