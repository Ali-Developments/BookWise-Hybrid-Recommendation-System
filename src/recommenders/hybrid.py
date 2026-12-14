"""Hybrid recommendation engine (Phase 08).

One request interface over the project's recommenders:

    request validation -> scenario routing -> candidate generation ->
    deduplication -> knowledge constraint filtering -> fusion ->
    deterministic final ranking -> history exclusion -> explanations ->
    documented fallback.

Components (each optional, one instance per family - the caller chooses the
explicit or implicit variant):

    ``collaborative``          Phase 06 item-based CF
    ``matrix_factorization``   Phase 07 explicit SGD or implicit HKV ALS
    ``content``                Phase 05 TF-IDF content filtering
    ``knowledge``              Phase 04 constraint-driven recommender
    ``demographic``            Phase 03 cohort recommender
    ``popularity``             any model exposing ``popularity()``; when it is
                               not given, ``collaborative`` or
                               ``matrix_factorization`` provides it

Scenario routing (first matching rule wins, evaluated on validated input
facts; the pure function is :func:`route_scenario`):

    S5 explicit_preferences    knowledge constraints present
    S7 new_book               a seed ISBN was supplied
    S8 no_usable_history      a supplied history exists but no entry is known
                               to any scoring component
    S4 liked_books            a usable history was supplied
    S1 existing_user          the user is known to a collaborative or MF model
    S6 incomplete_information a user id was supplied but no component knows it
    S2 new_user_demographics  no user signal, but age or location given
    S3 new_user_without_demographics  nothing but the request itself

Fusion strategies (``HybridConfig.strategy``), all operating on per-source
outputs so that heterogeneous raw scales are never mixed directly:

    ``rrf``           Reciprocal Rank Fusion,
                      s(i) = sum_m w_m / (k + rank_m(i))
    ``borda``         rank-based fusion,
                      s(i) = sum_m w_m (N_m - rank_m(i)) / N_m
    ``weighted_score``normalized weighted scoring,
                      s(i) = sum_m w_m * minmax(S_m(i))

Weights are configurable per source (``HybridConfig.weights``), default to
1.0, and are normalized over the sources that actually returned candidates.
Determinism: every component is deterministic, ties break by descending
source count and then ascending ISBN, and no randomness is used anywhere.
"""

from __future__ import annotations

import time
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from math import isfinite

from .knowledge_based import KnowledgeQuery

__all__ = [
    "HybridConfig", "HybridRequest", "HybridRecommender",
    "route_scenario", "has_constraints", "STRATEGIES", "SCENARIOS",
]

STRATEGIES = ("rrf", "borda", "weighted_score")

SCENARIOS = (
    "S1_existing_user",
    "S2_new_user_demographics",
    "S3_new_user_without_demographics",
    "S4_liked_books",
    "S5_explicit_preferences",
    "S6_incomplete_information",
    "S7_new_book",
    "S8_no_usable_history",
)


# ---------------------------------------------------------------------
# Configuration and request
# ---------------------------------------------------------------------
@dataclass(frozen=True)
class HybridConfig:
    """Fusion strategy, per-source weights, and candidate pool sizing."""

    strategy: str = "rrf"
    rrf_k: int = 60
    weights: dict = field(default_factory=dict)
    pool_per_source: int = 50
    popularity_in_cold_pool: bool = True

    def __post_init__(self):
        if self.strategy not in STRATEGIES:
            raise ValueError(f"strategy must be one of {STRATEGIES}.")
        if type(self.rrf_k) is not int or self.rrf_k < 1:
            raise ValueError("rrf_k must be a positive integer.")
        if type(self.pool_per_source) is not int or self.pool_per_source < 1:
            raise ValueError("pool_per_source must be a positive integer.")
        if not isinstance(self.weights, dict):
            raise ValueError("weights must be a mapping of source to weight.")
        for name, weight in self.weights.items():
            if not isinstance(name, str) or not name:
                raise ValueError("weight keys must be nonempty source names.")
            if not isinstance(weight, (int, float)) or isinstance(weight, bool):
                raise ValueError("weight values must be numbers.")
            if weight < 0:
                raise ValueError("weight values must be nonnegative.")
        if self.weights and sum(self.weights.values()) <= 0:
            raise ValueError("at least one weight must be positive.")


