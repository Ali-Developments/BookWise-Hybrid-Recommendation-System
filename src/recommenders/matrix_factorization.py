"""Matrix factorization for explicit ratings and implicit interactions.

Two models share this module but never a signal or a rating scale.

Explicit model -- biased matrix factorization trained with minibatch SGD::

    r_hat(u, i) = mu + b_u + b_i + p_u^T q_i

    L = sum_{(u,i) in Omega} (r_ui - r_hat(u, i))^2
        + lambda * ( ||p_u||^2 + ||q_i||^2 + b_u^2 + b_i^2 )

Omega holds only explicit training rows (ratings from 1 to 10). The global
mean ``mu`` is fixed at the training mean; biases start at zero and factors
start from a fixed-seed Gaussian. Each epoch shuffles the rows with that
seed, walks minibatches, computes every gradient from the parameters that
were current at the start of the batch, and applies the updates through a
sort-reduce scatter so repeated identifiers accumulate exactly (the
duplicate-index path of ``np.add.at`` is avoided on purpose). When a
validation frame is supplied, its RMSE is recorded after every epoch over
the pairs whose reader and book are known to the model, and the best
epoch's parameters are restored -- early stopping driven only by
validation data, never by the final test set.

Implicit model -- confidence-weighted alternating least squares in the
Hu-Koren-Volinsky formulation::

    p_ui = 1  if pair (u, i) was observed, otherwise 0
    c_ui = 1 + alpha * r_ui            (r_ui = 1 for a recorded touch)

    x_u = ( Y^T Y + alpha * sum_{i in Omega_u} r_ui y_i y_i^T + lambda I )^-1
          * sum_{i in Omega_u} (1 + alpha * r_ui) y_i

    y_i = ( X^T X + alpha * sum_{u in Omega_i} r_ui x_u x_u^T + lambda I )^-1
          * sum_{u in Omega_i} (1 + alpha * r_ui) x_u

Missing pairs are never treated as confirmed negative preferences: they keep
confidence 1 and preference 0, which is exactly what the Hu-Koren-Volinsky
objective states. The global terms ``Y^T Y`` and ``X^T X`` are formed once
per iteration from the current factors; per-reader and per-book sums come
from a chunked outer-product segment reduction over the sorted sparse rows;
every linear system is solved in bounded batches so the stacked normal
matrices never have to exist at full size. Each recorded touch enters with
``r_ui = 1``, because a zero-valued Book-Crossing row means "touched" and
carries no intensity. The validation metric is NDCG@10 on a fixed sample of
validation readers, and the best iteration's factors are kept.

Both models expose the project's recommendation contract: exactly one of
``user_id`` or ``history``; deterministic top-N with ascending-ISBN tie
breaks (items are indexed in ascending ISBN order and the sort is stable);
every known history entry excluded from the results regardless of its
value; a training-only popularity fallback flagged with
``fallback_level="popularity"``; ``None`` instead of an invented rating
when a pair cannot be scored; and ``save``/``load`` round-trips that
restore every parameter and mapping needed for inference.
"""

import json
from time import perf_counter

import numpy as np
import pandas as pd

from .collaborative import REQUIRED_COLUMNS

__all__ = [
    "InteractionMatrix",
    "ExplicitMatrixFactorization",
    "ImplicitMatrixFactorization",
]


def _signal_frame(interactions, signal):
    """Validate an interaction frame and keep only the rows of ``signal``.

    Validation mirrors the collaborative module exactly: integer reader
    identifiers, integer ratings between 0 and 10, nonempty string ISBNs,
    and no missing values. The explicit model then keeps ratings from 1 to
    10 and the implicit model keeps the zero-valued rows, so the two
    signals can never leak onto one scale.
    """
    if signal not in ("explicit", "implicit"):
        raise ValueError("signal must be 'explicit' or 'implicit'.")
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
    selected = frame[ratings >= 1] if signal == "explicit" else frame[ratings == 0]
    if selected.empty:
        kind = "explicit ratings" if signal == "explicit" else "zero-valued interactions"
        raise ValueError(f"No {kind} present in the supplied interactions.")
    return selected.reset_index(drop=True)


def _scatter_add(target, keys, deltas, step):
    """Accumulate ``step * deltas`` into the ``target`` rows named by ``keys``.

    Rows are stably sorted, summed once per unique key with a segment
    reduction, and applied once per key. Repeated identifiers therefore
    accumulate exactly while staying on NumPy's fast unique-index path.
    """
    if keys.size == 0:
        return
    order = np.argsort(keys, kind="stable")
    sorted_keys = keys[order]
    sorted_deltas = deltas[order]
    unique, starts = np.unique(sorted_keys, return_index=True)
    sums = np.add.reduceat(sorted_deltas, starts, axis=0)
    target[unique] += step * sums


