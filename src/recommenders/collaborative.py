"""Item-based collaborative filtering for explicit ratings and implicit interactions.

The two feedback signals stay separate. Explicit interactions are ratings from
1 to 10 and support rating prediction through item-mean-centered adjusted
cosine similarity. Implicit interactions are zero-valued Book-Crossing rows;
a zero is positive evidence that a reader touched a book, never a negative
rating, so the implicit model uses plain binary cosine similarity and makes no
rating predictions. The signals are never merged onto one scale.

Algorithm (item-based, chosen over user-based for the reasons documented in
the report):

* Item support is counted on training rows only. Items with fewer than
  ``min_item_support`` interactions never enter the similarity index.
* For every pair of supported items co-occurring in at least
  ``min_pair_count`` training histories, explicit similarity is adjusted
  cosine ``sum((r_ui - m_i)(r_uj - m_j)) / sqrt(sum((r_ui - m_i)^2) *
  sum((r_uj - m_j)^2))`` over the shared readers, with a zero denominator
  mapped to 0. Implicit similarity is binary cosine
  ``count(i, j) / sqrt(support(i) * support(j))``.
* Each reader contributes pairs from at most ``max_history`` supported
  items, sampled with a fixed per-user seed, which bounds memory for power
  readers without changing the deterministic output for a given seed.
* Predicted explicit rating: ``mean_u + sum(sim * (r_uj - mean_u)) /
  sum(|sim|)`` over the reader's supported training history, clamped to
  [1, 10]. The reader mean covers the full training history.
* Ranking score for implicit feedback is the weighted sum of similarities
  (weight 1 per touched book).
* Zero-similarity pairs are dropped; ties always break by ascending ISBN
  because items are indexed in ascending ISBN order.

Popularity fallback is computed from training interactions only, so a reader
without collaborative signal receives a flagged fallback instead of a
fabricated prediction. Held-out interactions never enter support counts,
similarity statistics, or the popularity baseline.
"""

import numpy as np
import pandas as pd

REQUIRED_COLUMNS = ("User-ID", "ISBN", "Book-Rating")


def split_interactions(interactions, *, seed=42, holdout=0.2, min_train=2):
    """Split interactions per user with a fixed seed and no cross-user leakage.

    Every user with at least ``min_train + 1`` interactions loses
    ``max(1, round(holdout * n))`` rows to the test frame, capped so at least
    ``min_train`` rows remain. Users below that threshold stay entirely in
    training. Rows are processed in ascending (User-ID, ISBN) order, so the
    same input and seed always produce identical frames, and the two frames
    never share a (User-ID, ISBN) pair.
    """
    missing = [column for column in REQUIRED_COLUMNS if column not in interactions]
    if missing:
        raise ValueError(f"Interactions are missing required columns: {missing}.")
    if type(seed) is not int:
        raise ValueError("seed must be an integer.")
    if not isinstance(holdout, (int, float)) or isinstance(holdout, bool) or not 0 < holdout < 1:
        raise ValueError("holdout must be a fraction between 0 and 1.")
    if type(min_train) is not int or min_train < 1:
        raise ValueError("min_train must be a positive integer.")
    if len(interactions) == 0:
        raise ValueError("No interactions supplied.")
    ordered = interactions.sort_values(["User-ID", "ISBN"], kind="stable")
    rng = np.random.default_rng(seed)
    train_parts, test_parts = [], []
    for _, frame in ordered.groupby("User-ID", sort=True):
        isbns = frame["ISBN"].tolist()
        n_test = min(max(1, round(holdout * len(isbns))), len(isbns) - min_train)
        if n_test <= 0:
            train_parts.append(frame)
            continue
        held = set(rng.choice(np.asarray(isbns), size=n_test, replace=False).tolist())
        mask = frame["ISBN"].isin(held)
        train_parts.append(frame[~mask])
        test_parts.append(frame[mask])
    train = pd.concat(train_parts, ignore_index=True) if train_parts else interactions.iloc[0:0]
    test = pd.concat(test_parts, ignore_index=True) if test_parts else interactions.iloc[0:0]
    return train, test