@dataclass(frozen=True)
class HybridRequest:
    """Validated user/context input for one recommendation call."""

    user_id: int | None = None
    history: dict | tuple | list | None = None
    age: int | None = None
    location: str | None = None
    knowledge_query: KnowledgeQuery | None = None
    query_isbn: str | None = None
    top_n: int = 10
    seen_isbns: tuple[str, ...] = ()

    def __post_init__(self):
        if self.user_id is not None and (
            not isinstance(self.user_id, int) or isinstance(self.user_id, bool)
        ):
            raise ValueError("user_id must be an integer.")
        if self.age is not None and (
            not isinstance(self.age, int) or isinstance(self.age, bool)
            or not 5 <= self.age <= 100
        ):
            raise ValueError("age must be an integer from 5 to 100.")
        if self.location is not None and (
            not isinstance(self.location, str) or not self.location.strip()
        ):
            raise ValueError("location must be a nonempty string.")
        if self.query_isbn is not None and (
            not isinstance(self.query_isbn, str) or not self.query_isbn.strip()
        ):
            raise ValueError("query_isbn must be a nonempty ISBN string.")
        if self.knowledge_query is not None and not isinstance(
            self.knowledge_query, KnowledgeQuery
        ):
            raise ValueError("knowledge_query must be a KnowledgeQuery.")
        if type(self.top_n) is not int or isinstance(self.top_n, bool) or self.top_n < 1:
            raise ValueError("top_n must be a positive integer.")
        if not isinstance(self.seen_isbns, (tuple, list, set, frozenset)) or any(
            not isinstance(isbn, str) or not isbn.strip() for isbn in self.seen_isbns
        ):
            raise ValueError("seen_isbns must contain exact, nonempty ISBN strings.")
        history = self.history
        if history is not None:
            if isinstance(history, str):
                raise ValueError("history must be a mapping or a sequence of ISBNs.")
            if hasattr(history, "items"):
                entries = list(history.items())
            else:
                entries = [(value, None) for value in history]
            for value, weight in entries:
                if not isinstance(value, str) or not value:
                    raise ValueError("history ISBNs must be nonempty strings.")
                if weight is not None and (
                    not isinstance(weight, (int, float)) or isinstance(weight, bool)
                ):
                    raise ValueError("history values must be numbers.")


# ---------------------------------------------------------------------
# Scenario routing (pure)
# ---------------------------------------------------------------------
def route_scenario(facts: dict) -> str:
    """Map validated input facts to one of the eight documented scenarios.

    ``facts`` keys: ``has_constraints``, ``query_isbn``, ``history_supplied``,
    ``history_usable``, ``user_known``, ``user_supplied``,
    ``has_demographics``. Rules are evaluated in order; the first match wins.
    """
    if facts.get("has_constraints"):
        return "S5_explicit_preferences"
    if facts.get("query_isbn"):
        return "S7_new_book"
    if facts.get("history_supplied") and not facts.get("history_usable"):
        return "S8_no_usable_history"
    if facts.get("history_supplied"):
        return "S4_liked_books"
    if facts.get("user_known"):
        return "S1_existing_user"
    if facts.get("user_supplied"):
        return "S6_incomplete_information"
    if facts.get("has_demographics"):
        return "S2_new_user_demographics"
    return "S3_new_user_without_demographics"


def has_constraints(query) -> bool:
    """True when a knowledge query carries a required filter or a preference."""
    if query is None:
        return False
    required = (query.author, query.publisher, query.title_contains,
                query.year_from, query.year_to)
    return any(value is not None for value in required) or \
        bool(query.preferred_authors) or bool(query.preferred_publishers)


