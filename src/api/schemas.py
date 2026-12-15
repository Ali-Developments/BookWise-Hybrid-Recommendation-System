"""HTTP request and response contracts."""

import re
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator


def nonblank(value: str) -> str:
    if not value.strip() or any(ord(char) < 32 or ord(char) == 127 for char in value):
        raise ValueError("Use nonblank text without control characters.")
    return value


EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def email_address(value: str) -> str:
    nonblank(value)
    normalized = value.strip()
    if len(normalized) > 254 or not EMAIL_PATTERN.match(normalized):
        raise ValueError("Enter a valid email address.")
    return normalized


def blankable_text(value: str) -> str:
    """Accept an empty string (cleared field) but reject other invalid text."""
    return value if value == "" else nonblank(value)


ISBN = Annotated[str, Field(strict=True, min_length=1, max_length=128), AfterValidator(nonblank)]
Text = Annotated[str, Field(strict=True, min_length=1, max_length=300), AfterValidator(nonblank)]
UserID = Annotated[int, Field(strict=True, ge=1, le=2**63 - 1)]
Year = Annotated[int, Field(strict=True, ge=1450, le=2026)]
# Dataset/model explicit rating scale (Book-Crossing explicit ratings are 1-10).
Rating = Annotated[float, Field(strict=True, ge=1, le=10, allow_inf_nan=False)]
# User-facing application rating scale required by the assignment (1-5 stars).
AppRating = Annotated[int, Field(strict=True, ge=1, le=5)]
TopN = Annotated[int, Field(strict=True, ge=1, le=50)]
ISBNList = Annotated[list[ISBN], Field(max_length=200)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Constraints(Input):
    author: Text | None = None
    publisher: Text | None = None
    title_contains: Text | None = None
    year_from: Year | None = None
    year_to: Year | None = None
    preferred_authors: Annotated[list[Text], Field(max_length=25)] = Field(default_factory=list)
    preferred_publishers: Annotated[list[Text], Field(max_length=25)] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_constraints(self):
        if self.year_from is not None and self.year_to is not None and self.year_from > self.year_to:
            raise ValueError("year_from must not exceed year_to.")
        if not any(self.model_dump().values()):
            raise ValueError("Provide a constraint or a preference.")
        return self


class HybridQuery(Input):
    model_config = ConfigDict(json_schema_extra={"examples": [{"user_id": 8, "top_n": 5}]})
    user_id: UserID | None = None
    age: Annotated[int, Field(strict=True, ge=5, le=100)] | None = None
    location: Text | None = None
    query_isbn: ISBN | None = None
    history: Annotated[dict[ISBN, Rating], Field(max_length=200)] | None = None
    exclude_isbns: ISBNList = Field(default_factory=list)
    constraints: Constraints | None = None
    top_n: TopN = 10

    @model_validator(mode="after")
    def validate_routing(self):
        if self.query_isbn is not None and self.constraints is not None:
            raise ValueError("Choose an ISBN seed or constraints, rather than both.")
        return self


class KnowledgeQueryBody(Input):
    model_config = ConfigDict(json_schema_extra={"examples": [{"constraints": {"author": "Agatha Christie"}, "top_n": 5}]})
    constraints: Constraints
    user_id: UserID | None = None
    exclude_isbns: ISBNList = Field(default_factory=list)
    top_n: TopN = 10


class RatingQuery(Input):
    model_config = ConfigDict(json_schema_extra={"examples": [{"user_id": 8, "isbn": "0002005018"}]})
    user_id: UserID
    isbn: ISBN


class Health(BaseModel):
    status: Literal["ok", "ready"]


class ErrorDetail(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    error: ErrorDetail


class Book(BaseModel):
    isbn: ISBN
    title: str | None
    author: str | None
    cover_url: str | None = None


class Contribution(BaseModel):
    source: str
    rank: int
    score: float
    explanation: str | None


class HybridBook(Book):
    score: float
    rank: int
    contributing: list[Contribution]
    explanation: str
    fallback_level: Literal["popularity"] | None


class KnowledgeBook(Book):
    publisher: str | None
    publication_year: int | None
    preference_score: int
    matched_constraints: list[str]
    matched_preferences: list[str]


class HybridResults(BaseModel):
    items: list[HybridBook]
    scenario: str
    strategy: str
    reason: Literal["no_candidates"] | None


class KnowledgeResults(BaseModel):
    items: list[KnowledgeBook]
    reason: Literal["no_candidates"] | None


class RatingResult(BaseModel):
    user_id: int
    isbn: ISBN
    rating: Rating
    model: Literal["explicit_matrix_factorization"]


class SystemInfo(BaseModel):
    catalog_size: int
    registered_users: int
    observed_interactions: int
    models: list[str]
    rating_prediction: bool
    hybrid_strategy: str


# ------------------------------------------------------------ account contracts
class RegisterRequest(Input):
    model_config = ConfigDict(json_schema_extra={"examples": [{
        "full_name": "Ada Lovelace", "email": "ada@example.com", "password": "correct horse",
    }]})
    full_name: Annotated[str, Field(strict=True, min_length=2, max_length=100),
                          AfterValidator(nonblank)]
    email: Annotated[str, Field(strict=True, min_length=3, max_length=254),
                     AfterValidator(email_address)]
    password: Annotated[str, Field(strict=True, min_length=8, max_length=128)]


class LoginRequest(Input):
    model_config = ConfigDict(json_schema_extra={"examples": [{
        "email": "ada@example.com", "password": "correct horse",
    }]})
    email: Annotated[str, Field(strict=True, min_length=3, max_length=254)]
    password: Annotated[str, Field(strict=True, min_length=1, max_length=128)]


class PreferencesRequest(Input):
    author: Annotated[str, Field(strict=True, max_length=300), AfterValidator(blankable_text)] | None = None
    title_contains: Annotated[str, Field(strict=True, max_length=300),
                              AfterValidator(blankable_text)] | None = None


class ReaderLinkRequest(Input):
    reader_id: UserID


class HistoryRequest(Input):
    isbn: ISBN


class AppRatingRequest(Input):
    isbn: ISBN
    rating: AppRating


class RoutedQuery(Input):
    top_n: TopN = 10


class AccountUser(BaseModel):
    id: int
    full_name: str
    email: str
    registered_at: str


class AuthResult(BaseModel):
    token: str
    user: AccountUser


class SessionAck(BaseModel):
    status: Literal["ok"]


class PreferenceView(BaseModel):
    author: str | None
    title_contains: str | None


class HistoryEntry(BaseModel):
    isbn: ISBN
    title: str | None
    author: str | None
    added_at: str | None
    rating: AppRating | None
    source: Literal["app", "bookcrossing"]


class RatingEntry(BaseModel):
    isbn: ISBN
    title: str | None
    author: str | None
    rating: AppRating
    created_at: str


class AccountProfile(BaseModel):
    user: AccountUser
    state: Literal["new_user", "returning_user", "existing_dataset_reader"]
    dataset_reader_id: int | None
    preferences: PreferenceView | None
    history: list[HistoryEntry]
    ratings: list[RatingEntry]


class RoutedResults(BaseModel):
    """State-routed recommendation payload; items follow the chosen source."""

    method: Literal["hybrid", "knowledge", "cold_start"]
    state: Literal["new_user", "returning_user", "existing_dataset_reader"]
    items: list[HybridBook | KnowledgeBook]
    reason: Literal["no_candidates"] | None


class PreferencesAck(BaseModel):
    preferences: PreferenceView
    state: Literal["new_user", "returning_user", "existing_dataset_reader"]


class ReaderLinkAck(BaseModel):
    dataset_reader_id: int
    state: Literal["new_user", "returning_user", "existing_dataset_reader"]


class CatalogQuery(Input):
    q: Annotated[str, Field(strict=True, max_length=120), AfterValidator(blankable_text)] | None = None
    page: Annotated[int, Field(strict=True, ge=1, le=10000)] = 1
    page_size: Annotated[int, Field(strict=True, ge=1, le=40)] = 12


class CatalogBook(Book):
    publisher: str | None = None
    publication_year: int | None = None


class CatalogPage(BaseModel):
    items: list[CatalogBook]
    page: int
    page_size: int
    total: int
    total_pages: int
    query: str | None = None