class CollaborativeRecommender:
    """Item-based CF over training interactions with a popularity fallback."""

    @classmethod
    def from_processed(cls, folder, *, signal="explicit", **options):
        """Load matched interactions from the processed ratings file."""
        frame = pd.read_csv(
            folder / "ratings_clean.csv",
            dtype={"User-ID": "int64", "ISBN": "string", "Book-Rating": "int64",
                   "Feedback-Type": "string", "User-Match-Status": "bool",
                   "Book-Match-Status": "bool"},
            keep_default_na=False, na_values=[""], encoding="utf-8",
        )
        frame = frame[frame["User-Match-Status"] & frame["Book-Match-Status"]]
        return cls(frame.loc[:, list(REQUIRED_COLUMNS)], signal=signal, **options)

    def __init__(self, interactions, *, signal="explicit", min_item_support=5,
                 min_pair_count=2, max_history=100, seed=42):
        if signal not in ("explicit", "implicit"):
            raise ValueError("signal must be 'explicit' or 'implicit'.")
        for name, value in (("min_item_support", min_item_support),
                            ("min_pair_count", min_pair_count),
                            ("max_history", max_history)):
            if type(value) is not int or value < 1:
                raise ValueError(f"{name} must be a positive integer.")
        if max_history < 2:
            raise ValueError("max_history must be at least 2.")
        if type(seed) is not int:
            raise ValueError("seed must be an integer.")
        missing = [column for column in REQUIRED_COLUMNS if column not in interactions]
        if missing:
            raise ValueError(f"Interactions are missing required columns: {missing}.")
        frame = interactions.loc[:, list(REQUIRED_COLUMNS)].copy()
        if frame.empty:
            raise ValueError("No interactions supplied.")
        if frame.isna().any().any():
            raise ValueError("Interactions must not contain missing values.")
        users = frame["User-ID"]
        if not pd.api.types.is_integer_dtype(users):
            raise ValueError("User-ID must be an integer column.")
        ratings = frame["Book-Rating"]
        if not pd.api.types.is_integer_dtype(ratings):
            raise ValueError("Book-Rating must be an integer column.")
        if ((ratings < 0) | (ratings > 10)).any():
            raise ValueError("Book-Rating must be between 0 and 10.")
        isbns = frame["ISBN"]
        if not pd.api.types.is_string_dtype(isbns) and not pd.api.types.is_object_dtype(isbns):
            raise ValueError("ISBN must be a string column.")
        if any(not isinstance(value, str) or not value.strip() for value in isbns):
            raise ValueError("ISBN values must be nonempty strings.")

        self.signal = signal
        self.min_item_support = min_item_support
        self.min_pair_count = min_pair_count
        self.max_history = max_history
        self.seed = seed
        selected = frame[ratings >= 1] if signal == "explicit" else frame[ratings == 0]
        if selected.empty:
            kind = "explicit ratings" if signal == "explicit" else "zero-valued interactions"
            raise ValueError(f"No {kind} present in the supplied interactions.")

        self._build_index(selected)
        self._build_pairs(selected)
        self._build_adjacency()
        self._build_popularity(selected)

    # ------------------------------------------------------------------
    # Fit
    # ------------------------------------------------------------------
    def _build_index(self, frame):
        self._item_isbns = sorted(frame["ISBN"].unique().tolist())
        self._item_to_index = {isbn: index for index, isbn in enumerate(self._item_isbns)}
        self.n_items = len(self._item_isbns)
        item_index = frame["ISBN"].map(self._item_to_index).to_numpy()
        user_ids = frame["User-ID"].to_numpy()
        ratings = frame["Book-Rating"].to_numpy(dtype=np.float64)
        order = np.lexsort((item_index, user_ids))
        self._sorted_users = user_ids[order]
        self._sorted_items = item_index[order]
        self._sorted_ratings = ratings[order]
        self._item_support = np.bincount(item_index, minlength=self.n_items)
        self._item_sum = np.bincount(item_index, weights=ratings, minlength=self.n_items)
        self._item_mean = self._item_sum / self._item_support
        self._supported = self._item_support >= self.min_item_support

        unique_users, starts = np.unique(self._sorted_users, return_index=True)
        self._user_start = np.append(starts, len(self._sorted_users))
        self._user_pos = {int(user): position
                          for position, user in enumerate(unique_users)}
        self.n_users = len(unique_users)
        self.n_interactions = len(frame)

        # Supported item-to-user postings power on-demand user similarity.
        row_user_pos = np.repeat(np.arange(self.n_users), np.diff(self._user_start))
        self._user_supported_count = np.bincount(
            row_user_pos, weights=self._supported[self._sorted_items].astype(np.float64),
        ).astype(np.int64)
        by_item = np.argsort(self._sorted_items, kind="stable")
        items_by_item = self._sorted_items[by_item]
        users_by_item = self._sorted_users[by_item]
        kept = self._supported[items_by_item]
        self._iu_ptr = np.zeros(self.n_items + 1, dtype=np.int64)
        np.cumsum(np.bincount(items_by_item[kept], minlength=self.n_items),
                  out=self._iu_ptr[1:])
        self._iu_users = users_by_item[kept]

    def _user_slice(self, user_id):
        position = self._user_pos[user_id]
        return int(self._user_start[position]), int(self._user_start[position + 1])

    def _supported_items(self, user_id, *, capped):
        """Supported item indices (and ratings) for one reader, ascending."""
        start, stop = self._user_slice(user_id)
        items = self._sorted_items[start:stop]
        values = self._sorted_ratings[start:stop]
        mask = self._supported[items]
        items, values = items[mask], values[mask]
        if capped and len(items) > self.max_history:
            rng = np.random.default_rng((self.seed, int(user_id)))
            picked = np.sort(rng.choice(len(items), size=self.max_history, replace=False))
            items, values = items[picked], values[picked]
        return items, values

    def _build_pairs(self, frame):
        """Accumulate per-pair statistics over supported item histories."""
        explicit = self.signal == "explicit"
        key_parts, xy_parts, xx_parts, yy_parts = [], [], [], []
        for user in sorted(self._user_pos):
            items, values = self._supported_items(user, capped=True)
            if len(items) < 2:
                continue
            left, right = np.triu_indices(len(items), 1)
            key_parts.append(items[left].astype(np.int64) * self.n_items + items[right])
            if explicit:
                deviation = values - self._item_mean[items]
                xy_parts.append(deviation[left] * deviation[right])
                xx_parts.append(deviation[left] ** 2)
                yy_parts.append(deviation[right] ** 2)
        if not key_parts:
            self._pair_left = np.empty(0, dtype=np.int32)
            self._pair_right = np.empty(0, dtype=np.int32)
            self._pair_similarity = np.empty(0, dtype=np.float32)
            self._pair_count = np.empty(0, dtype=np.int32)
            self.n_pairs = 0
            return
        keys = np.concatenate(key_parts)
        order = np.argsort(keys, kind="stable")
        keys = keys[order]
        unique_keys, starts = np.unique(keys, return_index=True)
        counts = np.diff(starts, append=len(keys))
        left_index = (unique_keys // self.n_items).astype(np.int32)
        right_index = (unique_keys % self.n_items).astype(np.int32)
        keep = counts >= self.min_pair_count
        if explicit:
            xy = np.add.reduceat(np.concatenate(xy_parts)[order], starts)
            xx = np.add.reduceat(np.concatenate(xx_parts)[order], starts)
            yy = np.add.reduceat(np.concatenate(yy_parts)[order], starts)
            denominator = np.sqrt(xx * yy)
            similarity = np.divide(xy, denominator, out=np.zeros_like(xy),
                                   where=denominator > 0)
            keep &= (xy != 0) & (denominator > 0) & np.isfinite(similarity)
        else:
            support = np.sqrt(self._item_support[left_index].astype(np.float64)
                              * self._item_support[right_index])
            similarity = counts.astype(np.float64) / support
            keep &= support > 0
        self._pair_left = left_index[keep].astype(np.int32)
        self._pair_right = right_index[keep].astype(np.int32)
        self._pair_similarity = similarity[keep].astype(np.float32)
        self._pair_count = counts[keep].astype(np.int32)
        self.n_pairs = int(len(self._pair_left))

    def _build_adjacency(self):
        """Symmetric CSR adjacency: neighbours of every indexed item."""
        source = np.concatenate((self._pair_left, self._pair_right))
        target = np.concatenate((self._pair_right, self._pair_left))
        similarity = np.concatenate((self._pair_similarity, self._pair_similarity))
        counts = np.concatenate((self._pair_count, self._pair_count))
        order = np.lexsort((target, source))
        self._adj_ptr = np.zeros(self.n_items + 1, dtype=np.int64)
        np.cumsum(np.bincount(source[order], minlength=self.n_items),
                  out=self._adj_ptr[1:])
        self._adj_target = target[order]
        self._adj_similarity = similarity[order]
        self._adj_count = counts[order]

    def _build_popularity(self, frame):
        counts = frame["ISBN"].value_counts()
        ordered = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
        self._popularity = [(self._item_to_index[isbn], int(count))
                            for isbn, count in ordered]

    # ------------------------------------------------------------------
    # Introspection
    # ------------------------------------------------------------------
    @property
    def items(self):
        """Training ISBNs reachable by this model, ascending."""
        return tuple(self._item_isbns)

    @property
    def supported_count(self):
        """Number of items that entered the similarity index."""
        return int(self._supported.sum())

    def pair_summary(self):
        """Aggregate pair statistics for reporting."""
        if self.n_pairs == 0:
            return {"pairs": 0}
        similarity = self._pair_similarity.astype(np.float64)
        return {
            "pairs": self.n_pairs,
            "mean_similarity": float(similarity.mean()),
            "min_similarity": float(similarity.min()),
            "max_similarity": float(similarity.max()),
            "share_negative": float((similarity < 0).mean()),
            "mean_shared_readers": float(self._pair_count.mean()),
        }

    @property
    def memory_bytes(self):
        """Bytes held by the pair index, adjacency, and postings arrays."""
        arrays = (self._item_support, self._item_sum, self._item_mean, self._supported,
                  self._sorted_users, self._sorted_items, self._sorted_ratings,
                  self._user_start, self._user_supported_count,
                  self._pair_left, self._pair_right, self._pair_similarity,
                  self._pair_count, self._adj_ptr, self._adj_target,
                  self._adj_similarity, self._adj_count,
                  self._iu_ptr, self._iu_users)
        return int(sum(array.nbytes for array in arrays))

    def has_interaction(self, user_id, isbn):
        """Report whether a training row exists for the pair (leakage checks)."""
        if user_id not in self._user_pos:
            return False
        index = self._item_to_index.get(isbn)
        if index is None:
            return False
        start, stop = self._user_slice(user_id)
        items = self._sorted_items[start:stop]
        position = int(np.searchsorted(items, index))
        return position < len(items) and items[position] == index

    def user_history(self, user_id):
        """Return one reader's training interactions as {ISBN: rating}.

        Implicit rows carry their stored value 0, which means the reader
        touched the book; it is never read as a negative rating.
        """
        if not isinstance(user_id, (int, np.integer)) or isinstance(user_id, bool):
            raise ValueError("user_id must be an integer.")
        if user_id not in self._user_pos:
            raise ValueError(f"Unknown user {user_id!r}.")
        start, stop = self._user_slice(int(user_id))
        return {self._item_isbns[int(item)]: float(value)
                for item, value in zip(self._sorted_items[start:stop],
                                       self._sorted_ratings[start:stop])}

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

    @staticmethod
    def _check_user(user_id):
        if not isinstance(user_id, (int, np.integer)) or isinstance(user_id, bool):
            raise ValueError("user_id must be an integer.")
        return int(user_id)

    def _excluded_indices(self, values, label="exclude_isbns"):
        if isinstance(values, str):
            raise ValueError(f"{label} must be an iterable of ISBN strings, not a string.")
        indices = set()
        for value in values:
            self._check_isbn(value, label)
            index = self._item_to_index.get(value)
            if index is not None:
                indices.add(index)
        return indices

    # ------------------------------------------------------------------
    # Discovery
    # ------------------------------------------------------------------
    def similar_items(self, isbn, *, top_n=10):
        """Return indexed items ranked by signed similarity to one item."""
        self._check_top_n(top_n)
        self._check_isbn(isbn)
        index = self._item_to_index.get(isbn)
        if index is None:
            raise ValueError(f"Unknown ISBN {isbn!r}.")
        start, stop = self._adj_ptr[index], self._adj_ptr[index + 1]
        targets = self._adj_target[start:stop]
        if len(targets) == 0:
            return []
        similarity = self._adj_similarity[start:stop]
        counts = self._adj_count[start:stop]
        order = np.lexsort((targets, -similarity))
        results = []
        for position in order[:top_n]:
            neighbor = int(targets[position])
            value = float(similarity[position])
            if self.signal == "explicit":
                explanation = (f"Adjusted-cosine {value:.4f} over "
                               f"{int(counts[position])} shared training readers")
            else:
                explanation = (f"Binary-cosine {value:.4f} from "
                               f"{int(counts[position])} shared interactions")
            results.append({"isbn": self._item_isbns[neighbor], "similarity": value,
                            "explanation": explanation})
        return results

    def similar_users(self, user_id, *, top_n=10):
        """Return readers sharing supported items, ranked by binary cosine.

        Similarity uses the full supported item sets of both readers (the
        ``max_history`` cap bounds pair building, not this on-demand scan).
        """
        self._check_top_n(top_n)
        user_id = self._check_user(user_id)
        if user_id not in self._user_pos:
            raise ValueError(f"Unknown user {user_id!r}.")
        own, _ = self._supported_items(user_id, capped=False)
        if len(own) == 0:
            return []
        shared = {}
        for item in own:
            start, stop = self._iu_ptr[item], self._iu_ptr[item + 1]
            for other in self._iu_users[start:stop]:
                other = int(other)
                if other != user_id:
                    shared[other] = shared.get(other, 0) + 1
        ranked = []
        own_count = len(own)
        for other, overlap in shared.items():
            other_count = int(self._user_supported_count[self._user_pos[other]])
            denominator = np.sqrt(own_count * other_count)
            if denominator <= 0:
                continue
            ranked.append((other, overlap / denominator, overlap, other_count))
        ranked.sort(key=lambda entry: (-entry[1], entry[0]))
        return [{"user_id": other, "similarity": float(similarity),
                 "shared_items": overlap,
                 "explanation": f"{overlap} shared supported items out of "
                                f"{own_count} and {other_count}"}
                for other, similarity, overlap, other_count in ranked[:top_n]]

    # ------------------------------------------------------------------
    # Recommendations
    # ------------------------------------------------------------------
    def _fallback(self, excluded, top_n):
        results = []
        for index, count in self._popularity:
            if index in excluded:
                continue
            results.append({
                "isbn": self._item_isbns[index], "score": float(count),
                "explanation": f"Training popularity: {count} interactions",
                "fallback_level": "popularity",
            })
            if len(results) >= top_n:
                break
        return results

    def popularity(self, *, top_n=10, exclude_isbns=()):
        """Training-interaction popularity with deterministic tie-breaking."""
        self._check_top_n(top_n)
        return self._fallback(self._excluded_indices(exclude_isbns), top_n)

    def recommend(self, user_id=None, *, history=None, top_n=10,
                  exclude_isbns=(), fallback=True):
        """Rank items for a training reader or a supplied history.

        Exactly one of ``user_id`` and ``history`` must be given. Explicit
        mode scores candidates by predicted rating and requires ``history``
        to map ISBN to a rating from 1 to 10; implicit mode reads every
        history value as nonnegative touch weight (the stored 0 from the
        dataset means one touch). Readers without collaborative signal
        (unknown readers, or histories with no supported item) receive the
        popularity fallback, flagged with ``fallback_level="popularity"``;
        collaborative results carry ``fallback_level=None``. History entries
        unknown to the model are ignored, and every known history entry is
        excluded from the results regardless of its value; a zero weight
        keeps that exclusion but contributes nothing to the score.
        """
        self._check_top_n(top_n)
        if (user_id is None) == (history is None):
            raise ValueError("Specify exactly one of user_id or history.")
        excluded = self._excluded_indices(exclude_isbns)
        values = []
        if user_id is not None:
            user_id = self._check_user(user_id)
            if user_id not in self._user_pos:
                if not fallback:
                    return []
                return self._fallback(excluded, top_n)
            entries = list(self.user_history(user_id).items())
            if self.signal == "implicit":
                # Stored 0 means "touched": one unit of evidence, never a
                # negative rating and never zero emphasis.
                entries = [(isbn, 1.0) for isbn, _ in entries]
        else:
            if isinstance(history, str):
                raise ValueError("history must be a mapping or a sequence of ISBNs, "
                                 "not a string.")
            if hasattr(history, "items"):
                entries = list(history.items())
            else:
                entries = [(value, 1.0 if self.signal == "implicit" else None)
                           for value in history]
        for value, weight in entries:
            self._check_isbn(value, "history")
            if weight is None:
                raise ValueError("Explicit history must map ISBN to a rating "
                                 "from 1 to 10.")
            if not isinstance(weight, (int, float)) or isinstance(weight, bool):
                raise ValueError("history values must be numbers.")
            if not np.isfinite(weight):
                raise ValueError("history values must be finite numbers.")
            if self.signal == "explicit" and not 1 <= weight <= 10:
                raise ValueError("Explicit history must map ISBN to a rating "
                                 "from 1 to 10.")
            if self.signal == "implicit" and weight < 0:
                raise ValueError("Implicit history values must be nonnegative.")
            index = self._item_to_index.get(value)
            if index is None:
                continue
            values.append((index, float(weight)))
            excluded.add(index)
        if not values:
            if not fallback:
                return []
            return self._fallback(excluded, top_n)

        supported = [(index, weight) for index, weight in values
                     if self._supported[index]]
        if not supported:
            if not fallback:
                return []
            return self._fallback(excluded, top_n)

        mean_user = float(np.mean([weight for _, weight in values]))
        accumulated = {}
        contributors = 0
        for index, weight in supported:
            if self.signal == "implicit" and weight == 0:
                continue  # excluded from results, but contributes no evidence
            start, stop = self._adj_ptr[index], self._adj_ptr[index + 1]
            if stop > start:
                contributors += 1
            deviation = (weight - mean_user) if self.signal == "explicit" else weight
            for position in range(start, stop):
                neighbor = int(self._adj_target[position])
                if neighbor in excluded:
                    continue
                similarity = float(self._adj_similarity[position])
                if self.signal == "explicit":
                    slot = accumulated.setdefault(neighbor, [0.0, 0.0])
                    slot[0] += similarity * deviation
                    slot[1] += abs(similarity)
                else:
                    accumulated[neighbor] = accumulated.get(neighbor, 0.0) + similarity
        if not accumulated:
            if not fallback:
                return []
            return self._fallback(excluded, top_n)

        scored = []
        for neighbor, value in accumulated.items():
            if self.signal == "explicit":
                weighted, absolute = value
                prediction = mean_user + weighted / absolute if absolute > 0 else mean_user
                prediction = float(np.clip(prediction, 1.0, 10.0))
                scored.append((neighbor, prediction))
            else:
                scored.append((neighbor, value))
        scored.sort(key=lambda entry: (-entry[1], entry[0]))
        results = []
        for neighbor, score in scored[:top_n]:
            if self.signal == "explicit":
                explanation = (f"Predicted rating {score:.2f} from {contributors} "
                               f"similar training items (reader mean {mean_user:.2f})")
            else:
                explanation = (f"Co-interaction score {score:.4f} from "
                               f"{contributors} similar training items")
            results.append({"isbn": self._item_isbns[neighbor], "score": float(score),
                            "explanation": explanation, "fallback_level": None})
        return results

    def predict_rating(self, user_id, isbn):
        """Predict an explicit rating, or return None when it is impossible.

        Returns None for unknown readers, unknown or unsupported items, and
        item pairs with no collaborative evidence. It never invents a
        prediction from popularity alone.
        """
        if self.signal != "explicit":
            raise ValueError("Rating prediction exists only for the explicit signal.")
        user_id = self._check_user(user_id)
        self._check_isbn(isbn)
        if user_id not in self._user_pos:
            return None
        target = self._item_to_index.get(isbn)
        if target is None or not self._supported[target]:
            return None
        history = self.user_history(user_id)
        if not history:
            return None
        mean_user = float(np.mean(list(history.values())))
        start, stop = self._adj_ptr[target], self._adj_ptr[target + 1]
        targets = self._adj_target[start:stop]
        similarities = self._adj_similarity[start:stop]
        weighted, absolute = 0.0, 0.0
        for known, rating in history.items():
            index = self._item_to_index[known]
            position = int(np.searchsorted(targets, index))
            if position >= len(targets) or int(targets[position]) != index:
                continue
            similarity = float(similarities[position])
            weighted += similarity * (rating - mean_user)
            absolute += abs(similarity)
        if absolute == 0:
            return None
        return float(np.clip(mean_user + weighted / absolute, 1.0, 10.0))
