"""Content-based filtering with TF-IDF cosine similarity over book metadata.

Book-Crossing provides ISBN, title, author, publisher, and publication year.
It has no genre, category, or description columns, so none are invented, and
image URL columns are never used as semantic content. Every document vector is
built only from those verified metadata fields.

Preprocessing and weighting choices:

* Field prefixes (``t:``, ``a:``, ``p:``, ``d:``) keep the vocabularies of
  different fields distinct, so a title token can never collide with an author
  or publisher token.
* Titles are case-folded, tokenized on alphanumeric runs, and stripped of a
  small English stopword list. A title made only of stopwords keeps its raw
  tokens so short titles still index.
* Term frequency is sublinear (``1 + log(tf)``) and inverse document frequency
  is smoothed (``log((1 + N) / (1 + df)) + 1``). Rows are L2-normalized, so
  cosine similarity is a plain dot product in ``[0, 1]``.
* Terms that occur in exactly one document (``min_df=2`` default) cannot link
  two documents; they only inflate that document's norm, so they are dropped.
* Publication years contribute one decade token (for example ``d:1990s``).

All arrays are float32, ties are broken by ISBN, and repeated calls on the
same input return bit-identical results.
"""

import re
from math import log, sqrt

import numpy as np
import pandas as pd

_TOKEN_RE = re.compile(r"[a-z0-9]+")
_TITLE_STOPWORDS = frozenset(
    "a an and are as at be but by for from have in into is it of on or that "
    "the to was were with".split()
)
_FIELD_LABELS = {"t": "title", "a": "author", "p": "publisher", "d": "decade"}


def _title_tokens(text):
    """Tokenize a title, dropping stopwords unless that would empty it."""
    raw = _TOKEN_RE.findall(text.casefold())
    kept = [token for token in raw if token not in _TITLE_STOPWORDS]
    return kept or raw


def _plain_tokens(text):
    """Tokenize names and publishers without stopword removal."""
    return _TOKEN_RE.findall(text.casefold())


