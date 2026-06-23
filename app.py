"""
app.py
------
Streamlit chat interface for the Text-to-SQL agent.

Session-state keys
──────────────────
  chat_messages        list[dict]   Displayed chat history (role + content)
  agent                SQLAgent     Live agent instance (holds LLM history)
  db                   DBManager    Database connection
  pending_sql          str|None     Write query awaiting confirmation
  pending_user_msg     str|None     The user message that triggered the write query
  schema_ready         bool         True once DB + agent are initialised
"""

from __future__ import annotations

import logging

import streamlit as st
import pandas as pd

import config
from db_manager import DBManager
from agent import SQLAgent, AgentResponse

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ──────────────────────────────────────────────────────────────────────────────
# Page setup
# ──────────────────────────────────────────────────────────────────────────────

st.set_page_config(
    page_title="Text-to-SQL Agent",
    page_icon="🗄️",
    layout="centered",
)

st.markdown("""
<style>
/* Tighter code blocks inside chat messages */
.stChatMessage pre { font-size: 0.82rem; }

/* Confirmation banner */
.confirm-box {
    background: #fff8e1;
    border-left: 4px solid #f9a825;
    border-radius: 6px;
    padding: 12px 16px;
    margin-bottom: 12px;
}
.confirm-box code {
    display: block;
    background: #f5f5f5;
    padding: 8px;
    border-radius: 4px;
    margin-top: 8px;
    font-size: 0.85rem;
    white-space: pre-wrap;
}
</style>
""", unsafe_allow_html=True)

# ──────────────────────────────────────────────────────────────────────────────
# Initialisation (runs once per session)
# ──────────────────────────────────────────────────────────────────────────────

def _initialise() -> None:
    """Connect to DB, load schema, boot agent — cached in session state."""
    if st.session_state.get("schema_ready"):
        return

    with st.spinner("Connecting to database…"):
        try:
            config.validate()
        except EnvironmentError as exc:
            st.error(f"**Configuration error:** {exc}")
            st.stop()

        db = DBManager()
        try:
            db.connect()
        except ConnectionError as exc:
            st.error(str(exc))
            st.stop()

        schema = db.get_schema()
        agent = SQLAgent(schema=schema)

    st.session_state.db = db
    st.session_state.agent = agent
    st.session_state.chat_messages = []
    st.session_state.pending_sql = None
    st.session_state.pending_user_msg = None
    st.session_state.schema_ready = True


_initialise()

db: DBManager = st.session_state.db
agent: SQLAgent = st.session_state.agent

# ──────────────────────────────────────────────────────────────────────────────
# Sidebar — schema viewer + controls
# ──────────────────────────────────────────────────────────────────────────────

with st.sidebar:
    st.title("🗄️ Text-to-SQL Agent")
    st.caption(
        f"**DB:** `{config.DB_NAME}` @ `{config.DB_HOST}`  \n"
        f"**LLM:** Ollama / `{config.OLLAMA_MODEL}`"
    )

    st.divider()

    with st.expander("📋 Database Schema", expanded=False):
        st.code(db.get_schema(), language="sql")

    if st.button("🗑️ Clear conversation", use_container_width=True):
        st.session_state.chat_messages = []
        st.session_state.agent = SQLAgent(schema=db.get_schema())
        st.session_state.pending_sql = None
        st.session_state.pending_user_msg = None
        st.rerun()

    st.divider()
    st.markdown(
        "**Tips:**\n"
        "- Ask in plain English.\n"
        "- Write queries need your confirmation.\n"
        "- Use pronouns naturally — the agent remembers context."
    )

# ──────────────────────────────────────────────────────────────────────────────
# Chat history rendering
# ──────────────────────────────────────────────────────────────────────────────

st.markdown("### 💬 Chat")