def _segment_moments(segments, factor_ids, factors, n_segments, *, chunk=16384):
    """Per-segment first and second moments of ``factors[factor_ids]``.

    Returns ``first`` with shape ``(n_segments, k)`` holding each segment's
    summed factor vectors and ``second`` with shape ``(n_segments, k, k)``
    holding each segment's summed outer products. ``segments`` must be
    nondecreasing; rows are processed in bounded chunks so the temporary
    outer products stay small.
    """
    k = factors.shape[1]
    first = np.zeros((n_segments, k), dtype=np.float64)
    second = np.zeros((n_segments, k, k), dtype=np.float64)
    total = len(segments)
    for start in range(0, total, chunk):
        stop = min(start + chunk, total)
        group = segments[start:stop]
        values = factors[factor_ids[start:stop]]
        bounds = np.concatenate(([0], np.flatnonzero(np.diff(group)) + 1))
        summed_first = np.add.reduceat(values, bounds, axis=0)
        outer = values[:, :, None] * values[:, None, :]
        summed_second = np.add.reduceat(outer, bounds, axis=0)
        keys = group[bounds]
        first[keys] += summed_first
        second[keys] += summed_second
    return first, second


def _solve_batched(matrices, rhs, *, chunk=16384):
    """Solve one stacked linear system per row without materializing it all.

    The right-hand side carries an explicit trailing axis so that every
    NumPy version reads it as a stack of column vectors rather than as a
    single matrix.
    """
    columns = rhs[..., None]
    out = np.empty_like(columns)
    for start in range(0, len(matrices), chunk):
        stop = min(start + chunk, len(matrices))
        out[start:stop] = np.linalg.solve(matrices[start:stop],
                                          columns[start:stop])
    return out[..., 0]


class InteractionMatrix:
    """Compressed sparse row store with stable reader and ISBN mappings.

    Rows are ordered by ascending (reader, ISBN) and both identifier maps
    are built from sorted unique values, so every downstream tie break that
    walks the index order is ascending-ISBN by construction.
    """

    def __init__(self, frame):
        users = frame["User-ID"].to_numpy()
        values = frame["Book-Rating"].to_numpy(dtype=np.float64)
        self.item_isbns = sorted(frame["ISBN"].unique().tolist())
        item_pos = {isbn: index for index, isbn in enumerate(self.item_isbns)}
        item_index = frame["ISBN"].map(item_pos).to_numpy(dtype=np.int64)
        order = np.lexsort((item_index, users))
        self.indices = item_index[order]
        self.values = values[order]
        sorted_users = users[order]
        unique_users, starts = np.unique(sorted_users, return_index=True)
        self.user_ids = unique_users
        self.indptr = np.append(starts, len(sorted_users)).astype(np.int64)
        self.user_pos = {int(user): position
                         for position, user in enumerate(unique_users)}
        self.item_pos = item_pos
        self.nnz = len(self.values)

    @classmethod
    def from_arrays(cls, user_ids, item_isbns, indptr, indices, values):
        """Rebuild a store from serialized arrays without touching a frame."""
        self = cls.__new__(cls)
        self.user_ids = np.asarray(user_ids, dtype=np.int64)
        self.item_isbns = [str(value) for value in np.asarray(item_isbns).tolist()]
        self.indptr = np.asarray(indptr, dtype=np.int64)
        self.indices = np.asarray(indices, dtype=np.int64)
        self.values = np.asarray(values, dtype=np.float64)
        self.user_pos = {int(user): position
                         for position, user in enumerate(self.user_ids)}
        self.item_pos = {isbn: index for index, isbn in enumerate(self.item_isbns)}
        self.nnz = len(self.values)
        return self

    @property
    def n_users(self):
        return len(self.user_ids)

    @property
    def n_items(self):
        return len(self.item_isbns)

    def row(self, user_pos):
        """Item indices and values of one reader row, ascending."""
        start, stop = int(self.indptr[user_pos]), int(self.indptr[user_pos + 1])
        return self.indices[start:stop], self.values[start:stop]

    @staticmethod
    def _valid_user_id(user_id):
        """Integers only; bool is excluded because it is an int subclass."""
        return isinstance(user_id, (int, np.integer)) and \
            not isinstance(user_id, bool)

    def history(self, user_id):
        """Mapping of ISBN to stored value for one reader."""
        if not self._valid_user_id(user_id):
            raise ValueError(f"Unknown reader {user_id!r}.")
        position = self.user_pos.get(int(user_id))
        if position is None:
            raise ValueError(f"Unknown reader {user_id!r}.")
        items, values = self.row(position)
        return {self.item_isbns[index]: float(value)
                for index, value in zip(items, values)}

    def has(self, user_id, isbn):
        """Whether the pair exists in this store (leakage checks)."""
        if not self._valid_user_id(user_id) or not isinstance(isbn, str):
            return False
        position = self.user_pos.get(int(user_id))
        if position is None:
            return False
        index = self.item_pos.get(isbn)
        if index is None:
            return False
        start, stop = int(self.indptr[position]), int(self.indptr[position + 1])
        items = self.indices[start:stop]
        found = int(np.searchsorted(items, index))
        return found < len(items) and int(items[found]) == index

    @property
    def memory_bytes(self):
        return int(self.indptr.nbytes + self.indices.nbytes + self.values.nbytes)


