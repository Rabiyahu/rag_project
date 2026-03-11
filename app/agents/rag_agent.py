"""
app/agents/rag_agent.py
========================
LangChain RAG agent using langgraph create_react_agent.
Redis checkpointer saves conversation history automatically.
PostgreSQL saves messages permanently.
"""
from typing import Tuple, List

from langchain_groq import ChatGroq
from langchain_core.tools import tool
from langchain_core.messages import SystemMessage
from langchain_core.runnables.history import RunnableWithMessageHistory
from langchain_community.chat_message_histories import RedisChatMessageHistory
from langgraph.prebuilt import create_react_agent

from app.core.config import settings
from app.agents.vector_db import vector_db


# ── LLM ───────────────────────────────────────────────────────

def get_llm() -> ChatGroq:
    """Build LLM from .env settings."""
    return ChatGroq(
        api_key     = settings.GROQ_API_KEY,
        model       = settings.GROQ_MODEL,
        temperature = 0,
        max_tokens  = 1024,
    )


# ── Tools ──────────────────────────────────────────────────────

@tool
def search_records(query: str) -> str:
    """
    Search patient medical records for relevant information.
    Use this to find allergies, medications, lab results,
    diagnoses, vitals, or any other medical data.
    Input should be a clear search query.
    """
    results = vector_db.search(query, top_k=5)
    if not results:
        return "No relevant records found."
    return "\n\n---\n\n".join(
        f"[{m['patient']} - {m['section']}]\n{c}"
        for c, m, _ in results
    )


@tool
def list_patients() -> str:
    """
    List all available patients in the system.
    Use this first when you are not sure which patients exist
    or when asked to compare patients.
    """
    if not vector_db.metadata:
        return "No patients available."
    patients = list({m["patient"] for m in vector_db.metadata})
    return f"Available patients: {', '.join(patients)}"


# ── Tools List ─────────────────────────────────────────────────

tools = [search_records, list_patients]


# ── System Prompt ──────────────────────────────────────────────
# langgraph's create_react_agent takes a system prompt string
# not a ChatPromptTemplate — this is the key difference from old langchain

SYSTEM_PROMPT = """You are a medical records assistant.
Answer questions about patients using ONLY the tools provided.
Never make up medical information.
Always mention which patient you are referring to.
If information is not found say: "This information is not in the records."
Be precise with medical values like lab results, dosages, and vitals."""


# ── Redis Checkpointer ─────────────────────────────────────────

def get_redis_history(session_id: str) -> RedisChatMessageHistory:
    """
    Redis checkpointer — auto saves and loads conversation per session.
    Data is also saved permanently to PostgreSQL in the chat route.
    """
    return RedisChatMessageHistory(
        session_id = session_id,
        url        = settings.REDIS_URL,
        ttl        = None,   # permanent — never expires
    )


# ── Create Agent ───────────────────────────────────────────────
# langgraph's create_react_agent:
# - takes model, tools, and prompt (system message string)
# - returns a compiled graph that acts as executor directly
# - NO need for AgentExecutor wrapper — that's the old langchain way

_agent = create_react_agent(
    model  = get_llm(),
    tools  = tools,
    prompt = SYSTEM_PROMPT,
)


# ── Agent with Redis History ───────────────────────────────────

_agent_with_history = RunnableWithMessageHistory(
    _agent,
    get_redis_history,
    input_messages_key   = "messages",
    history_messages_key = "history",
)


# ── Main Run Function ──────────────────────────────────────────

def run_agent(question: str, session_id: str) -> Tuple[str, List[str]]:
    """
    Run RAG agent:
    1. Agent decides to call list_patients or search_records
    2. Agent searches vector DB via tools
    3. Redis checkpointer auto loads/saves history
    4. Returns (answer, list of patient sources)
    """
    try:
        response = _agent_with_history.invoke(
            {"messages": [{"role": "user", "content": question}]},
            config={"configurable": {"session_id": session_id}},
        )

        # langgraph returns messages list — last message is the final answer
        messages = response.get("messages", [])
        answer   = messages[-1].content if messages else "No answer generated."

        # Extract patient sources from all tool call results
        sources = []
        for msg in messages:
            content = str(getattr(msg, "content", ""))
            for meta in vector_db.metadata:
                if meta["patient"].lower() in content.lower():
                    sources.append(meta["patient"])
        sources = list(set(sources))

        return answer, sources

    except Exception as e:
        return f"Agent error: {str(e)}", []