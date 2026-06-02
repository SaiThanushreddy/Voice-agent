import json
import logging
import os
import re
from typing import Optional

from openai import OpenAI
from semantic_router import Route
from semantic_router.encoders import OpenAIEncoder
from semantic_router.routers import SemanticRouter

from app.config import settings
from app.models import RouteDecision, RouteType
from app.drug_utils import find_drugs_in_text

logger = logging.getLogger(__name__)

ROUTER_MODE = os.getenv("ROUTER_MODE", "semantic")

_SQL_UTTERANCES = [
    "What were total sales in 2014?",
    "Which drug sold the most last year?",
    "Compare ibuprofen and aspirin sales in March",
    "What was the revenue trend for paracetamol?",
    "Show me the top 5 drugs by monthly sales",
    "How did diclofenac perform in Q2 2019?",
    "What month had the highest total sales?",
    "Sales growth for sleeping pills year over year",
    "Rank drugs by units sold in January 2020",
    "Average daily sales for each drug in 2018",
    "Total ibuprofen sales in 2019",
    "Monthly sales comparison 2018 vs 2019",
    "What was the best-selling drug in 2015?",
    "Which drug had the lowest sales in 2016?",
    "what is the monthly average sales for diclofenac",
    "sales numbers for paracetamol in 2020",
    "how many units did aspirin sell",
    "show me the revenue for ibuprofen",
]

_RAG_UTTERANCES = [
    "What are ibuprofen side effects?",
    "What is aspirin used for?",
    "Composition of paracetamol",
    "Who manufactures cetirizine?",
    "Tell me about diazepam contraindications",
    "Is salbutamol safe during pregnancy?",
    "Mechanism of action for diclofenac",
    "Drug interactions with ibuprofen",
    "Clinical properties of sleeping pills",
    "Adverse effects of long term aspirin use",
    "What does paracetamol treat?",
    "Side effects of ibuprofen",
    "How does aspirin work?",
    "What is the recommended dosage for cetirizine?",
    "Tell me about ibuprofen safety",
    "tell me about diclofenac",
    "what can you tell me about paracetamol",
    "information about aspirin",
]

_HYBRID_UTTERANCES = [
    "Which drug sold the most and what are its side effects?",
    "Compare diclofenac sales with its clinical indications",
    "Best selling anti inflammatory and its contraindications",
    "Top drug by revenue and its manufacturer information",
    "Most prescribed drug in 2019 and what it treats",
    "Which painkiller had highest revenue and what are its risks?",
    "Show me ibuprofen sales and its mechanism of action",
    "What drug has the most adverse events and how much did it sell?",
    "Compare sales of aspirin with its clinical uses",
    "Which drug is safest according to side effects and also had high sales?",
]

_HEURISTIC_CONFIDENCE_THRESHOLD = 0.50

_SQL_STRONG = {
    "total sales": 0.55, "monthly sales": 0.55, "revenue": 0.50,
    "units sold": 0.55, "best-selling": 0.50, "best selling": 0.50,
    "highest sales": 0.50, "lowest sales": 0.50, "average sales": 0.50,
}
_SQL_MEDIUM = {
    "sales": 0.25, "sold": 0.20, "revenue": 0.20, "rank": 0.20,
    "trend": 0.20, "growth": 0.20, "compare": 0.15,
}
_SQL_WEAK = {
    "how many": 0.10, "how much": 0.10, "most": 0.10, "top": 0.10,
}
_SQL_SUPERLATIVES = [
    "most", "least", "best", "worst", "highest", "lowest",
    "biggest", "smallest", "top", "bottom",
]
_ALL_SQL_KEYWORDS = (
    list(_SQL_STRONG.keys()) + list(_SQL_MEDIUM.keys()) + list(_SQL_WEAK.keys())
)