for msg in st.session_state.chat_messages:
    with st.chat_message(msg["role"]):
        # Render DataFrames stored as dict
        if isinstance(msg.get("data"), dict):
            st.write(msg["content"])
            df = pd.DataFrame(msg["data"]["rows"], columns=msg["data"]["columns"])
            st.dataframe(df, use_container_width=True)
        else:
            st.write(msg["content"])
        if msg.get("sql"):
            with st.expander("🔍 Generated SQL", expanded=False):
                st.code(msg["sql"], language="sql")

# ──────────────────────────────────────────────────────────────────────────────
# Pending write-query confirmation banner
# ──────────────────────────────────────────────────────────────────────────────

if st.session_state.pending_sql:
    st.markdown(
        f"""<div class="confirm-box">
        ⚠️ <strong>Confirm write operation</strong><br/>
        The agent wants to execute the following query:
        <code>{st.session_state.pending_sql}</code>
        </div>""",
        unsafe_allow_html=True,
    )

    col_confirm, col_cancel = st.columns([1, 1])
    with col_confirm:
        if st.button("✅ CONFIRM — Execute", type="primary", use_container_width=True):
            sql = st.session_state.pending_sql
            user_msg = st.session_state.pending_user_msg

            db_result = db.execute_query(sql)
            narrative = agent.narrate_result(
                user_message=user_msg,
                sql=sql,
                db_result=db_result,
            )

            st.session_state.chat_messages.append(
                {"role": "assistant", "content": narrative, "sql": sql}
            )
            st.session_state.pending_sql = None
            st.session_state.pending_user_msg = None
            st.rerun()

    with col_cancel:
        if st.button("❌ Cancel", use_container_width=True):
            cancel_msg = "Operation cancelled. No changes were made."
            agent.history.append(
                __import__("agent").Message(role="assistant", content=cancel_msg)
            )
            st.session_state.chat_messages.append(
                {"role": "assistant", "content": cancel_msg}
            )
            st.session_state.pending_sql = None
            st.session_state.pending_user_msg = None
            st.rerun()

# ──────────────────────────────────────────────────────────────────────────────
# Chat input
# ──────────────────────────────────────────────────────────────────────────────

user_input: str | None = st.chat_input(
    "Ask anything about your database…",
    disabled=bool(st.session_state.pending_sql),
)

if user_input:
    # Display user message immediately
    st.session_state.chat_messages.append({"role": "user", "content": user_input})

    with st.chat_message("user"):
        st.write(user_input)

    with st.chat_message("assistant"):
        with st.spinner("Thinking…"):
            response: AgentResponse = agent.process(user_input)

        if response.pending_confirmation:
            # Write query → don't execute, store for confirmation
            st.session_state.pending_sql = response.sql
            st.session_state.pending_user_msg = user_input

            preview = (
                f"I've generated a **write query** for you to review.\n\n"
                f"> {response.narrative}\n\n"
                f"Please confirm or cancel above."
            )
            st.write(preview)
            st.session_state.chat_messages.append(
                {"role": "assistant", "content": preview, "sql": response.sql}
            )

        elif response.sql:
            # SELECT → execute and narrate
            db_result = db.execute_query(response.sql)
            narrative = agent.narrate_result(
                user_message=user_input,
                sql=response.sql,
                db_result=db_result,
            )
            st.write(narrative)

            chat_entry: dict = {
                "role": "assistant",
                "content": narrative,
                "sql": response.sql,
            }

            # Attach a dataframe preview for SELECT results
            if db_result["success"] and not db_result["is_write"] and db_result["rows"]:
                df = pd.DataFrame(db_result["rows"], columns=db_result["columns"])
                st.dataframe(df, use_container_width=True)
                chat_entry["data"] = {
                    "rows": db_result["rows"],
                    "columns": db_result["columns"],
                }

            st.session_state.chat_messages.append(chat_entry)

        else:
            # Conversational / no SQL
            st.write(response.narrative)
            st.session_state.chat_messages.append(
                {"role": "assistant", "content": response.narrative}
            )

    st.rerun()