# ---------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------
class HybridRecommender:
    """Scenario-aware candidate generation, fusion, rules, and fallback."""

    def __init__(self, *, collaborative=None, matrix_factorization=None,
                 content=None, knowledge=None, demographic=None,
                 popularity=None, config=None, catalog=None):
        components = {
            "collaborative": collaborative,
            "matrix_factorization": matrix_factorization,
            "content": content,
            "knowledge": knowledge,
            "demographic": demographic,
        }
        if not any(component is not None for component in components.values()):
            raise ValueError("Provide at least one recommender component.")
        self.config = config if config is not None else HybridConfig()
        if not isinstance(self.config, HybridConfig):
            raise ValueError("config must be a HybridConfig.")
        self.components = components
        if popularity is not None and not hasattr(popularity, "popularity"):
            raise ValueError("popularity must expose a popularity() method.")
        self._popularity = popularity
        if self._popularity is None:
            for candidate in (collaborative, matrix_factorization):
                if candidate is not None and hasattr(candidate, "popularity"):
                    self._popularity = candidate
                    break
        self._catalog = self._build_catalog(components, catalog)

    # ------------------------------------------------------------------
    # Catalog metadata (never invented - taken from component catalogs)
    # ------------------------------------------------------------------
    @staticmethod
    def _build_catalog(components, catalog):
        def scalar(value):
            # Missing markers (None, NaN, pd.NA) become None; comparisons on
            # pd.NA raise or propagate, so both paths are guarded.
            if value is None:
                return None
            try:
                if value != value:
                    return None
            except (TypeError, ValueError):
                return None
            return value

        sources = (catalog,) if catalog is not None else (
            getattr(components[name], "catalog", None) for name in ("content", "demographic", "knowledge")
        )
        for catalog in sources:
            if catalog is None:
                continue
            columns = list(getattr(catalog, "columns", ()))
            if "ISBN" not in columns and getattr(catalog.index, "name", None) == "ISBN":
                catalog = catalog.reset_index()
                columns = list(catalog.columns)
            if "ISBN" not in columns:
                continue
            title = "Book-Title" if "Book-Title" in columns else None
            author = "Book-Author" if "Book-Author" in columns else None
            lookup = {}
            frame = catalog.loc[
                :, [column for column in ("ISBN", title, author) if column]
            ]
            for _, row in frame.iterrows():
                isbn = row["ISBN"]
                if not isinstance(isbn, str) or not isbn.strip():
                    continue
                lookup[isbn] = (
                    scalar(row[title]) if title else None,
                    scalar(row[author]) if author else None,
                )
            return lookup
        return {}

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _user_history(model, user_id):
        lookup = getattr(model, "user_history", None)
        if lookup is None or user_id is None:
            return None
        try:
            return lookup(user_id)
        except (ValueError, RuntimeError, KeyError):
            return None

    def _candidate_isbn(self, item, excluded):
        """Read a provider candidate without coercing identifiers or accepting invalid scores."""
        if not isinstance(item, Mapping):
            return None
        isbn = item.get("isbn")
        if not isinstance(isbn, str) or isbn not in self._catalog or isbn in excluded:
            return None
        try:
            return isbn if isfinite(float(item.get("score", item.get("preference_score", 0.0)))) else None
        except (TypeError, ValueError, OverflowError):
            return None

    @staticmethod
    def _candidate_rows(items):
        return items if isinstance(items, Iterable) and not isinstance(items, (str, bytes, Mapping)) else ()

    @staticmethod
    def _history_entries(history):
        if history is None:
            return []
        if hasattr(history, "items"):
            return list(history.items())
        return [(value, None) for value in history]

    @staticmethod
    def _minmax(records):
        """Normalize one source's returned scores to [0, 1]."""
        values = [record["score"] for record in records]
        low, high = min(values), max(values)
        if high == low:
            return [1.0 for _ in values]
        span = high - low
        return [(value - low) / span for value in values]

    def _weight(self, source):
        return float(self.config.weights.get(source, 1.0))

    def _record(self, source, rank, item):
        # Knowledge results carry preference_score instead of score; both are
        # within-source quantities and are never compared across sources
        # before normalization or rank fusion.
        score = item.get("score", item.get("preference_score", 0.0))
        return {
            "source": source,
            "rank": rank,
            "score": float(score),
            "explanation": item.get("explanation"),
            "fallback_level": item.get("fallback_level"),
        }

    # ------------------------------------------------------------------
    # Candidate generation
    # ------------------------------------------------------------------
    def _source_status(self, name):
        if self.components.get(name) is None and not (
            name == "popularity" and self._popularity is not None
        ):
            return "absent"
        return None

    def _generate(self, request, scenario, history_map, histories, excluded, pool):
        """Run the scenario's sources; return merged per-ISBN records."""
        statuses = {}
        merged = {}

        def add(source, items):
            kept = 0
            seen = set()
            for item in self._candidate_rows(items):
                isbn = self._candidate_isbn(item, excluded)
                if isbn is None or isbn in seen:
                    continue
                seen.add(isbn)
                kept += 1
                merged.setdefault(isbn, []).append(self._record(source, kept, item))
            statuses[source] = {"status": "ok", "returned": kept}
            return kept

        def skip(source, reason):
            statuses[source] = {"status": reason, "returned": 0}

        knowledge_allowed = None
        if scenario == "S5_explicit_preferences":
            knowledge = self.components["knowledge"]
            if knowledge is None:
                # An unavailable constraint evaluator cannot certify any candidate.
                skip("knowledge", "absent")
                return merged, statuses, set()
            full = knowledge.recommend(
                request.knowledge_query, top_n=max(1, len(knowledge.catalog)),
                exclude_isbns=(),
            )
            knowledge_allowed = {isbn for item in self._candidate_rows(full)
                                 if (isbn := self._candidate_isbn(item, excluded)) is not None}

        cold = scenario in {
            "S2_new_user_demographics", "S3_new_user_without_demographics",
            "S6_incomplete_information", "S8_no_usable_history",
        }
        user_signal = history_map if history_map else None
        known = any(histories[name] is not None for name in ("collaborative", "matrix_factorization"))

        # --- collaborative family -------------------------------------
        for name in ("collaborative", "matrix_factorization"):
            model = self.components[name]
            status = self._source_status(name)
            if status:
                skip(name, status)
                continue
            if not user_signal and not known:
                skip(name, "no_user_signal")
                continue
            try:
                if user_signal and (request.history is not None or histories[name] is None):
                    items = model.recommend(
                        history=user_signal, top_n=pool,
                        exclude_isbns=excluded, fallback=False,
                    )
                else:
                    items = model.recommend(
                        user_id=request.user_id, top_n=pool,
                        exclude_isbns=excluded, fallback=False,
                    )
            except (ValueError, RuntimeError) as error:
                skip(name, f"unavailable: {error}")
                continue
            add(name, items)

        # --- content family -------------------------------------------
        content = self.components["content"]
        status = self._source_status("content")
        if status:
            skip("content", status)
        else:
            mode = None
            if request.query_isbn is not None:
                mode = "seed"
            elif history_map:
                mode = "profile"
            elif cold:
                mode = "cold"
            if mode is None:
                skip("content", "no_signal")
                items = []
            else:
                try:
                    if mode == "seed":
                        items = content.similar_books(
                            request.query_isbn, top_n=pool,
                            exclude_isbns=excluded,
                        )
                    elif mode == "profile":
                        items = content.recommend_for_history(
                            history_map, top_n=pool, exclude_isbns=excluded,
                        )
                    else:
                        items = content.cold_start(
                            rated_isbns=tuple(history_map), top_n=pool,
                            exclude_isbns=excluded,
                        )
                except (ValueError, RuntimeError) as error:
                    skip("content", f"unavailable: {error}")
                    items = []
                else:
                    add("content", items)

        # --- demographic family ---------------------------------------
        # Participates only in cold/incomplete scenarios and only when the
        # request or the model actually holds a demographic signal; S1/S4/S5/S7
        # use the signal families those scenarios document.
        demographic = self.components["demographic"]
        status = self._source_status("demographic")
        demographic_known = False
        if demographic is not None and request.user_id is not None:
            users = getattr(demographic, "users", None)
            demographic_known = users is not None and request.user_id in users.index
        if status:
            skip("demographic", status)
        elif scenario in {"S1_existing_user", "S4_liked_books",
                          "S5_explicit_preferences", "S7_new_book"}:
            skip("demographic", "not_in_scenario")
        elif request.age is None and request.location is None and not demographic_known:
            skip("demographic", "no_demographic_signal")
        else:
            try:
                items = demographic.recommend(
                    age=request.age, location=request.location,
                    user_id=request.user_id, top_n=pool, exclude_seen=False,
                )
            except (ValueError, RuntimeError) as error:
                skip("demographic", f"unavailable: {error}")
            else:
                add("demographic", items)

        # --- knowledge family -----------------------------------------
        if scenario == "S5_explicit_preferences":
            items = knowledge.recommend(
                request.knowledge_query, top_n=pool, exclude_isbns=excluded,
            )
            add("knowledge", items)
        else:
            skip("knowledge", self._source_status("knowledge")
                 or "not_in_scenario")

        # --- popularity (cold pools only; elsewhere it is the fallback) -
        if cold and self.config.popularity_in_cold_pool and self._popularity is not None:
            try:
                items = self._popularity.popularity(
                    top_n=pool, exclude_isbns=excluded,
                )
            except (ValueError, RuntimeError) as error:
                skip("popularity", f"unavailable: {error}")
            else:
                add("popularity", items)
        elif self._popularity is None:
            skip("popularity", "absent")
        else:
            skip("popularity", "fallback_only")

        return merged, statuses, knowledge_allowed

    # ------------------------------------------------------------------
    # Fusion
    # ------------------------------------------------------------------
    def _fuse(self, merged, knowledge_allowed):
        """Apply the configured strategy; return {isbn: (score, sources)}."""
        sources = sorted({record["source"] for records in merged.values()
                          for record in records})
        active = [source for source in sources
                  if any(record["source"] == source for records in merged.values()
                         for record in records)]
        weights = {source: self._weight(source) for source in active}
        total = sum(weights.values()) or 1.0
        weights = {source: value / total for source, value in weights.items()}
        strategy = self.config.strategy
        scores = {}
        for isbn, records in merged.items():
            if knowledge_allowed is not None and isbn not in knowledge_allowed:
                continue
            by_source = {record["source"]: record for record in records}
            if strategy == "rrf":
                score = sum(
                    weights[source] / (self.config.rrf_k + record["rank"])
                    for source, record in by_source.items() if source in weights
                )
            elif strategy == "borda":
                score = 0.0
                for source, record in by_source.items():
                    if source not in weights:
                        continue
                    size = sum(1 for other in merged.values()
                               for entry in other if entry["source"] == source)
                    score += weights[source] * (size - record["rank"] + 1) / size
            else:  # weighted_score with per-source min-max normalization
                score = 0.0
                for source, record in by_source.items():
                    if source not in weights:
                        continue
                    values = [entry["score"] for other in merged.values()
                              for entry in other if entry["source"] == source]
                    low, high = min(values), max(values)
                    normalized = 1.0 if high == low else (
                        (record["score"] - low) / (high - low)
                    )
                    score += weights[source] * normalized
            scores[isbn] = (score, sorted(by_source))
        return scores

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def recommend(self, request):
        """Return a documented, deterministic top-N list for one request."""
        if not isinstance(request, HybridRequest):
            raise ValueError("request must be a HybridRequest.")
        started = time.perf_counter()

        # -- validate against component signal semantics ----------------
        entries = self._history_entries(request.history)
        explicit = any(
            getattr(model, "signal", None) == "explicit"
            for model in (self.components["collaborative"],
                          self.components["matrix_factorization"])
            if model is not None
        )
        if explicit and request.history is not None:
            if not hasattr(request.history, "items"):
                raise ValueError("Explicit components require a history mapping "
                                 "of ISBN to rating.")
            for _, rating in entries:
                if not isinstance(rating, (int, float)) or isinstance(rating, bool) \
                        or rating is None or not 1 <= rating <= 10:
                    raise ValueError("Explicit components require history ratings "
                                     "from 1 to 10.")
        if request.query_isbn is not None and self._catalog and \
                request.query_isbn not in self._catalog:
            raise ValueError(f"Unknown seed ISBN {request.query_isbn!r}.")

        # -- resolve history and scenario -------------------------------
        histories = {name: self._user_history(model, request.user_id)
                     for name, model in self.components.items()}
        user_known = any(histories[name] is not None for name in ("collaborative", "matrix_factorization"))
        history_map = dict(entries)
        for name in ("collaborative", "matrix_factorization"):
            stored = histories[name]
            if stored is not None:
                for isbn, value in stored.items():
                    if getattr(self.components[name], "signal", None) == "implicit" and value == 0:
                        value = 1.0
                    history_map.setdefault(isbn, value)
                break
        history_supplied = request.history is not None
        # Without explicit components a bare "I liked this" entry (no rating)
        # is one unit of positive evidence, never a missing value.
        if not explicit:
            history_map = {
                isbn: (1.0 if value is None else value)
                for isbn, value in history_map.items()
            }
        # Usability: a supplied history must contain at least one entry that a
        # scoring component can use (a collaborative/MF training row or an
        # indexable catalog record); otherwise the request degrades to S8.
        usable = bool(history_map)
        if history_supplied:
            known_sets = []
            for model in (self.components["collaborative"],
                          self.components["matrix_factorization"]):
                items = getattr(model, "items", None)
                if items is not None:
                    known_sets.append(set(items))
            content = self.components["content"]
            if content is not None:
                usable = any(
                    content.is_indexable(isbn) for isbn in history_map
                ) or any(
                    isbn in known for known in known_sets for isbn in history_map
                )
            else:
                usable = any(
                    isbn in known for known in known_sets for isbn in history_map
                )
        facts = {
            "has_constraints": has_constraints(request.knowledge_query),
            "query_isbn": request.query_isbn is not None,
            "history_supplied": history_supplied,
            "history_usable": usable,
            "user_known": user_known,
            "user_supplied": request.user_id is not None,
            "has_demographics": request.age is not None or request.location is not None,
        }
        scenario = route_scenario(facts)
        ignored = []
        if request.knowledge_query is not None and scenario != "S5_explicit_preferences":
            ignored.append("knowledge_query")
        if request.query_isbn is not None and scenario != "S7_new_book":
            ignored.append("query_isbn")
        if request.age is not None or request.location is not None:
            if scenario in {"S1_existing_user", "S4_liked_books",
                            "S5_explicit_preferences", "S7_new_book"}:
                ignored.append("demographics")

        # -- candidate generation ---------------------------------------
        seen = set(history_map) | set(request.seen_isbns)
        for stored in histories.values():
            if stored is not None:
                seen.update(isbn for isbn in stored if isinstance(isbn, str) and isbn)
        if all(self._popularity is not model for model in self.components.values()):
            popularity_history = self._user_history(self._popularity, request.user_id)
            if popularity_history is not None:
                seen.update(isbn for isbn in popularity_history if isinstance(isbn, str) and isbn)
        demographic_history = getattr(self.components["demographic"], "history", None)
        if demographic_history is not None and request.user_id is not None:
            for user_key in (request.user_id, str(request.user_id)):
                if user_key in demographic_history.index:
                    seen.update(demographic_history.loc[[user_key]])
        excluded = seen.copy()
        if request.query_isbn is not None:
            excluded.add(request.query_isbn)
        pool = max(self.config.pool_per_source, request.top_n)
        merged, statuses, knowledge_allowed = self._generate(
            request, scenario, history_map, histories, excluded, pool,
        )

        # -- fusion ------------------------------------------------------
        merged = {isbn: records for isbn, records in merged.items()
                  if isbn in self._catalog and isbn not in excluded}
        scores = self._fuse(merged, knowledge_allowed)

        # -- final ranking with deterministic tie breaks -----------------
        ranked = sorted(
            scores,
            key=lambda isbn: (-scores[isbn][0], -len(scores[isbn][1]), isbn),
        )

        # -- fallback fill (documented, flagged; never violates constraints) -
        fallback_added = set()
        if len(ranked) < request.top_n and self._popularity is not None:
            already = set(ranked) | excluded
            filler = self._popularity.popularity(
                top_n=request.top_n + len(already),
                exclude_isbns=already,
            )
            for item in self._candidate_rows(filler):
                isbn = self._candidate_isbn(item, already)
                if isbn is None or isbn in scores:
                    continue
                if knowledge_allowed is not None and isbn not in knowledge_allowed:
                    continue
                scores[isbn] = (0.0, ["popularity"])
                merged.setdefault(isbn, []).append(
                    self._record("popularity", len(ranked) + 1, item),
                )
                ranked.append(isbn)
                fallback_added.add(isbn)
                if len(ranked) >= request.top_n:
                    break
            # Keep the popularity provider's order for the appended fallback.

        # -- assemble output ---------------------------------------------
        results = []
        for isbn in ranked:
            if isbn not in self._catalog or isbn in excluded:
                continue
            if knowledge_allowed is not None and isbn not in knowledge_allowed:
                continue
            position = len(results) + 1
            score, contributing = scores[isbn]
            records = {record["source"]: record for record in merged.get(isbn, [])}
            title, author = self._catalog[isbn]
            parts = [
                f"{name} rank {records[name]['rank']}"
                for name in contributing if name in records
            ]
            explanation = (
                f"Fused by {self.config.strategy} (score {score:.6f}) from "
                + ", ".join(parts) + "."
            )
            primary = next(
                (records[name]["explanation"] for name in contributing
                 if name in records and records[name]["explanation"]),
                None,
            )
            if primary:
                explanation = f"{explanation} {primary}"
            results.append({
                "isbn": isbn,
                "title": title,
                "author": author,
                "score": float(score),
                "rank": position,
                "contributing": [
                    {
                        "source": name,
                        "rank": records[name]["rank"],
                        "score": records[name]["score"],
                        "explanation": records[name]["explanation"],
                    }
                    for name in contributing if name in records
                ],
                "explanation": explanation,
                # Flag only items that reached the list purely through the
                # documented popularity fallback, not popularity-as-a-source
                # in cold-start pools.
                "fallback_level": "popularity" if isbn in fallback_added else None,
            })
            if len(results) == request.top_n:
                break

        elapsed = (time.perf_counter() - started) * 1000.0
        return {
            "items": results,
            "scenario": scenario,
            "strategy": self.config.strategy,
            "diagnostics": {
                "sources": statuses,
                "candidates_generated": len(merged),
                "history_excluded": len(seen),
                "constraint_applied": knowledge_allowed is not None,
                "fallback_items": len(fallback_added),
                "ignored_inputs": ignored,
                "latency_ms": elapsed,
            },
        }
