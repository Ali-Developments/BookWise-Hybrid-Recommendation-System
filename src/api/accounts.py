"""Application account use cases, user-state detection and recommendation routing.

User states are computed from persisted data only:

- ``new_user``: no reading activity and no saved recommendation profile.
- ``returning_user``: an account with activity or a link, but no usable
  mapping to a Book-Crossing reader (the collaborative personalization
  model cannot serve it).
- ``existing_dataset_reader``: a verified reader mapping whose recorded
  interactions include at least one served catalog ISBN.

The frontend never sends a state; the server derives it from the account
row, the SQLite activity tables and the loaded dataset.
"""

from .schemas import Constraints, HybridQuery, KnowledgeQueryBody
from .service import ServiceError
from .store import EmailTaken, UserStore, verify_password

STATE_NEW = "new_user"
STATE_RETURNING = "returning_user"
STATE_READER = "existing_dataset_reader"

# The existing query schemas accept at most 200 explicit exclusions.
MAX_APP_EXCLUSIONS = 200
# Dataset histories have no timestamps; bound the merged profile payload.
MAX_DATASET_HISTORY = 50


class AccountService:
    """Registration, sessions, profiles, activity and routed recommendations."""

    def __init__(self, store: UserStore):
        self.store = store
        self._catalog_cache = None
        self._catalog_source = None

    # ---------------------------------------------------------- authentication
    def register(self, full_name: str, email: str, password: str):
        try:
            user = self.store.create_user(full_name, email, password)
        except EmailTaken:
            raise ServiceError(409, "email_taken", "An account with this email already exists.")
        return self.store.create_session(user["id"]), user

    def login(self, email: str, password: str):
        user = self.store.user_by_email(email)
        if user is None or not verify_password(password, user["password_hash"]):
            raise ServiceError(401, "invalid_credentials",
                               "That email and password combination is not correct.")
        return self.store.create_session(user["id"]), user

    def authenticate(self, token: str):
        user = self.store.session_user(token)
        if user is None:
            raise ServiceError(401, "not_authenticated",
                               "Your session is no longer valid. Please sign in again.")
        return user

    def logout(self, token: str) -> bool:
        return self.store.revoke_session(token)

    # ------------------------------------------------------------ state logic
    @staticmethod
    def _usable_reader(reader_id: int, service) -> bool:
        """A reader is usable when recorded interactions hit the served catalog."""
        recorded = service.history.get(reader_id, frozenset())
        return any(isbn in service.isbns for isbn in recorded)

    def detect_state(self, user, service) -> str:
        reader = user["dataset_reader_id"]
        if reader is not None and self._usable_reader(reader, service):
            return STATE_READER
        if reader is not None or self.store.has_activity(user["id"]):
            return STATE_RETURNING
        return STATE_NEW

    def _require_ready(self, service):
        if service is None:
            raise ServiceError(503, "not_ready", "Recommendation models are unavailable.")

    # -------------------------------------------------------------- profiles
    def _catalog(self, service):
        if self._catalog_source is not service:
            import pandas as pd
            mapping = {}
            for isbn, title, author in service.books[["ISBN", "Book-Title", "Book-Author"]].itertuples(
                index=False, name=None,
            ):
                mapping[isbn] = (
                    title if isinstance(title, str) and title.strip() else None,
                    author if isinstance(author, str) and author.strip() and pd.notna(author) else None,
                )
            self._catalog_cache = mapping
            self._catalog_source = service
        return self._catalog_cache

    def _title(self, catalog, isbn):
        return catalog.get(isbn, (None, None))

    def profile(self, user, service) -> dict:
        """Full account view: state, preferences, reading history and ratings."""
        self._require_ready(service)
        state = self.detect_state(user, service)
        catalog = self._catalog(service)
        ratings = {row["isbn"]: row for row in self.store.list_ratings(user["id"])}

        history = []
        for row in self.store.list_history(user["id"]):
            title, author = self._title(catalog, row["isbn"])
            rating_row = ratings.get(row["isbn"])
            history.append({
                "isbn": row["isbn"], "title": title, "author": author,
                "added_at": row["added_at"],
                "rating": rating_row["rating"] if rating_row else None,
                "source": "app",
            })

        dataset_reader_id = user["dataset_reader_id"]
        if state == STATE_READER:
            known = {entry["isbn"] for entry in history}
            dataset_isbns = sorted(
                isbn for isbn in service.history.get(dataset_reader_id, frozenset())
                if isbn in service.isbns and isbn not in known
            )
            for isbn in dataset_isbns[:MAX_DATASET_HISTORY]:
                title, author = self._title(catalog, isbn)
                history.append({
                    "isbn": isbn, "title": title, "author": author, "added_at": None,
                    "rating": None, "source": "bookcrossing",
                })

        preferences = self.store.get_preferences(user["id"])
        rating_entries = []
        for row in self.store.list_ratings(user["id"]):
            title, author = self._title(catalog, row["isbn"])
            rating_entries.append({
                "isbn": row["isbn"], "title": title, "author": author,
                "rating": row["rating"], "created_at": row["created_at"],
            })

        return {
            "user": self.public_user(user),
            "state": state,
            "dataset_reader_id": dataset_reader_id,
            "preferences": (
                {"author": preferences["author"], "title_contains": preferences["title_contains"]}
                if preferences else None
            ),
            "history": history,
            "ratings": rating_entries,
        }

    @staticmethod
    def public_user(user) -> dict:
        """Account fields safe to return; the dataset reader id is separate."""
        return {
            "id": user["id"], "full_name": user["full_name"], "email": user["email"],
            "registered_at": user["created_at"],
        }

    # ------------------------------------------------------------- preferences
    def save_preferences(self, user, author: str | None, title_contains: str | None) -> dict:
        author = author.strip() if isinstance(author, str) and author.strip() else None
        title = title_contains.strip() if isinstance(title_contains, str) and title_contains.strip() else None
        if author is None and title is None:
            raise ServiceError(422, "invalid_request",
                               "Provide an author or a title phrase to save.")
        self.store.set_preferences(user["id"], author, title)
        return {"author": author, "title_contains": title}

    # ---------------------------------------------------------- reader linking
    def link_reader(self, user, reader_id: int, service):
        """Verify a user-claimed Book-Crossing reader id against the dataset.

        Returns the refreshed account row so callers observe the new mapping.
        """
        self._require_ready(service)
        if reader_id not in service.profiles:
            raise ServiceError(404, "unknown_reader",
                               "That reading-history ID does not exist.")
        if not self._usable_reader(reader_id, service):
            raise ServiceError(409, "unusable_reader",
                               "That reading history has no usable books yet.")
        owner = self.store.dataset_reader_owner(reader_id)
        if owner is not None and owner["id"] != user["id"]:
            raise ServiceError(409, "reader_linked",
                               "That reading history is already linked to another account.")
        if user["dataset_reader_id"] != reader_id:
            self.store.set_dataset_reader(user["id"], reader_id)
            user = self.store.user_by_id(user["id"])
        return user

    # ----------------------------------------------------------------- activity
    def add_history(self, user, isbn: str, service) -> dict:
        self._require_ready(service)
        if isbn not in service.isbns:
            raise ServiceError(404, "unknown_isbn", "The requested ISBN is not in the catalog.")
        added_at = self.store.add_history(user["id"], isbn)
        title, author = self._title(self._catalog(service), isbn)
        rated = next((row for row in self.store.list_ratings(user["id"])
                      if row["isbn"] == isbn), None)
        return {"isbn": isbn, "title": title, "author": author, "added_at": added_at,
                "rating": rated["rating"] if rated else None, "source": "app"}

    def save_rating(self, user, isbn: str, rating: int, service) -> dict:
        self._require_ready(service)
        if isbn not in service.isbns:
            raise ServiceError(404, "unknown_isbn", "The requested ISBN is not in the catalog.")
        created_at = self.store.save_rating(user["id"], isbn, rating)
        # A rated book has been read: keep reading history consistent.
        self.store.add_history(user["id"], isbn)
        title, author = self._title(self._catalog(service), isbn)
        return {"isbn": isbn, "title": title, "author": author, "rating": rating,
                "created_at": created_at}

    # ------------------------------------------------------------- routing
    def recommend(self, user, service, top_n: int = 10) -> dict:
        """Route the account to the supported method implied by its state."""
        self._require_ready(service)
        state = self.detect_state(user, service)
        excluded = [row["isbn"] for row in self.store.list_history(user["id"])][:MAX_APP_EXCLUSIONS]

        if state == STATE_READER:
            result = service.recommend_hybrid(HybridQuery(
                user_id=user["dataset_reader_id"], exclude_isbns=excluded, top_n=top_n,
            ))
            method = "hybrid"
        else:
            preferences = self.store.get_preferences(user["id"])
            author = preferences["author"] if preferences else None
            title = preferences["title_contains"] if preferences else None
            if author or title:
                result = service.recommend_knowledge(KnowledgeQueryBody(
                    constraints=Constraints(author=author, title_contains=title),
                    exclude_isbns=excluded, top_n=top_n,
                ))
                method = "knowledge"
            else:
                # Supported cold-start fallback: the anonymous hybrid pool.
                result = service.recommend_hybrid(HybridQuery(exclude_isbns=excluded, top_n=top_n))
                method = "cold_start"
        return {"method": method, "state": state, "items": result["items"],
                "reason": result["reason"]}
