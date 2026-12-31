"""The plan stands before any document is read, so no document can change it (rule S5)."""

from __future__ import annotations

import datetime as dt
import re
from typing import Any

from langchain_core.runnables import RunnableConfig

from gdelt_intel.agent import biggest, replies
from gdelt_intel.agent.state import AgentDeps, AgentState, extract_deps
from gdelt_intel.agent.steps.common import effective_ref_date, emit
from gdelt_intel.retrieval.exact import extract_identifiers
from gdelt_intel.retrieval.query_parser import parse_query_filters

_NEWS_RE = re.compile(r"\b(?:happened|news|headlines?|protests?|strikes?)\b", re.IGNORECASE)
#: "How many stories about Peru do you have in total?" asks for all of them, and not for a week
WHOLE_TIME = re.compile(
    r"\b(?:in total|altogether|overall|all in all|so far|ever"
    r"|(?:do|does) (?:you|we|it|the demo) have)\b",
    re.IGNORECASE,
)
_MONTH_NAMES_RE = re.compile(
    r"\b(january|february|april|june|july|august|september|october|november|december)\b"
)


def _asks_for_both(intent: dict[str, Any], deps: AgentDeps) -> bool:
    """The news of a place, and what the own files say about it: "South Korea, our sites"."""
    return (
        intent.get("task") in {"timeline", "lookup"}
        and intent.get("about") == "both"
        and not intent.get("sub_queries")
        and deps.auth_ctx.tenant_id != "global_public"
    )


def _filters_of_part(
    part: str, *, today: dt.date, since: tuple[str | None, str | None], max_days: int
) -> dict[str, Any]:
    """The place and time that one part of a question names. A part with a place and no time is
    about the news, so it gets the time of the whole question. At most `max_days`: the tool server
    refuses more, and the visitor would read that something is broken."""
    own = parse_query_filters(part, reference_date=today)
    found: dict[str, Any] = {}
    if own.countries:
        found["countries"] = own.countries[:5]
    if own.date_from and own.date_to:
        first, last = clamp_date_window(
            own.date_from.isoformat(), own.date_to.isoformat(), max_days=max_days, today=today
        )
        found |= {"date_from": first, "date_to": last}
    elif own.countries and since[0] and since[1]:
        found |= {"date_from": since[0], "date_to": since[1]}
    return found


def clamp_date_window(
    date_from: str | None,
    date_to: str | None,
    *,
    max_days: int,
    today: dt.date | None = None,
) -> tuple[str | None, str | None]:
    """At most `max_days`, the latest ones. With `today`, days to come don't count as days."""
    if not date_from and not date_to:
        return None, None
    try:
        df = dt.date.fromisoformat(date_from) if date_from else dt.date.fromisoformat(str(date_to))
        dt_end = dt.date.fromisoformat(date_to) if date_to else df
    except ValueError:
        return None, None
    if dt_end < df:
        df, dt_end = dt_end, df
    if today is not None and df <= today < dt_end:
        dt_end = today
    if (dt_end - df).days > max_days:
        df = dt_end - dt.timedelta(days=max_days)
    return df.isoformat(), dt_end.isoformat()


