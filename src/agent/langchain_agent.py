"""LangChain tool-calling agent for financial risk analysis."""

import os
import threading
import time
import logging
import pandas as pd

from src.agent.prompts import SYSTEM_PROMPT, NO_DATA_MESSAGE
from src.agent.safety import check, annotate_response

logger = logging.getLogger(__name__)

last_tool_calls: list[str] = []

# Held while the heavy libraries are imported, see _import_libraries()
_import_lock = threading.Lock()

# Keywords that suggest a methodology/data-source question suitable for RAG
_RAG_KEYWORDS = (
    "what is", "how is", "how does", "explain", "define", "definition",
    "methodology", "formula", "calculation", "method", "approach", "human review",
    "where did", "data source", "data come from", "dataset", "sample",
    "safety", "rule", "policy", "limitation",
    "mcp", "architecture", "responsible", "eu ai", "act",
    "expected shortfall", "value-at-risk", "var", "drawdown", "volatility",
    "return", "log return",
)


def _is_rag_question(question: str) -> bool:
    q = question.lower()
    return any(kw in q for kw in _RAG_KEYWORDS)


def _has_api_key() -> bool:
    # Accept LLM_API_KEY (preferred) or ANTHROPIC_API_KEY for backward compatibility
    return bool(
        os.environ.get("LLM_API_KEY", "").strip()
        or os.environ.get("ANTHROPIC_API_KEY", "").strip()
    )


_RETRY_ATTEMPTS = 3
_RETRY_BASE_DELAY = 1.0   # seconds; doubles on each attempt


def _invoke_with_retry(executor, input_dict: dict) -> dict:
    """
    Invoke the agent executor with exponential backoff on transient
    APIConnectionError. Other errors (auth, rate-limit, model errors)
    are re-raised immediately without retrying.
    """
    import anthropic

    last_exc: Exception | None = None
    for attempt in range(1, _RETRY_ATTEMPTS + 1):
        try:
            return executor.invoke(input_dict)
        except anthropic.APIConnectionError as exc:
            last_exc = exc
            if attempt == _RETRY_ATTEMPTS:
                break
            delay = _RETRY_BASE_DELAY * (2 ** (attempt - 1))
            logger.warning(
                "APIConnectionError on attempt %d/%d: retrying in %.1fs: %s",
                attempt, _RETRY_ATTEMPTS, delay, exc,
            )
            time.sleep(delay)
        except Exception:
            raise   # non-connection errors: fail immediately

    raise last_exc  # type: ignore[misc]


def _build_agent():
    from langchain_anthropic import ChatAnthropic
    from langchain.agents import create_tool_calling_agent, AgentExecutor
    from langchain_core.prompts import ChatPromptTemplate
    from src.agent.tools import get_all_tools

    # Resolve API key from LLM_API_KEY (preferred) or ANTHROPIC_API_KEY
    api_key = (
        os.environ.get("LLM_API_KEY", "").strip()
        or os.environ.get("ANTHROPIC_API_KEY", "").strip()
    )
    llm = ChatAnthropic(
        model="claude-haiku-4-5",
        api_key=api_key,
        temperature=0,
        max_tokens=2048,
    )

    prompt = ChatPromptTemplate.from_messages([
        ("system", SYSTEM_PROMPT),
        ("human", "{input}"),
        ("placeholder", "{agent_scratchpad}"),
    ])

    tools = get_all_tools()
    agent = create_tool_calling_agent(llm, tools, prompt)
    return AgentExecutor(
        agent=agent,
        tools=tools,
        verbose=True,
        max_iterations=5,
        return_intermediate_steps=True,
    )