class _FactorizationBase:
    """Shared contract: validation, exclusion, popularity fallback, storage."""

    signal = None

    # ------------------------------------------------------------------
    # Construction helpers
    # ------------------------------------------------------------------
    def _build(self, frame):
        """(Re)build the identifier index, sparse store, and popularity."""
        self._matrix = InteractionMatrix(frame)
        self._install_index(self._matrix)
        self._fitted = False

    def _install_index(self, matrix):
        self._matrix = matrix
        self._item_isbns = matrix.item_isbns
        self._item_to_index = matrix.item_pos
        self._user_pos = matrix.user_pos
        self.n_users = matrix.n_users
        self.n_items = matrix.n_items
        self.n_interactions = matrix.nnz
        self._row_users = np.repeat(np.arange(self.n_users, dtype=np.int64),
                                    np.diff(matrix.indptr))
        self._row_items = matrix.indices
        self._row_values = matrix.values
        counts = np.bincount(self._row_items, minlength=self.n_items)
        order = np.lexsort((np.arange(self.n_items), -counts))
        self._popularity = [(int(index), int(counts[index]))
                            for index in order if counts[index] > 0]
        # Item-major postings: user positions grouped by ascending item.
        by_item = np.argsort(self._row_items, kind="stable")
        self._iu_segment = self._row_items[by_item]
        self._iu_users = self._row_users[by_item]
        self._iu_ptr = np.zeros(self.n_items + 1, dtype=np.int64)
        np.cumsum(np.bincount(self._iu_segment, minlength=self.n_items),
                  out=self._iu_ptr[1:])

    # ------------------------------------------------------------------
    # Contract helpers (identical semantics to the collaborative module)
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

    def _require_fitted(self):
        if not self._fitted:
            raise RuntimeError("Call fit() before scoring or recommending.")

    @property
    def items(self):
        """Training ISBNs reachable by this model, ascending."""
        return tuple(self._item_isbns)

    def user_history(self, user_id):
        """Mapping of ISBN to stored value for one training reader."""
        user_id = self._check_user(user_id)
        return self._matrix.history(user_id)

    def has_interaction(self, user_id, isbn):
        """Report whether a training row exists for the pair (leakage checks)."""
        self._check_isbn(isbn)
        if not isinstance(user_id, (int, np.integer)) or isinstance(user_id, bool):
            return False
        return self._matrix.has(int(user_id), isbn)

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

    @property
    def memory_bytes(self):
        """Bytes held by the sparse store, postings, and latent parameters."""
        arrays = [self._matrix.indptr, self._matrix.indices, self._matrix.values,
                  self._row_users, self._iu_ptr, self._iu_segment, self._iu_users]
        arrays.extend(self._parameter_arrays())
        return int(sum(array.nbytes for array in arrays if array is not None))

    def _parameter_arrays(self):
        raise NotImplementedError

    # ------------------------------------------------------------------
    # History parsing
    # ------------------------------------------------------------------
    def _parse_history(self, history):
        """Validate a supplied history into (index, value) pairs."""
        if isinstance(history, str):
            raise ValueError("history must be a mapping or a sequence of ISBNs, "
                             "not a string.")
        if hasattr(history, "items"):
            entries = list(history.items())
        else:
            entries = [(value, None) for value in history]
        values = []
        excluded = set()
        for value, weight in entries:
            self._check_isbn(value, "history")
            if weight is None:
                if self.signal == "explicit":
                    raise ValueError("Explicit history must map ISBN to a rating "
                                     "from 1 to 10.")
                weight = 1.0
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
        return values, excluded

    # ------------------------------------------------------------------
    # Top-N assembly
    # ------------------------------------------------------------------
    def _top_results(self, scores, excluded, top_n, describe):
        """Stable descending selection with ascending-ISBN tie breaks."""
        order = np.argsort(-scores, kind="stable")
        results = []
        for index in order:
            if int(index) in excluded:
                continue
            score = float(scores[index])
            results.append({
                "isbn": self._item_isbns[int(index)], "score": score,
                "explanation": describe(score),
                "fallback_level": None,
            })
            if len(results) >= top_n:
                break
        if not results:
            return self._fallback(excluded, top_n)
        return results

    # ------------------------------------------------------------------
    # Storage
    # ------------------------------------------------------------------
    def save(self, path):
        """Write every parameter and mapping needed for later inference."""
        self._require_fitted()
        meta = {
            "class": type(self).__name__,
            "signal": self.signal,
            "fitted": True,
            "training_summary": json.dumps(self.training_summary()),
        }
        meta.update(self._extra_meta())
        arrays = {
            "user_ids": self._matrix.user_ids,
            "item_isbns": np.asarray(self._item_isbns, dtype=str),
            "indptr": self._matrix.indptr,
            "indices": self._matrix.indices,
            "values": self._matrix.values,
            "pop_isbns": np.asarray([self._item_isbns[index]
                                     for index, _ in self._popularity], dtype=str),
            "pop_counts": np.asarray([count for _, count in self._popularity],
                                     dtype=np.int64),
        }
        arrays.update(self._extra_arrays())
        np.savez_compressed(path, meta=json.dumps(meta), **arrays)

    @classmethod
    def load(cls, path):
        """Restore a saved model; inference needs nothing else."""
        with np.load(path, allow_pickle=False) as data:
            meta = json.loads(str(data["meta"]))
            if meta.get("class") != cls.__name__:
                raise ValueError(f"{path} holds a {meta.get('class')!r} model, "
                                 f"not {cls.__name__!r}.")
            if meta.get("signal") != cls.signal:
                raise ValueError("Saved signal does not match this model class.")
            model = cls.__new__(cls)
            model._restore(meta, data)
        return model

    def _restore(self, meta, data):
        """Common tail of deserialization: configuration and index."""
        self.factors = int(meta["factors"])
        self.seed = int(meta["seed"])
        self.training_summary_data = json.loads(meta["training_summary"])
        self._build_from_arrays(data)
        self._fitted = True

    def _build_from_arrays(self, data):
        matrix = InteractionMatrix.from_arrays(
            data["user_ids"], data["item_isbns"], data["indptr"],
            data["indices"], data["values"],
        )
        self._install_index(matrix)
        self._popularity = [(self._item_to_index[str(isbn)], int(count))
                            for isbn, count in zip(data["pop_isbns"].tolist(),
                                                   data["pop_counts"].tolist())]

    def _extra_meta(self):
        raise NotImplementedError

    def _extra_arrays(self):
        raise NotImplementedError

    def training_summary(self):
        """Fit statistics recorded by the most recent ``fit`` call."""
        return dict(getattr(self, "training_summary_data", {}))