async def plan_tools_node(state: AgentState, config: RunnableConfig) -> dict[str, Any]:
    """Deterministically plan all MCP tool calls BEFORE any retrieved text is read (S5)."""
    deps = extract_deps(config)
    await emit(deps, "STEP_STARTED", stepName="plan_tools")
    intent = state.get("intent") or {}
    question = str(state.get("question", "")).strip()
    task = str(intent.get("task", "lookup"))
    query_text = str(intent.get("query_rewrite") or question)[:512]
    today = effective_ref_date(deps)
    df, dt_end = clamp_date_window(
        intent.get("date_from"),
        intent.get("date_to"),
        max_days=deps.settings.mcp_max_window_days,
        today=today,
    )
    countries = [
        str(c).strip().upper()
        for c in (intent.get("countries") or [])
        if isinstance(c, str) and len(c.strip()) == 2
    ][:5]
    source_types = [
        str(st) for st in (intent.get("source_types") or []) if st in {"gdelt_event", "tenant_doc"}
    ][:2]

    apart = [sq for sq in (intent.get("sub_queries") or []) if str(sq).strip()]
    if (
        task == "timeline"
        and intent.get("about") == "both"
        and len(apart) >= 2
        and deps.auth_ctx.tenant_id != "global_public"
    ):
        # "What happened in Mexico, and which of our rules apply there?" A list of dates has no
        # place for a rule, and so that half was never searched for.
        task = "lookup"
        intent = {**intent, "task": task}

    if deps.own_document is not None and task == "timeline":
        # A list of dates has no place for a document without one, and "What changes next year?" may
        # well be about the visitor's own. So then a question like that is searched for like others.
        task = "lookup"
        intent = {**intent, "task": task}

    plan: list[dict[str, Any]] = []
    flags = dict(state.get("flags") or {})
    #: One count for each country: a sum would hide the others, and the first alone did.
    places: list[str | None] = [*countries[:3]] or [None]
    if (
        task in {"metrics", "timeline"}
        and deps.own_document is None
        and replies.before_the_news(dt_end, await replies.news_from_to(deps))
    ):
        # Other days would be found, and somebody who asked about June got the news of November.
        await emit(deps, "STEP_FINISHED", stepName="plan_tools")
        return {"plan": [], "intent": intent}
    in_english = not flags.get("asked_in_their_language")  # code writes English only
    if deps.own_document is None and in_english and biggest.is_asked_for(question):
        # Without days of its own the question means all of them, whatever Claude read in it
        days = biggest.days_asked_for(question, today) or await replies.news_from_to(deps)
        most = dt.timedelta(days=deps.settings.mcp_max_window_days)
        first, last = days or (today - dt.timedelta(days=14), today)
        intent = {**intent, "task": "timeline"}
        flags["asks_for_the_biggest"] = True
        since, until = max(first, last - most).isoformat(), last.isoformat()
        for country in places:
            count: dict[str, Any] = {"date_from": since, "date_to": until, "group_by": "day"}
            count |= {"limit": 31} | ({"country": country} if country else {})
            plan.append({"name": "query_event_metrics", "arguments": count})
    elif task == "metrics":
        lookback = min(6, deps.settings.mcp_max_window_days)
        m_dt = dt_end or today.isoformat()
        m_df = df or (today - dt.timedelta(days=lookback)).isoformat()
        if not df and WHOLE_TIME.search(question) and (span := await replies.news_from_to(deps)):
            # The tool refuses a longer time than this, and then nothing would be counted at all
            most = dt.timedelta(days=deps.settings.mcp_max_window_days)
            m_df = max(span[0], dt.date.fromisoformat(m_dt) - most).isoformat()
        months = set(_MONTH_NAMES_RE.findall(question.lower()))
        for country in places:
            args: dict[str, Any] = {
                "date_from": m_df,
                "date_to": m_dt,
                "group_by": "month" if len(months) > 1 else "day" if country else "country",
                "limit": 31,
            }
            if country:
                args["country"] = country
            if intent.get("root_code"):
                args["root_code"] = intent["root_code"]
            plan.append({"name": "query_event_metrics", "arguments": args})
    elif countries and not extract_identifiers(question) and _asks_for_both(intent, deps):
        about: dict[str, Any] = {"query": query_text, "countries": countries, "top_k": 10}
        news: dict[str, Any] = about | {"source_types": ["gdelt_event"]}
        if df and dt_end:
            news |= {"date_from": df, "date_to": dt_end}
        for hop, args in enumerate((about | {"source_types": ["tenant_doc"]}, news), start=1):
            plan.append({"name": "hybrid_search", "arguments": args, "hop_id": f"hop_{hop}"})
        # Not a list of dates: the date of a memo would pass for the day its rule began.
        intent = {**intent, "task": "lookup"}
    elif task == "timeline":
        lookback = min(14, deps.settings.mcp_max_window_days)
        t_df = df or (today - dt.timedelta(days=lookback)).isoformat()
        t_dt = dt_end or today.isoformat()
        for country in places:
            t_args: dict[str, Any] = {
                "date_from": t_df,
                "date_to": t_dt,
                "group_by": "day",
                "limit": 31,
            }
            if country:
                t_args["country"] = country
            if intent.get("root_code"):
                t_args["root_code"] = intent["root_code"]
            plan.append({"name": "query_event_metrics", "arguments": t_args})
    elif (
        task == "compare"
        or len([sq for sq in (intent.get("sub_queries") or []) if str(sq).strip()]) >= 2
    ):
        sub_queries = [str(sq)[:512] for sq in (intent.get("sub_queries") or []) if str(sq).strip()]
        if not sub_queries and len(countries) >= 2:
            sub_queries = [f"{query_text} {cc}"[:512] for cc in countries[:2]]
        if sub_queries:
            for idx, sq in enumerate(sub_queries[:2]):
                s_args: dict[str, Any] = {"query": sq, "top_k": 10}
                of_country = idx < len(countries) and sq.endswith(f"({countries[idx]})")
                if extract_identifiers(sq) or of_country:
                    if df and dt_end:
                        s_args["date_from"] = df
                        s_args["date_to"] = dt_end
                    if len(countries) >= 2 and idx < len(countries):
                        s_args["countries"] = [countries[idx]]
                    elif countries:
                        s_args["countries"] = countries
                else:
                    # Each part has its own place and time. The strikes "right now" mustn't hide
                    # the rule that was written a month ago.
                    s_args |= _filters_of_part(
                        sq,
                        today=today,
                        since=(df, dt_end),
                        max_days=deps.settings.mcp_max_window_days,
                    )
                    if _NEWS_RE.search(sq):
                        s_args["source_types"] = ["gdelt_event"]
                plan.append(
                    {
                        "name": "hybrid_search",
                        "arguments": s_args,
                        "hop_id": f"hop_{idx + 1}",
                        "sub_query": sq,
                    }
                )

    if not plan:
        h_args: dict[str, Any] = {
            "query": query_text or question[:512],
            "top_k": min(deps.settings.mcp_max_top_k, 20),
        }
        if df and dt_end:
            h_args["date_from"] = df
            h_args["date_to"] = dt_end
        if countries:
            h_args["countries"] = countries
        if source_types:
            h_args["source_types"] = source_types
        plan.append({"name": "hybrid_search", "arguments": h_args})

    if deps.own_document is not None and all(p["name"] != "hybrid_search" for p in plan):
        # "How many jobs go in March?" is counted in the news, but it may stand in the document. All
        # that matters here is that there is one. Nothing in it has been read yet (rule S5).
        plan.append({"name": "hybrid_search", "arguments": {"query": query_text, "top_k": 5}})

    flags["planned_tools"] = [p["name"] for p in plan]
    await emit(deps, "STEP_FINISHED", stepName="plan_tools")
    return {"plan": plan, "flags": flags, "intent": intent}