_RAG_STRONG = {
    "side effects": 0.55, "contraindications": 0.55, "mechanism of action": 0.55,
    "dosage": 0.55, "manufacturer": 0.50, "used for": 0.50,
}
_RAG_MEDIUM = {
    "composition": 0.35, "safety": 0.30, "pregnancy": 0.35,
    "adverse": 0.30, "interactions": 0.35, "treat": 0.25,
}
_RAG_WEAK = {
    "what is": 0.10, "tell me about": 0.15, "information": 0.10,
}
_ALL_RAG_KEYWORDS = (
    list(_RAG_STRONG.keys()) + list(_RAG_MEDIUM.keys()) + list(_RAG_WEAK.keys())
)

_COMPARISON_PATTERN = re.compile(r"\b(?:compare|vs|versus|against)\b", re.IGNORECASE)
_YEAR_PATTERN = re.compile(r"\b(20[0-2]\d|19[89]\d)\b")
_TEMPORAL_PATTERNS = [
    re.compile(r"\b(q[1-4]|quarter\s?[1-4])\b", re.IGNORECASE),
    re.compile(r"\b(last|this|next)\s+(year|month|quarter|week)\b", re.IGNORECASE),
    re.compile(r"\b(year over year|yoy|month over month|mom)\b", re.IGNORECASE),
    re.compile(r"\b(daily|monthly|yearly|quarterly|annual)\b", re.IGNORECASE),
]
_MONTHS = [
    "january", "february", "march", "april", "may", "june",
    "july", "august", "september", "october", "november", "december",
]
_NUMBER_PATTERN = re.compile(r"\b\d+\b")
_CLINICAL_QUESTION_PATTERNS = [
    re.compile(r"\bwhat\s+(does|is)\b.*\b(used\s+for|treat|indicated)\b", re.IGNORECASE),
    re.compile(r"\b(is\s+it\s+safe|can\s+(?:you|i)\s+take)\b", re.IGNORECASE),
    re.compile(r"\bwhat\s+are\s+(?:the\s+)?(?:side\s+effects|risks|contraindications)\b", re.IGNORECASE),
]

ROUTING_SYSTEM_PROMPT = (
    "You are a pharmaceutical query router. Classify the user's question "
    "into one of these categories:\n\n"
    "- 'sql': The question is about drug sales data, revenue, units sold, "
    "rankings, comparisons, or trends over time.\n"
    "- 'rag': The question is about drug properties, side effects, "
    "composition, manufacturer, contraindications, or clinical information.\n"
    "- 'hybrid': The question asks about both sales/numbers AND drug "
    "information/side effects in the same query.\n\n"
    "Respond with a JSON object: "
    '{"route": "sql|rag|hybrid", "confidence": 0.0-1.0, '
    '"reasoning": "brief explanation", "refined_question": "...").'
)

ROUTING_JSON_SCHEMA = {
    "type": "json_schema",
    "json_schema": {
        "name": "route_decision",
        "strict": True,
        "schema": {
            "type": "object",
            "properties": {
                "route": {"type": "string", "enum": ["sql", "rag", "hybrid"]},
                "confidence": {"type": "number", "minimum": 0.0, "maximum": 1.0},
                "reasoning": {"type": "string"},
                "refined_question": {"type": "string"},
            },
            "required": ["route", "confidence", "reasoning", "refined_question"],
            "additionalProperties": False,
        },
    },
}

HYBRID_SUBQUERY_SCHEMA = {
    "type": "json_schema",
    "json_schema": {
        "name": "hybrid_subqueries",
        "strict": True,
        "schema": {
            "type": "object",
            "properties": {
                "sql_subquery": {"type": "string"},
                "rag_subquery": {"type": "string"},
            },
            "required": ["sql_subquery", "rag_subquery"],
            "additionalProperties": False,
        },
    },
}

_ROUTE_NAME_MAP: dict[str, RouteType] = {
    "sql": RouteType.SQL,
    "rag": RouteType.RAG,
    "hybrid": RouteType.HYBRID,
}

_semantic_router: Optional[SemanticRouter] = None


def _get_semantic_router() -> SemanticRouter:
    global _semantic_router
    if _semantic_router is not None:
        return _semantic_router

    encoder = OpenAIEncoder(
        openai_api_key=settings.openai_api_key,
        name=settings.embedding_model,
    )
    routes = [
        Route(name="sql", utterances=_SQL_UTTERANCES),
        Route(name="rag", utterances=_RAG_UTTERANCES),
        Route(name="hybrid", utterances=_HYBRID_UTTERANCES),
    ]
    _semantic_router = SemanticRouter(
        encoder=encoder,
        routes=routes,
        auto_sync="local",
    )
    return _semantic_router