def run_agent(
    question: str,
    prices: pd.Series | None,
    dataset_label: str = "",
    confidence: float = 0.95,
    rolling_window: int = 21,
) -> dict:
    """
    Run the agent on a user question and return a structured response dict.
    prices should carry a DatetimeIndex so that tools can report dates.
    {
        "answer":      str,
        "tool_calls":  list[str],
        "rag_sources": list[str],
        "rag_chunks":  list[dict],
        "basis":       str,   # "calculation" | "rag" | "mixed" | "no_data" | "error"
        "error":       str | None,
    }
    """
    global last_tool_calls
    last_tool_calls = []

    if prices is None or len(prices) == 0:
        return {
            "answer": NO_DATA_MESSAGE,
            "tool_calls": [],
            "rag_sources": [],
            "rag_chunks": [],
            "basis": "no_data",
            "risk_category": "no_data",
            "human_review_required": False,
            "policy_tier": "",
            "confidence_note": "",
            "error": None,
        }

    # --- Safety check (deterministic: runs before LLM) ---
    decision = check(question)
    if not decision.allowed:
        return {
            "answer": decision.refusal_reason,
            "tool_calls": [],
            "rag_sources": [],
            "rag_chunks": [],
            "basis": "blocked",
            "risk_category": decision.risk_category.value,
            "human_review_required": False,
            "policy_tier": decision.policy_tier,
            "confidence_note": decision.confidence_note,
            "error": None,
        }

    _import_libraries()
    from src.agent.tools import set_context

    set_context(prices, dataset_label, confidence, rolling_window)

    # --- RAG retrieval (runs for methodology/data-source questions) ---
    rag_context = ""
    rag_sources: list[str] = []
    rag_chunks: list[dict] = []

    if _is_rag_question(question):
        try:
            from src.rag.retriever import retrieve_with_context
            rag_result = retrieve_with_context(question)
            if rag_result["found"]:
                rag_context = "\n\n" + rag_result["context"]
                rag_sources = rag_result["sources"]
                rag_chunks = rag_result["chunks"]
        except Exception as e:
            logger.warning("RAG retrieval failed: %s", e)

    try:
        executor = _build_agent()
        augmented_input = (
            f"Dataset loaded: {dataset_label} ({len(prices):,} observations).\n\n"
            f"Question: {question}"
            + rag_context
        )
        result = _invoke_with_retry(executor, {"input": augmented_input})
        raw_output = result.get("output", "")

        if isinstance(raw_output, list):
            answer = " ".join(
                block.get("text", "") if isinstance(block, dict) else str(block)
                for block in raw_output
            ).strip()
        else:
            answer = str(raw_output).strip()

        steps = result.get("intermediate_steps", [])
        tool_calls = []
        for step in steps:
            if isinstance(step, tuple) and len(step) == 2:
                action = step[0]
                if hasattr(action, "tool"):
                    tool_calls.append(action.tool)

        last_tool_calls = tool_calls

        if tool_calls and rag_sources:
            basis = "mixed"
        elif tool_calls:
            basis = "calculation"
        elif rag_sources:
            basis = "rag"
        else:
            basis = "reasoning"

        response = {
            "answer": answer,
            "tool_calls": tool_calls,
            "rag_sources": rag_sources,
            "rag_chunks": rag_chunks,
            "basis": basis,
            "error": None,
        }
        return annotate_response(response, decision)

    except Exception as e:
        logger.error("Agent error: %s", e, exc_info=True)
        return {
            "answer": f"The agent encountered an error: {e}",
            "tool_calls": [],
            "rag_sources": [],
            "rag_chunks": [],
            "basis": "error",
            "error": str(e),
        }


def api_key_available() -> bool:
    return _has_api_key()


def _import_libraries() -> None:
    """
    Import the heavy libraries, one thread at a time.

    A question can arrive while warm_up() is still importing. Importing the
    transformers package from two threads at once fails, and the answer would
    lose its documents, so the second thread waits here.
    """
    with _import_lock:
        import langchain.agents  # noqa: F401
        import langchain_anthropic  # noqa: F401
        import src.agent.tools  # noqa: F401
        try:
            import src.rag.retriever  # noqa: F401
        except Exception as e:
            logger.warning("Document retrieval is not available: %s", e)


def warm_up() -> None:
    """
    Load the slow parts of the agent (LLM client, embedding model, index).

    Runs in the background once the dashboard is on screen. A failure here is
    only logged: run_agent() handles the same problem when a question arrives.
    """
    try:
        _import_libraries()
        from src.rag import retriever

        retriever.warm_up()
    except Exception as e:
        logger.warning("Agent warm-up failed: %s", e)