class ExplicitMatrixFactorization(_FactorizationBase):
    """Biased matrix factorization for ratings 1-10 with minibatch SGD."""

    signal = "explicit"

    @classmethod
    def from_processed(cls, folder, **options):
        """Load matched explicit interactions from the processed ratings file."""
        frame = pd.read_csv(
            folder / "ratings_clean.csv",
            dtype={"User-ID": "int64", "ISBN": "string", "Book-Rating": "int64",
                   "Feedback-Type": "string", "User-Match-Status": "bool",
                   "Book-Match-Status": "bool"},
            keep_default_na=False, na_values=[""], encoding="utf-8",
        )
        frame = frame[frame["User-Match-Status"] & frame["Book-Match-Status"]]
        return cls(frame.loc[:, list(REQUIRED_COLUMNS)], **options)

    def __init__(self, interactions, *, factors=16, lr=0.01, reg=0.05,
                 epochs=20, batch_size=8192, seed=42):
        for name, value in (("factors", factors), ("epochs", epochs),
                            ("batch_size", batch_size)):
            if type(value) is not int or value < 1:
                raise ValueError(f"{name} must be a positive integer.")
        for name, value in (("lr", lr), ("reg", reg)):
            if not isinstance(value, (int, float)) or isinstance(value, bool) \
                    or not np.isfinite(value) or value <= 0:
                raise ValueError(f"{name} must be a positive finite number.")
        if type(seed) is not int:
            raise ValueError("seed must be an integer.")
        self.factors = int(factors)
        self.lr = float(lr)
        self.reg = float(reg)
        self.epochs = int(epochs)
        self.batch_size = int(batch_size)
        self.seed = int(seed)
        self._frame = _signal_frame(interactions, self.signal)
        self._build(self._frame)
        self.training_summary_data = {}

    # ------------------------------------------------------------------
    # Training
    # ------------------------------------------------------------------
    def fit(self, train=None, validation=None, *, epochs=None, patience=3,
            progress=None):
        """Fit by minibatch SGD, optionally stopping on validation RMSE.

        ``train`` rebuilds the identifier index, sparse store, and
        popularity from the supplied frame when given, so a model can be
        refitted on a wider training set without any held-out row entering
        the index. ``validation`` drives early stopping only: its RMSE is
        recorded per epoch over pairs whose reader and book the model
        knows, the best epoch is restored, and training stops after
        ``patience`` epochs without improvement. ``progress``, when given,
        is called after every epoch as ``progress(epoch, metrics)`` so long
        fits can stay observable without the module itself printing.
        """
        if epochs is not None and (type(epochs) is not int or epochs < 1):
            raise ValueError("epochs must be a positive integer.")
        if type(patience) is not int or patience < 1:
            raise ValueError("patience must be a positive integer.")
        if progress is not None and not callable(progress):
            raise ValueError("progress must be callable.")
        if train is not None:
            self._frame = _signal_frame(train, self.signal)
            self._build(self._frame)
        target_epochs = self.epochs if epochs is None else int(epochs)
        val_users = val_items = val_values = None
        if validation is not None:
            frame = _signal_frame(validation, self.signal)
            val_users, val_items, val_values = self._validation_arrays(frame)
            if len(val_users) == 0:
                raise ValueError("Validation contains no pair the model can score.")

        rng = np.random.default_rng(self.seed)
        mu = float(self._row_values.mean())
        n_users, n_items, k = self.n_users, self.n_items, self.factors
        b_u = np.zeros(n_users, dtype=np.float64)
        b_i = np.zeros(n_items, dtype=np.float64)
        P = rng.normal(0.0, 0.01, (n_users, k))
        Q = rng.normal(0.0, 0.01, (n_items, k))
        row_users = self._row_users
        row_items = self._row_items
        row_values = self._row_values
        n_rows = len(row_values)
        history = {"train_rmse": [], "val_rmse": []}
        best_state = None
        best_val = np.inf
        best_epoch = 0
        wait = 0
        epochs_run = 0
        started = perf_counter()
        for epoch in range(1, target_epochs + 1):
            permutation = rng.permutation(n_rows)
            for start in range(0, n_rows, self.batch_size):
                picked = permutation[start:start + self.batch_size]
                ui = row_users[picked]
                ii = row_items[picked]
                rating = row_values[picked]
                prediction = (mu + b_u[ui] + b_i[ii]
                              + np.einsum("ij,ij->i", P[ui], Q[ii]))
                error = rating - prediction
                # All gradients use the parameters current at batch start.
                gradient_user_bias = error - self.reg * b_u[ui]
                gradient_item_bias = error - self.reg * b_i[ii]
                gradient_user = error[:, None] * Q[ii] - self.reg * P[ui]
                gradient_item = error[:, None] * P[ui] - self.reg * Q[ii]
                _scatter_add(b_u, ui, gradient_user_bias, self.lr)
                _scatter_add(b_i, ii, gradient_item_bias, self.lr)
                _scatter_add(P, ui, gradient_user, self.lr)
                _scatter_add(Q, ii, gradient_item, self.lr)
            epochs_run = epoch
            train_rmse = self._rmse(mu, b_u, b_i, P, Q,
                                    row_users, row_items, row_values)
            if not np.isfinite(train_rmse):
                raise RuntimeError(
                    "Training diverged to a non-finite loss. A per-key update "
                    "stays stable only while "
                    "lr * rows_of_one_key_in_a_batch * (1 + reg) < 2; reduce "
                    "lr, increase reg, or use a batch where no single reader "
                    "or book dominates.")
            history["train_rmse"].append(train_rmse)
            if val_users is not None:
                score = self._rmse(mu, b_u, b_i, P, Q,
                                   val_users, val_items, val_values)
                history["val_rmse"].append(score)
            if progress is not None:
                progress(epoch, {"train_rmse": history["train_rmse"][-1],
                                 "val_rmse": (history["val_rmse"][-1]
                                              if history["val_rmse"] else None)})
            if val_users is not None:
                score = history["val_rmse"][-1]
                if score < best_val - 1e-6:
                    best_val = score
                    best_epoch = epoch
                    wait = 0
                    best_state = (mu, b_u.copy(), b_i.copy(), P.copy(), Q.copy())
                else:
                    wait += 1
                    if wait >= patience:
                        break
        if best_state is not None:
            mu, b_u, b_i, P, Q = best_state
        self.mu = float(mu)
        self._b_u = b_u
        self._b_i = b_i
        self._P = P
        self._Q = Q
        self._fitted = True
        summary = {
            "epochs_run": epochs_run,
            "best_epoch": best_epoch if best_state is not None else epochs_run,
            "final_train_rmse": history["train_rmse"][-1],
            "best_val_rmse": (best_val if best_state is not None else None),
            "validation_pairs": (len(val_values) if val_values is not None else 0),
            "seconds": round(perf_counter() - started, 3),
            "factors": self.factors,
            "lr": self.lr,
            "reg": self.reg,
        }
        self.training_summary_data = summary
        return dict(history, **summary)

    def _validation_arrays(self, frame):
        """Validation rows the model can score, as index arrays."""
        user_index = pd.Series(frame["User-ID"].to_numpy()).map(self._user_pos)
        item_index = pd.Series(frame["ISBN"].to_numpy()).map(self._item_to_index)
        known = user_index.notna().to_numpy() & item_index.notna().to_numpy()
        return (user_index[known].to_numpy(dtype=np.int64),
                item_index[known].to_numpy(dtype=np.int64),
                frame["Book-Rating"].to_numpy(dtype=np.float64)[known])

    @staticmethod
    def _rmse(mu, b_u, b_i, P, Q, users, items, values):
        prediction = (mu + b_u[users] + b_i[items]
                      + np.einsum("ij,ij->i", P[users], Q[items]))
        error = values - prediction
        return float(np.sqrt(np.mean(error * error)))

    # ------------------------------------------------------------------
    # Scoring
    # ------------------------------------------------------------------
    def predict_rating(self, user_id, isbn):
        """Predict an explicit rating, or return None when it is impossible.

        Returns None for unknown readers and unknown books; it never
        substitutes popularity for a prediction.
        """
        self._require_fitted()
        user_id = self._check_user(user_id)
        self._check_isbn(isbn)
        position = self._user_pos.get(user_id)
        index = self._item_to_index.get(isbn)
        if position is None or index is None:
            return None
        score = (self.mu + self._b_u[position] + self._b_i[index]
                 + float(np.dot(self._P[position], self._Q[index])))
        return float(np.clip(score, 1.0, 10.0))

    def _user_parameters(self, user_id):
        position = self._user_pos.get(user_id)
        if position is None:
            return None, None
        return float(self._b_u[position]), self._P[position]

    def _history_parameters(self, values):
        """Closed-form ridge solve of bias and factors from supplied ratings."""
        indices = np.fromiter((index for index, _ in values), dtype=np.int64,
                              count=len(values))
        ratings = np.fromiter((rating for _, rating in values), dtype=np.float64,
                              count=len(values))
        bias = float(np.sum(ratings - self.mu - self._b_i[indices])
                     / (len(values) + self.reg))
        centered = ratings - self.mu - bias - self._b_i[indices]
        vectors = self._Q[indices]
        system = vectors.T @ vectors
        system[np.diag_indices_from(system)] += self.reg * len(values)
        factors = np.linalg.solve(system, vectors.T @ centered)
        return bias, factors

    def recommend(self, user_id=None, *, history=None, top_n=10,
                  exclude_isbns=(), fallback=True):
        """Rank books by predicted rating for a reader or a supplied history.

        Exactly one of ``user_id`` and ``history`` must be given. Known
        history entries are excluded from the results regardless of value.
        Readers without training rows, and histories with no book the model
        knows, receive the training-only popularity fallback flagged with
        ``fallback_level="popularity"``; factorized results carry
        ``fallback_level=None``. Scores are clipped to [1, 10].
        """
        self._require_fitted()
        self._check_top_n(top_n)
        if (user_id is None) == (history is None):
            raise ValueError("Specify exactly one of user_id or history.")
        excluded = self._excluded_indices(exclude_isbns)
        if user_id is not None:
            user_id = self._check_user(user_id)
            bias, factors = self._user_parameters(user_id)
            if bias is None:
                if not fallback:
                    return []
                return self._fallback(excluded, top_n)
            row_items, _ = self._matrix.row(self._user_pos[user_id])
            for index in row_items:
                excluded.add(int(index))
            profile = f"profile of {len(row_items)} training ratings"
        else:
            values, known_excluded = self._parse_history(history)
            excluded |= known_excluded
            if not values:
                if not fallback:
                    return []
                return self._fallback(excluded, top_n)
            bias, factors = self._history_parameters(values)
            profile = f"profile of {len(values)} supplied ratings"
        scores = self.mu + bias + self._b_i + self._Q @ factors
        np.clip(scores, 1.0, 10.0, out=scores)
        return self._top_results(
            scores, excluded, top_n,
            lambda score: (f"Matrix-factorization prediction {score:.2f} "
                           f"(global mean {self.mu:.2f}, rank-{self.factors} "
                           f"factors, {profile})"),
        )

    def _parameter_arrays(self):
        if not self._fitted:
            return []
        return [self._b_u, self._b_i, self._P, self._Q]

    def _extra_meta(self):
        return {"factors": self.factors, "seed": self.seed, "lr": self.lr,
                "reg": self.reg, "epochs": self.epochs,
                "batch_size": self.batch_size, "mu": self.mu}

    def _extra_arrays(self):
        return {"b_u": self._b_u, "b_i": self._b_i, "P": self._P, "Q": self._Q}

    def _restore(self, meta, data):
        super()._restore(meta, data)
        self.lr = float(meta["lr"])
        self.reg = float(meta["reg"])
        self.epochs = int(meta["epochs"])
        self.batch_size = int(meta["batch_size"])
        self.mu = float(meta["mu"])
        self._b_u = np.asarray(data["b_u"], dtype=np.float64)
        self._b_i = np.asarray(data["b_i"], dtype=np.float64)
        self._P = np.asarray(data["P"], dtype=np.float64)
        self._Q = np.asarray(data["Q"], dtype=np.float64)