class ContentBasedRecommender:
    """TF-IDF index over verified metadata with deterministic cosine ranking."""

    SCHEMA = {
        "ISBN": "string",
        "Book-Title": "string",
        "Book-Author": "string",
        "Publisher": "string",
        "Publication-Year-Clean": "Int64",
        "Metadata-Alignment-Suspect": "bool",
    }

    @classmethod
    def from_processed(cls, folder, *, min_df=2):
        """Load only the metadata fields used by this phase."""
        books = pd.read_csv(folder / "books_clean.csv", usecols=list(cls.SCHEMA),
                            dtype=cls.SCHEMA, keep_default_na=False, na_values=[""],
                            encoding="utf-8")
        return cls(books, min_df=min_df)

    def __init__(self, books, *, min_df=2):
        missing = [column for column in self.SCHEMA if column not in books.columns]
        if missing:
            raise ValueError(f"Catalog is missing required columns: {missing}.")
        if type(min_df) is not int or min_df < 1:
            raise ValueError("min_df must be a positive integer.")
        isbn = books["ISBN"]
        values = isbn.tolist()
        if any(not isinstance(value, str) or not value.strip() for value in values):
            raise ValueError("Catalog ISBNs must be nonempty strings.")
        if len(set(values)) != len(values):
            raise ValueError("Catalog ISBNs must be unique.")
        flag = books["Metadata-Alignment-Suspect"]
        if flag.isna().any() or not pd.api.types.is_bool_dtype(flag):
            raise ValueError("Catalog metadata review flags must be boolean.")

        self.min_df = min_df
        self.catalog = books.loc[:, [c for c in self.SCHEMA if c != "Metadata-Alignment-Suspect"]]
        titles = self.catalog["Book-Title"].fillna("").tolist()
        authors = self.catalog["Book-Author"].fillna("").tolist()
        publishers = self.catalog["Publisher"].fillna("").tolist()
        years = self.catalog["Publication-Year-Clean"]
        suspect = flag.to_numpy(dtype=bool)
        self._row_of = {value: position for position, value in enumerate(values)}
        self._isbn_arr = np.asarray(values, dtype=str)

        # One token counter per candidate document; suspect rows never index.
        counters = []
        candidate_rows = []
        for position in range(len(self.catalog)):
            if suspect[position] or not titles[position].strip():
                continue
            counter = {}
            for token in _title_tokens(titles[position]):
                key = f"t:{token}"
                counter[key] = counter.get(key, 0) + 1
            for token in _plain_tokens(authors[position]):
                key = f"a:{token}"
                counter[key] = counter.get(key, 0) + 1
            for token in _plain_tokens(publishers[position]):
                key = f"p:{token}"
                counter[key] = counter.get(key, 0) + 1
            year = years.iloc[position]
            if pd.notna(year):
                key = f"d:{int(year) // 10 * 10}s"
                counter[key] = counter.get(key, 0) + 1
            if counter:
                counters.append(counter)
                candidate_rows.append(position)

        document_count = len(counters)
        if document_count == 0:
            raise ValueError("Catalog has no documents with usable metadata.")
        document_frequency = {}
        for counter in counters:
            for token in counter:
                document_frequency[token] = document_frequency.get(token, 0) + 1
        self._token_to_id = {}
        for token in document_frequency:
            if document_frequency[token] >= min_df:
                self._token_to_id[token] = len(self._token_to_id)
        vocabulary_size = len(self._token_to_id)
        if vocabulary_size == 0:
            raise ValueError("No term meets min_df; no content index can be built.")
        self._token_labels = [None] * vocabulary_size
        for token, index in self._token_to_id.items():
            self._token_labels[index] = token
        idf = np.empty(vocabulary_size, dtype=np.float64)
        for token, index in self._token_to_id.items():
            idf[index] = log((1.0 + document_count) / (1.0 + document_frequency[token])) + 1.0

        rows, columns, weights_list = [], [], []
        masses = []
        indexable_rows = []
        for counter_position, counter in enumerate(counters):
            weights = {}
            for token, term_frequency in counter.items():
                index = self._token_to_id.get(token)
                if index is None:
                    continue
                weights[index] = (1.0 + log(term_frequency)) * idf[index]
            if not weights:
                continue
            document_index = len(indexable_rows)
            norm = sqrt(sum(weight * weight for weight in weights.values()))
            rows.extend([document_index] * len(weights))
            columns.extend(weights)
            weights_list.extend(weight / norm for weight in weights.values())
            masses.append(sum(weights.values()))
            indexable_rows.append(candidate_rows[counter_position])

        self._indexed_count = len(indexable_rows)
        if self._indexed_count == 0:
            raise ValueError(
                f"No document retains a term at min_df={min_df}; no content index "
                "can be built."
            )
        data = np.asarray(weights_list, dtype=np.float32)
        row_index = np.asarray(rows, dtype=np.int32)
        column_index = np.asarray(columns, dtype=np.int32)
        offsets = np.zeros(self._indexed_count + 1, dtype=np.int64)
        np.cumsum(np.bincount(row_index, minlength=self._indexed_count), out=offsets[1:])
        self._data = data
        self._indices = column_index
        self._indptr = offsets
        self._idf_mass = np.asarray(masses, dtype=np.float32)

        # Inverted index: one contiguous posting range per vocabulary term.
        order = np.lexsort((row_index, column_index))
        self._post_rows = row_index[order]
        self._post_data = data[order]
        token_offsets = np.zeros(vocabulary_size + 1, dtype=np.int64)
        np.cumsum(np.bincount(column_index, minlength=vocabulary_size),
                  out=token_offsets[1:])
        self._token_ptr = token_offsets

        self._idx_pos = np.full(len(self.catalog), -1, dtype=np.int32)
        for index, position in enumerate(indexable_rows):
            self._idx_pos[position] = index
        self._author_present = np.asarray(
            [bool(authors[position].strip()) for position in indexable_rows], dtype=bool
        )
        self._indexable_rows = np.asarray(indexable_rows, dtype=np.int64)
        self._acc = np.zeros(self._indexed_count, dtype=np.float32)
        self._profile = np.zeros(vocabulary_size, dtype=np.float32)

    # ------------------------------------------------------------------
    # Introspection
    # ------------------------------------------------------------------
    @property
    def indexed_count(self):
        """Number of catalog records that carry at least one retained term."""
        return self._indexed_count

    @property
    def vocabulary_size(self):
        """Number of retained terms (document frequency >= min_df)."""
        return len(self._token_to_id)

    @property
    def memory_bytes(self):
        """Bytes held by the content index arrays."""
        arrays = (self._data, self._indices, self._indptr, self._post_rows,
                  self._post_data, self._token_ptr, self._idf_mass, self._idx_pos)
        return int(sum(array.nbytes for array in arrays))

    def is_indexable(self, isbn):
        """Report whether an ISBN carries usable content features."""
        position = self._row_of.get(isbn)
        return position is not None and self._idx_pos[position] >= 0

    def feature_terms(self, isbn, limit=12):
        """Return the strongest retained terms for one catalog record."""
        position = self._row_of.get(isbn)
        if position is None:
            raise ValueError(f"Unknown ISBN {isbn!r}.")
        index = self._idx_pos[position]
        if index < 0:
            return []
        start, stop = self._indptr[index], self._indptr[index + 1]
        pairs = zip(self._indices[start:stop], self._data[start:stop])
        ranked = sorted(pairs, key=lambda pair: (-float(pair[1]), pair[0]))
        return [(self._id_to_token(int(term)), float(weight))
                for term, weight in ranked[:limit]]

    def _id_to_token(self, index):
        if 0 <= index < len(self._token_labels):
            return self._token_labels[index]
        raise KeyError(index)

    # ------------------------------------------------------------------
    # Validation helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _check_top_n(top_n):
        if type(top_n) is not int or top_n < 1:
            raise ValueError("top_n must be a positive integer.")

    @staticmethod
    def _check_isbn(isbn, label="ISBN"):
        if not isinstance(isbn, str) or not isbn.strip():
            raise ValueError(f"{label} must be a nonempty string.")

    def _excluded_positions(self, values, label="exclude_isbns"):
        if isinstance(values, str):
            raise ValueError(f"{label} must be an iterable of ISBN strings, not a string.")
        positions = []
        for value in values:
            self._check_isbn(value, label)
            position = self._row_of.get(value)
            if position is not None:
                index = self._idx_pos[position]
                if index >= 0:
                    positions.append(index)
        return positions

    # ------------------------------------------------------------------
    # Scoring
    # ------------------------------------------------------------------
    def _score_row(self, index, excluded):
        """Cosine similarity of every indexed document to one document row."""
        acc = self._acc
        acc.fill(0.0)
        for pointer in range(self._indptr[index], self._indptr[index + 1]):
            term = self._indices[pointer]
            weight = self._data[pointer]
            start, stop = self._token_ptr[term], self._token_ptr[term + 1]
            acc[self._post_rows[start:stop]] += weight * self._post_data[start:stop]
        if excluded:
            acc[excluded] = 0.0
        return acc

    def _score_profile(self, profile, excluded):
        """Cosine similarity of every indexed document to a profile vector."""
        acc = self._acc
        acc.fill(0.0)
        for term in np.flatnonzero(profile):
            start, stop = self._token_ptr[term], self._token_ptr[term + 1]
            if stop > start:
                acc[self._post_rows[start:stop]] += (
                    profile[term] * self._post_data[start:stop]
                )
        if excluded:
            acc[excluded] = 0.0
        return acc

    def _top_positions(self, acc, limit):
        """Highest-scoring positions, ties broken by ascending ISBN."""
        candidates = np.flatnonzero(acc > 0)
        if candidates.size > limit:
            values = acc[candidates]
            threshold = np.argpartition(values, -limit)[-limit]
            threshold = values[threshold]
            above = values > threshold
            chosen = candidates[above]
            needed = limit - chosen.size
            if needed > 0:
                tied = np.flatnonzero(values == threshold)
                tied = tied[np.argsort(self._isbn_arr[candidates[tied]],
                                       kind="stable")][:needed]
                chosen = np.concatenate((chosen, candidates[tied]))
        else:
            chosen = candidates
        order = np.lexsort((self._isbn_arr[chosen], -acc[chosen]))
        return chosen[order]

    @staticmethod
    def _overlap_terms(query_terms, document_terms, limit=4):
        """Readable terms ranked by their contribution to the dot product."""
        query_map = dict(query_terms)
        shared = [(token, query_map[token] * weight)
                  for token, weight in document_terms if token in query_map]
        shared.sort(key=lambda pair: (-pair[1], pair[0]))
        return [token.split(":", 1)[1] for token, _ in shared[:limit]]

    @staticmethod
    def _shared_fields(query_terms, document_terms):
        query_tokens = set(dict(query_terms))
        fields = set()
        for token, _ in document_terms:
            name = _FIELD_LABELS.get(token.split(":", 1)[0])
            if token in query_tokens and name:
                fields.add(name)
        return [name for name in ("title", "author", "publisher", "decade")
                if name in fields]

    def _row_terms(self, index):
        start, stop = self._indptr[index], self._indptr[index + 1]
        return [(self._token_labels[int(self._indices[p])], self._data[p])
                for p in range(start, stop)]

    def _record(self, index, similarity, explanation):
        position = int(self._indexable_rows[index])
        row = self.catalog.iloc[position]
        year = row["Publication-Year-Clean"]
        return {
            "isbn": row["ISBN"],
            "title": row["Book-Title"],
            "author": row["Book-Author"] if pd.notna(row["Book-Author"]) else None,
            "publisher": row["Publisher"] if pd.notna(row["Publisher"]) else None,
            "publication_year": int(year) if pd.notna(year) else None,
            "similarity": float(similarity),
            "explanation": explanation,
        }

    # ------------------------------------------------------------------
    # Recommendations
    # ------------------------------------------------------------------
    def similar_books(self, isbn, *, top_n=10, exclude_isbns=()):
        """Rank catalog books by cosine similarity to one selected book."""
        self._check_top_n(top_n)
        self._check_isbn(isbn)
        position = self._row_of.get(isbn)
        if position is None:
            raise ValueError(f"Unknown ISBN {isbn!r}.")
        index = self._idx_pos[position]
        if index < 0:
            return []
        excluded = self._excluded_positions(exclude_isbns)
        excluded.append(index)
        acc = self._score_row(index, excluded)
        query_terms = self._row_terms(index)
        query_title = self.catalog.iloc[position]["Book-Title"]
        results = []
        for candidate in self._top_positions(acc, top_n):
            terms = self._row_terms(int(candidate))
            shared = self._overlap_terms(query_terms, terms)
            fields = self._shared_fields(query_terms, terms)
            explanation = (
                f"Similarity {float(acc[candidate]):.4f} to '{query_title}'; "
                f"shared signals: {', '.join(fields) or 'metadata'} "
                f"(terms: {', '.join(shared)})"
            )
            results.append(self._record(int(candidate), acc[candidate], explanation))
        return results

    def recommend_for_history(self, history, *, top_n=10, exclude_isbns=()):
        """Rank books against an aggregated profile of previously liked books.

        ``history`` is a mapping of ISBN to weight, or a sequence of ISBNs
        treated as equally weighted. The profile is the L2-normalized weighted
        mean of the liked books' vectors, so the ranking equals ranking by the
        mean cosine similarity to the liked books. Every history entry is
        excluded from the results regardless of its weight; a weight of zero
        keeps that exclusion but removes the entry's contribution to the
        profile and to the liked-book explanation. Entries without usable
        content features are ignored because no content similarity exists for
        them.
        """
        self._check_top_n(top_n)
        if isinstance(history, str):
            raise ValueError("history must be a mapping or a sequence of ISBNs, not a string.")
        if hasattr(history, "items"):
            entries = list(history.items())
        else:
            entries = [(value, 1.0) for value in history]
        profile = self._profile
        profile.fill(0.0)
        history_positions = []
        liked_positions = []
        total_weight = 0.0
        for value, weight in entries:
            self._check_isbn(value, "history")
            if not isinstance(weight, (int, float)) or isinstance(weight, bool):
                raise ValueError("history weights must be finite nonnegative numbers.")
            if not np.isfinite(weight) or weight < 0:
                raise ValueError("history weights must be finite nonnegative numbers.")
            position = self._row_of.get(value)
            if position is None:
                continue
            index = self._idx_pos[position]
            if index < 0:
                continue
            history_positions.append(index)
            if weight > 0:
                liked_positions.append(index)
                start, stop = self._indptr[index], self._indptr[index + 1]
                profile[self._indices[start:stop]] += (
                    float(weight) * self._data[start:stop]
                )
                total_weight += float(weight)
        if total_weight <= 0:
            return []
        norm = sqrt(float(np.dot(profile, profile)))
        if norm <= 0:
            return []
        profile /= norm
        excluded = set(self._excluded_positions(exclude_isbns))
        excluded.update(history_positions)
        excluded = sorted(excluded)
        acc = self._score_profile(profile, excluded)
        top = self._top_positions(acc, top_n)
        if top.size == 0:
            return []
        history_maps = [dict(self._row_terms(index)) for index in liked_positions]
        results = []
        for candidate in top:
            document_terms = self._row_terms(int(candidate))
            document_map = dict(document_terms)
            best_index, best_score = liked_positions[0], -1.0
            for index, term_map in zip(liked_positions, history_maps):
                score = 0.0
                for term, weight in term_map.items():
                    if term in document_map:
                        score += document_map[term] * weight
                if score > best_score:
                    best_index, best_score = index, score
            history_terms = history_maps[liked_positions.index(best_index)]
            shared = self._overlap_terms(history_terms, document_terms)
            fields = self._shared_fields(history_terms, document_terms)
            liked_title = self.catalog.iloc[int(self._indexable_rows[best_index])]["Book-Title"]
            explanation = (
                f"Most similar to your liked '{liked_title}' (cosine {best_score:.4f}); "
                f"shared signals: {', '.join(fields) or 'metadata'} "
                f"(terms: {', '.join(shared)})"
            )
            results.append(self._record(int(candidate), acc[candidate], explanation))
        return results

    def cold_start(self, rated_isbns=(), *, top_n=10, exclude_isbns=()):
        """Surface unrated catalog books that carry sufficient metadata.

        The list contains indexed books with a recorded author and no recorded
        interaction, ranked by metadata distinctiveness (total TF-IDF mass)
        with ISBN as the tie-break. Similarity is reported as 0.0 because no
        query or profile exists for these records.
        """
        self._check_top_n(top_n)
        if isinstance(rated_isbns, str):
            raise ValueError("rated_isbns must be an iterable of ISBN strings, not a string.")
        excluded = self._excluded_positions(exclude_isbns)
        excluded.extend(self._excluded_positions(rated_isbns, "rated_isbns"))
        scores = np.where(self._author_present, self._idf_mass, 0.0).astype(np.float32)
        if excluded:
            scores[np.asarray(sorted(set(excluded)), dtype=np.int64)] = 0.0
        results = []
        for candidate in self._top_positions(scores, top_n):
            position = int(self._indexable_rows[candidate])
            row = self.catalog.iloc[position]
            present = ["title"]
            if pd.notna(row["Book-Author"]) and str(row["Book-Author"]).strip():
                present.append("author")
            if pd.notna(row["Publisher"]) and str(row["Publisher"]).strip():
                present.append("publisher")
            if pd.notna(row["Publication-Year-Clean"]):
                present.append("year")
            explanation = (
                "No recorded interactions; metadata present: "
                f"{', '.join(present)}; ranked by metadata distinctiveness"
            )
            results.append(self._record(int(candidate), 0.0, explanation))
        return results