class QueryRouter:
    def __init__(self):
        self.client = OpenAI(api_key=settings.openai_api_key)
        self.routing_model = getattr(settings, "routing_model", "gpt-4.1-mini")
        self._mode = ROUTER_MODE

        self.semantic_hits = 0
        self.semantic_misses = 0
        self.heuristic_hits = 0
        self.heuristic_misses = 0

    def _semantic_route(self, user_query: str) -> Optional[RouteDecision]:
        router = _get_semantic_router()
        try:
            result = router(user_query)
        except Exception as e:
            logger.warning("SemanticRouter call failed: %s", e)
            self.semantic_misses += 1
            return None

        if result is None:
            self.semantic_misses += 1
            return None
        chosen = result.name if result.name else None
        if chosen is None:
            self.semantic_misses += 1
            return None

        route_type = _ROUTE_NAME_MAP.get(chosen)
        if route_type is None:
            self.semantic_misses += 1
            return None

        confidence = 0.85
        if hasattr(result, "similarity_score") and result.similarity_score is not None:
            confidence = float(result.similarity_score)

        self.semantic_hits += 1
        return RouteDecision(
            route=route_type,
            confidence=confidence,
            reasoning=(
                f"Semantic router matched '{chosen}' "
                f"(confidence={confidence:.2f})"
            ),
            refined_question=user_query,
        )

    def _gpt_route(
        self,
        user_query: str,
        inferred_drugs: list[str],
        conversation_context: str = "",
    ) -> RouteDecision:
        fuzzy_hint = ""
        if inferred_drugs:
            fuzzy_hint = (
                "\nFuzzy drug matching found these drug names in the query: "
                f"{', '.join(inferred_drugs)}. "
                "Use these as the canonical drug names even if the user "
                "typed them differently."
            )

        messages = [{
            "role": "system",
            "content": ROUTING_SYSTEM_PROMPT + fuzzy_hint,
        }]

        has_context = (
            conversation_context
            and conversation_context != "(No previous conversation.)"
        )
        if has_context:
            messages.append({
                "role": "system",
                "content": (
                    "PREVIOUS CONVERSATION CONTEXT:\n"
                    f"{conversation_context}\n\n"
                    "INSTRUCTIONS: The user may be asking a FOLLOW-UP question. "
                    "If the question is vague (e.g., 'what about the sales?', "
                    "'and side effects?'), use the previous context to infer "
                    "what drug or topic they're referring to."
                ),
            })

        messages.append({"role": "user", "content": user_query})

        content = "{}"
        try:
            response = self.client.chat.completions.create(
                model=self.routing_model,
                messages=messages,
                response_format=ROUTING_JSON_SCHEMA,
                temperature=0,
                timeout=2.0,
            )
            content = response.choices[0].message.content or "{}"
            route_data = json.loads(content)
        except (json.JSONDecodeError, TypeError, KeyError) as e:
            logger.error(
                "GPT router returned malformed JSON for query '%s': %s. "
                "Content: %s. Defaulting to GENERAL.",
                user_query[:80], e, content,
            )
            return RouteDecision(
                route=RouteType.GENERAL,
                confidence=0.3,
                reasoning=f"GPT returned malformed JSON, defaulting to general: {e}",
                refined_question=user_query,
            )
        except Exception as e:
            if isinstance(e, (KeyboardInterrupt, SystemExit)):
                raise
            logger.error(
                "GPT routing call failed for query '%s': %s. Defaulting to GENERAL.",
                user_query[:80], e,
            )
            return RouteDecision(
                route=RouteType.GENERAL,
                confidence=0.3,
                reasoning=f"GPT routing call failed: {e}",
                refined_question=user_query,
            )

        route_name = route_data.get("route", "rag")
        confidence = route_data.get("confidence", 0.8)
        reasoning = route_data.get("reasoning", "")
        refined = route_data.get("refined_question", user_query)

        route_type = _ROUTE_NAME_MAP.get(route_name, RouteType.GENERAL)

        logger.info(
            "GPT router: route=%s confidence=%.2f reasoning='%s'",
            route_name, confidence, reasoning[:120],
        )

        return RouteDecision(
            route=route_type,
            confidence=confidence,
            reasoning=reasoning or f"GPT-4.1-mini routed to {route_name}",
            refined_question=refined,
        )

    def route(
        self, user_query: str, conversation_context: str = ""
    ) -> RouteDecision:
        drug_matches = find_drugs_in_text(user_query, threshold=70)
        inferred_drugs = [d[0] for d in drug_matches[:5]]

        has_context = (
            conversation_context
            and conversation_context != "(No previous conversation.)"
        )

        if self._mode == "heuristic":
            if not has_context:
                decision = self._heuristic_route_legacy(user_query, drug_matches)
                if decision is not None:
                    decision.rag_drug_names = inferred_drugs
                    return decision
            decision = self._gpt_route(
                user_query, inferred_drugs, conversation_context
            )
            if not decision.rag_drug_names:
                decision.rag_drug_names = inferred_drugs
            return decision

        if not has_context:
            decision = self._semantic_route(user_query)
            if decision is not None:
                decision.rag_drug_names = inferred_drugs
                logger.debug(
                    "Tier 1 hit: route=%s confidence=%.2f",
                    decision.route.value, decision.confidence,
                )
                return decision

        logger.info(
            "Tier 2 fallback: has_context=%s query='%s'",
            has_context, user_query[:80],
        )
        decision = self._gpt_route(user_query, inferred_drugs, conversation_context)
        if not decision.rag_drug_names:
            decision.rag_drug_names = inferred_drugs
        return decision

    def get_hybrid_subqueries(self, user_query: str) -> tuple[str, str]:
        messages = [
            {"role": "system", "content": ROUTING_SYSTEM_PROMPT},
            {"role": "user", "content": (
                "Split this question into its sales (SQL) and drug information "
                "(RAG) parts:\n\n{query}\n\n"
                "Return JSON with 'sql_subquery' and 'rag_subquery'."
            ).format(query=user_query)},
        ]

        try:
            response = self.client.chat.completions.create(
                model=self.routing_model,
                messages=messages,
                response_format=HYBRID_SUBQUERY_SCHEMA,
                temperature=0,
                timeout=2.0,
            )
            content = response.choices[0].message.content or "{}"
            args = json.loads(content)
        except (json.JSONDecodeError, TypeError) as e:
            logger.warning(
                "Hybrid subquery split returned malformed JSON: %s. "
                "Using raw query for both halves.", e,
            )
            return user_query, user_query

        sql_sub = args.get("sql_subquery", user_query)
        rag_sub = args.get("rag_subquery", user_query)
        return sql_sub, rag_sub

    def _heuristic_route_legacy(
        self, user_query: str, drug_matches: list
    ) -> Optional[RouteDecision]:
        query_lower = user_query.lower().strip()
        sql_score = 0.0
        rag_score = 0.0
        sql_reasons: list[str] = []
        rag_reasons: list[str] = []

        for kw, weight in _SQL_STRONG.items():
            if kw in query_lower:
                sql_score += weight
                sql_reasons.append(kw)
        for kw, weight in _SQL_MEDIUM.items():
            if kw in query_lower:
                sql_score += weight
                sql_reasons.append(kw)
        for kw, weight in _SQL_WEAK.items():
            if kw in query_lower:
                sql_score += weight
                sql_reasons.append(kw)

        for kw, weight in _RAG_STRONG.items():
            if kw in query_lower:
                rag_score += weight
                rag_reasons.append(kw)
        for kw, weight in _RAG_MEDIUM.items():
            if kw in query_lower:
                rag_score += weight
                rag_reasons.append(kw)
        for kw, weight in _RAG_WEAK.items():
            if kw in query_lower:
                rag_score += weight
                rag_reasons.append(kw)

        has_superlative = any(s in query_lower for s in _SQL_SUPERLATIVES)
        has_any_sql_kw = any(kw in query_lower for kw in _ALL_SQL_KEYWORDS)

        if has_superlative and has_any_sql_kw:
            sql_score += 0.40
            sql_reasons.append("superlative")

        has_comparison = bool(_COMPARISON_PATTERN.search(user_query))
        if has_comparison:
            sql_score += 0.25
            sql_reasons.append("comparison")

        has_year = bool(_YEAR_PATTERN.search(user_query))
        if has_year:
            sql_score += 0.30
            sql_reasons.append("year_ref")

        has_temporal = any(p.search(query_lower) for p in _TEMPORAL_PATTERNS)
        if has_temporal:
            sql_score += 0.25
            sql_reasons.append("temporal")

        has_month = any(m in query_lower for m in _MONTHS)
        if has_month:
            sql_score += 0.25
            sql_reasons.append("month_ref")

        has_number = bool(_NUMBER_PATTERN.search(user_query)) and not has_year
        if has_number:
            sql_score += 0.10
            sql_reasons.append("number")

        has_drug_names = len(drug_matches) > 0
        if has_drug_names:
            sql_score += 0.20
            rag_score += 0.20
            rag_reasons.append("drug_name")

        has_clinical_pattern = any(p.search(query_lower) for p in _CLINICAL_QUESTION_PATTERNS)
        if has_clinical_pattern:
            if has_drug_names:
                rag_score += 0.20
                rag_reasons.append("clinical_question")
            elif not has_superlative:
                rag_score += 0.10

        has_clinical_kw = any(kw in query_lower for kw in _ALL_RAG_KEYWORDS)
        if has_drug_names and has_clinical_kw:
            rag_score += 0.35
            rag_reasons.append("drug+clinical")

        has_sql_kw = any(kw in query_lower for kw in _ALL_SQL_KEYWORDS)
        if has_drug_names and has_sql_kw:
            sql_score += 0.20
            sql_reasons.append("drug+sql")

        if has_drug_names and len(query_lower.split()) <= 4 and not has_sql_kw:
            rag_score += 0.15
            rag_reasons.append("short_drug_query")

        has_any_sql_signal = (
            has_any_sql_kw or has_superlative or has_comparison
            or has_year or has_month or has_number
        )
        if rag_score >= 0.40 and not has_any_sql_signal:
            rag_score = max(rag_score, 0.85)
            rag_reasons.append("pure_rag_signal")

        sql_score = min(sql_score, 1.0)
        rag_score = min(rag_score, 1.0)

        hybrid_score = 0.0
        if sql_score >= 0.35 and rag_score >= 0.35:
            if sql_score >= 0.50 and rag_score >= 0.50:
                hybrid_score = 0.95
            elif sql_score >= 0.35 and rag_score >= 0.35:
                hybrid_score = 0.88

        scores = {
            RouteType.SQL: sql_score,
            RouteType.RAG: rag_score,
            RouteType.HYBRID: hybrid_score,
        }
        best_route = max(scores, key=scores.get)
        best_score = scores[best_route]

        if best_score < _HEURISTIC_CONFIDENCE_THRESHOLD:
            self.heuristic_misses += 1
            return None

        self.heuristic_hits += 1

        if best_route == RouteType.SQL:
            reasoning = (
                f"Heuristic SQL route (score={best_score:.2f}): "
                f"signals=[{', '.join(sql_reasons[:6])}]"
            )
        elif best_route == RouteType.RAG:
            reasoning = (
                f"Heuristic RAG route (score={best_score:.2f}): "
                f"signals=[{', '.join(rag_reasons[:6])}]"
            )
        else:
            reasoning = (
                f"Heuristic HYBRID route (score={best_score:.2f}): "
                f"sql_signals=[{', '.join(sql_reasons[:3])}], "
                f"rag_signals=[{', '.join(rag_reasons[:3])}]"
            )

        return RouteDecision(
            route=best_route,
            confidence=best_score,
            reasoning=reasoning,
            refined_question=user_query,
        )