class ImplicitMatrixFactorization(_FactorizationBase):
    """Confidence-weighted ALS over zero-valued (touch) interactions."""

    signal = "implicit"

    @classmethod
    def from_processed(cls, folder, **options):
        """Load matched implicit interactions from the processed ratings file."""
        frame = pd.read_csv(
            folder / "ratings_clean.csv",
            dtype={"User-ID": "int64", "ISBN": "string", "Book-Rating": "int64",
                   "Feedback-Type": "string", "User-Match-Status": "bool",
                   "Book-Match-Status": "bool"},
            keep_default_na=False, na_values=[""], encoding="utf-8",
        )
        frame = frame[frame["User-Match-Status"] & frame["Book-Match-Status"]]
        return cls(frame.loc[:, list(REQUIRED_COLUMNS)], **options)

    def __init__(self, interactions, *, factors=16, alpha=40.0, reg=0.1,
                 iterations=15, seed=42):
        if type(factors) is not int or factors < 1:
            raise ValueError("factors must be a positive integer.")
        if type(iterations) is not int or iterations < 1:
            raise ValueError("iterations must be a positive integer.")
        for name, value in (("alpha", alpha), ("reg", reg)):
            if not isinstance(value, (int, float)) or isinstance(value, bool) \
                    or not np.isfinite(value) or value <= 0:
                raise ValueError(f"{name} must be a positive finite number.")
        if type(seed) is not int:
            raise ValueError("seed must be an integer.")
        self.factors = int(factors)
        self.alpha = float(alpha)
        self.reg = float(reg)
        self.iterations = int(iterations)
        self.seed = int(seed)
        self._frame = _signal_frame(interactions, self.signal)
        self._build(self._frame)
        self.training_summary_data = {}

    # ------------------------------------------------------------------
    # Training
    # ------------------------------------------------------------------
    def fit(self, train=None, validation=None, *, iterations=None,
            patience=3, val_sample=300, progress=None):
        """Fit by confidence-weighted ALS, optionally stopping on validation.

        ``train`` rebuilds the index, sparse store, and popularity from the
        supplied frame. ``validation`` supplies held-out touches for NDCG@10
        on a fixed sample of ``val_sample`` readers; the best iteration's
        factors are restored and training stops after ``patience``
        iterations without improvement. Missing pairs never enter the
        system as negatives -- they keep confidence 1 and preference 0.
        ``progress``, when given, is called after every iteration as
        ``progress(iteration, metrics)`` so long fits stay observable
        without the module itself printing.
        """
        if iterations is not None and (type(iterations) is not int or iterations < 1):
            raise ValueError("iterations must be a positive integer.")
        if type(patience) is not int or patience < 1:
            raise ValueError("patience must be a positive integer.")
        if type(val_sample) is not int or val_sample < 1:
            raise ValueError("val_sample must be a positive integer.")
        if progress is not None and not callable(progress):
            raise ValueError("progress must be callable.")
        if train is not None:
            self._frame = _signal_frame(train, self.signal)
            self._build(self._frame)
        target = self.iterations if iterations is None else int(iterations)
        validation_users = None
        if validation is not None:
            validation_users = self._validation_users(validation, val_sample)

        rng = np.random.default_rng(self.seed)
        k = self.factors
        X = rng.normal(0.0, 0.01, (self.n_users, k))
        Y = rng.normal(0.0, 0.01, (self.n_items, k))
        history = {"val_ndcg": []}
        best_state = None
        best_score = -np.inf
        best_iteration = 0
        wait = 0
        iterations_run = 0
        started = perf_counter()
        for iteration in range(1, target + 1):
            X = self._solve_side(Y, self._row_users, self._row_items, self.n_users)
            Y = self._solve_side(X, self._iu_segment, self._iu_users, self.n_items)
            iterations_run = iteration
            if validation_users is not None:
                score = float(self._validation_ndcg(validation_users, X, Y))
                history["val_ndcg"].append(score)
            if progress is not None:
                progress(iteration, {"val_ndcg": (history["val_ndcg"][-1]
                                                  if history["val_ndcg"] else None)})
            if validation_users is not None:
                score = history["val_ndcg"][-1]
                if score > best_score + 1e-6:
                    best_score = score
                    best_iteration = iteration
                    wait = 0
                    best_state = (X.copy(), Y.copy())
                else:
                    wait += 1
                    if wait >= patience:
                        break
        if best_state is not None:
            X, Y = best_state
        self._X = X
        self._Y = Y
        self._fitted = True
        summary = {
            "iterations_run": iterations_run,
            "best_iteration": (best_iteration if best_state is not None
                               else iterations_run),
            "best_val_ndcg": (best_score if best_state is not None else None),
            "validation_readers": (len(validation_users)
                                   if validation_users is not None else 0),
            "seconds": round(perf_counter() - started, 3),
            "factors": self.factors,
            "alpha": self.alpha,
            "reg": self.reg,
        }
        self.training_summary_data = summary
        return dict(history, **summary)

    def _solve_side(self, other, segments, factor_ids, n_segments):
        """One half-step of ALS: solve every row's normal equation.

        With ``r = 1`` for each observed pair the system reduces to
        ``A = lambda I + other^T other + alpha * sum_observed r y y^T``
        and ``rhs = (1 + alpha) * sum_observed y``.
        """
        k = self.factors
        first, second = _segment_moments(segments, factor_ids, other, n_segments)
        second *= self.alpha
        second += other.T @ other
        second[:, np.arange(k), np.arange(k)] += self.reg
        rhs = (1.0 + self.alpha) * first
        return _solve_batched(second, rhs)

    def _validation_users(self, frame, sample):
        """Fixed sample of validation readers known to the model."""
        counts = frame.groupby("User-ID").size()
        known = [int(user) for user in counts.index if int(user) in self._user_pos]
        if not known:
            raise ValueError("Validation contains no reader the model knows.")
        rng = np.random.default_rng(self.seed)
        picked = rng.choice(np.asarray(known, dtype=np.int64),
                            size=min(sample, len(known)), replace=False)
        held = frame.groupby("User-ID")["ISBN"].apply(set).to_dict()
        return {int(user): held[int(user)] for user in picked}

    def _validation_ndcg(self, held, X, Y, k=10):
        """Mean NDCG@10 of held-out touches over the sampled readers."""
        total = 0.0
        for user_id, relevant in held.items():
            position = self._user_pos[user_id]
            scores = X[position] @ Y.T
            start, stop = int(self._matrix.indptr[position]), \
                int(self._matrix.indptr[position + 1])
            scores[self._matrix.indices[start:stop]] = -np.inf
            order = np.argsort(-scores, kind="stable")[:k]
            hits = [1 if self._item_isbns[int(index)] in relevant else 0
                    for index in order]
            dcg = sum(hit / np.log2(rank + 2) for rank, hit in enumerate(hits))
            ideal = sum(1.0 / np.log2(rank + 2)
                        for rank in range(min(len(relevant), k)))
            total += dcg / ideal if ideal else 0.0
        return total / len(held)

    # ------------------------------------------------------------------
    # Scoring
    # ------------------------------------------------------------------
    def preference(self, user_id, isbn):
        """Estimated preference x^T y for a pair, or None when unknown.

        This is a confidence-weighted preference estimate on an arbitrary
        latent scale, not a rating: it is never clipped to 1-10 and never
        reported as a predicted rating.
        """
        self._require_fitted()
        user_id = self._check_user(user_id)
        self._check_isbn(isbn)
        position = self._user_pos.get(user_id)
        index = self._item_to_index.get(isbn)
        if position is None or index is None:
            return None
        return float(np.dot(self._X[position], self._Y[index]))

    def _user_parameters(self, user_id):
        position = self._user_pos.get(user_id)
        if position is None:
            return None
        return self._X[position]

    def _history_parameters(self, values):
        """Closed-form HKV solve; a weight is the ``r`` in ``c = 1 + alpha*r``."""
        kept = [(index, weight) for index, weight in values if weight > 0]
        if not kept:
            return None
        indices = np.fromiter((index for index, _ in kept), dtype=np.int64,
                              count=len(kept))
        weights = np.fromiter((weight for _, weight in kept), dtype=np.float64,
                              count=len(kept))
        vectors = self._Y[indices]
        system = self._Y.T @ self._Y + self.reg * np.eye(self.factors)
        system += self.alpha * np.einsum("i,ij,ik->jk", weights, vectors, vectors)
        rhs = np.einsum("i,ij->j", 1.0 + self.alpha * weights, vectors)
        return np.linalg.solve(system, rhs)

    def recommend(self, user_id=None, *, history=None, top_n=10,
                  exclude_isbns=(), fallback=True):
        """Rank books by latent preference for a reader or a supplied history.

        Exactly one of ``user_id`` and ``history`` must be given. A stored
        zero means one touch, so a training reader's history is a set of
        observed pairs and never a set of dislikes. In a supplied history a
        weight of zero keeps the exclusion but contributes no evidence, and
        a positive weight is the confidence value ``r`` in
        ``c = 1 + alpha * r``. Readers without training rows and histories
        with no known book receive the flagged popularity fallback.
        """
        self._require_fitted()
        self._check_top_n(top_n)
        if (user_id is None) == (history is None):
            raise ValueError("Specify exactly one of user_id or history.")
        excluded = self._excluded_indices(exclude_isbns)
        if user_id is not None:
            user_id = self._check_user(user_id)
            factors = self._user_parameters(user_id)
            if factors is None:
                if not fallback:
                    return []
                return self._fallback(excluded, top_n)
            row_items, _ = self._matrix.row(self._user_pos[user_id])
            for index in row_items:
                excluded.add(int(index))
            profile = f"profile of {len(row_items)} training touches"
        else:
            values, known_excluded = self._parse_history(history)
            excluded |= known_excluded
            if not values:
                if not fallback:
                    return []
                return self._fallback(excluded, top_n)
            factors = self._history_parameters(values)
            if factors is None:
                if not fallback:
                    return []
                return self._fallback(excluded, top_n)
            profile = f"profile of {sum(1 for _, w in values if w > 0)} supplied touches"
        scores = self._Y @ factors
        return self._top_results(
            scores, excluded, top_n,
            lambda score: (f"Latent preference {score:.4f} "
                           f"(rank-{self.factors} factors, {profile})"),
        )

    def _parameter_arrays(self):
        if not self._fitted:
            return []
        return [self._X, self._Y]

    def _extra_meta(self):
        return {"factors": self.factors, "seed": self.seed, "alpha": self.alpha,
                "reg": self.reg, "iterations": self.iterations}

    def _extra_arrays(self):
        return {"X": self._X, "Y": self._Y}

    def _restore(self, meta, data):
        super()._restore(meta, data)
        self.alpha = float(meta["alpha"])
        self.reg = float(meta["reg"])
        self.iterations = int(meta["iterations"])
        self._X = np.asarray(data["X"], dtype=np.float64)
        self._Y = np.asarray(data["Y"], dtype=np.float64)
