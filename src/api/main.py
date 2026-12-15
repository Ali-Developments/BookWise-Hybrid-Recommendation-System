"""FastAPI application and worker lifecycle for Phase 10."""

from contextlib import asynccontextmanager
import logging
from typing import Annotated

from fastapi import Depends, FastAPI, Header, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .accounts import AccountService
from .config import Settings
from .schemas import (
    AccountProfile, AppRatingRequest, AuthResult, CatalogBook, CatalogPage, CatalogQuery, Constraints, ErrorResponse, Health,
    HistoryEntry, HistoryRequest, HybridQuery, HybridResults, KnowledgeQueryBody,
    KnowledgeResults, LoginRequest, PreferenceView, PreferencesAck, PreferencesRequest,
    RatingEntry, RatingQuery, RatingResult, ReaderLinkAck, ReaderLinkRequest, RegisterRequest,
    RoutedQuery, RoutedResults, SessionAck, SystemInfo,
)
from .service import RecommendationService, ServiceError
from .store import UserStore

logger = logging.getLogger(__name__)
API = "/api/v1"
ERRORS = {
    401: {"model": ErrorResponse, "description": "Authentication is missing, invalid, or expired."},
    404: {"model": ErrorResponse, "description": "Unknown reader or ISBN, or no supported rating prediction."},
    409: {"model": ErrorResponse, "description": "The email is already registered or the reading history is unusable or linked."},
    422: {"model": ErrorResponse, "description": "The request failed schema or constraint validation."},
    503: {"model": ErrorResponse, "description": "Models are not ready or the rating feature is disabled."},
    500: {"model": ErrorResponse, "description": "Internal processing failed."},
}


def error_response(status, code, message):
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message}})


def ready_service(request: Request) -> RecommendationService:
    service = getattr(request.app.state, "service", None)
    if service is None:
        raise ServiceError(503, "not_ready", "Recommendation models are unavailable.")
    return service


def ready_accounts(request: Request) -> AccountService:
    accounts = getattr(request.app.state, "accounts", None)
    if accounts is None:
        raise ServiceError(503, "not_ready", "Accounts are unavailable.")
    return accounts


def bearer_token(authorization: str | None) -> str:
    if authorization is None or not authorization.startswith("Bearer "):
        raise ServiceError(401, "not_authenticated", "Sign in to continue.")
    token = authorization[len("Bearer "):].strip()
    if not token:
        raise ServiceError(401, "not_authenticated", "Sign in to continue.")
    return token


def current_user(
    request: Request,
    authorization: Annotated[str | None, Header()] = None,
):
    """Resolve the authenticated application user from the bearer session."""
    accounts = ready_accounts(request)
    return accounts.authenticate(bearer_token(authorization))


def create_app(settings: Settings | None = None, *, loader=RecommendationService.load) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app):
        app.state.service = None
        app.state.accounts = None
        store = None
        try:
            config = settings if settings is not None else Settings.from_environment()
            store = UserStore(config.database_path)
            app.state.accounts = AccountService(store)
            app.state.service = await run_in_threadpool(loader, config)
        except Exception:
            logger.exception("Recommendation service startup failed.")
        try:
            yield
        finally:
            app.state.service = None
            app.state.accounts = None
            if store is not None:
                store.close()

    app = FastAPI(
        title="Book-Crossing Recommendation API",
        version="1.0.0",
        description="Read-only access to fitted Book-Crossing models and catalog constraints.",
        lifespan=lifespan,
    )

    # The frontend may call the API directly when VITE_API_BASE_URL points at
    # this server, so the documented Vite origins are allowed cross-origin.
    # A configuration error disables cross-origin access instead of failing
    # startup; the lifespan reports the same error for the model directory.
    try:
        cors_origins = list(
            (settings if settings is not None else Settings.from_environment()).cors_origins
        )
    except Exception:
        logger.exception("CORS configuration failed; cross-origin requests are disabled.")
        cors_origins = []
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_methods=["GET", "POST", "PUT", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @app.exception_handler(ServiceError)
    async def service_error(request, error):
        return error_response(error.status, error.code, error.message)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request, error):
        return error_response(422, "invalid_request", "The request does not match the documented schema.")

    @app.exception_handler(Exception)
    async def internal_error(request, error):
        logger.error("Recommendation request failed.", exc_info=error)
        return error_response(500, "internal_error", "The request could not be completed.")

    @app.get("/health", response_model=Health, tags=["Health"], summary="Process liveness")
    def liveness():
        return {"status": "ok"}

    @app.get("/health/ready", response_model=Health, tags=["Health"],
             responses={503: ERRORS[503]}, summary="Model readiness")
    def readiness(service: RecommendationService = Depends(ready_service)):
        return {"status": "ready"}

    # --------------------------------------------------------------- accounts
    @app.post(f"{API}/auth/register", response_model=AuthResult, status_code=201,
              tags=["Accounts"], responses={409: ERRORS[409], 422: ERRORS[422], 503: ERRORS[503]},
              summary="Create an application account",
              description="Register a new application account with a salted password "
                          "derivation. Account ids are independent of Book-Crossing reader ids.")
    def register(query: RegisterRequest, accounts: AccountService = Depends(ready_accounts)):
        token, user = accounts.register(query.full_name, query.email, query.password)
        return {"token": token, "user": AccountService.public_user(user)}

    @app.post(f"{API}/auth/login", response_model=AuthResult, tags=["Accounts"],
              responses={401: ERRORS[401], 422: ERRORS[422], 503: ERRORS[503]},
              summary="Start a session")
    def login(query: LoginRequest, accounts: AccountService = Depends(ready_accounts)):
        token, user = accounts.login(query.email, query.password)
        return {"token": token, "user": AccountService.public_user(user)}

    @app.post(f"{API}/auth/logout", response_model=SessionAck, tags=["Accounts"],
              responses={401: ERRORS[401], 503: ERRORS[503]}, summary="End the current session")
    def logout(
        authorization: Annotated[str | None, Header()] = None,
        accounts: AccountService = Depends(ready_accounts),
    ):
        if not accounts.logout(bearer_token(authorization)):
            raise ServiceError(401, "not_authenticated", "Your session is no longer valid.")
        return {"status": "ok"}

    @app.get(f"{API}/auth/me", response_model=AccountProfile, tags=["Accounts"],
             responses={401: ERRORS[401], 503: ERRORS[503]},
             summary="Signed-in account profile",
             description="Return the account, its server-detected user state, saved "
                         "preferences, reading history and application ratings.")
    def me(
        user=Depends(current_user),
        service: RecommendationService = Depends(ready_service),
        accounts: AccountService = Depends(ready_accounts),
    ):
        return accounts.profile(user, service)

    @app.put(f"{API}/users/me/preferences", response_model=PreferencesAck, tags=["Accounts"],
             responses={401: ERRORS[401], 422: ERRORS[422], 503: ERRORS[503]},
             summary="Save cold-start preferences")
    def save_preferences(
        query: PreferencesRequest,
        user=Depends(current_user),
        service: RecommendationService = Depends(ready_service),
        accounts: AccountService = Depends(ready_accounts),
    ):
        preferences = accounts.save_preferences(user, query.author, query.title_contains)
        return {"preferences": preferences, "state": accounts.detect_state(user, service)}

    @app.post(f"{API}/users/me/reader-link", response_model=ReaderLinkAck, tags=["Accounts"],
             responses={401: ERRORS[401], 404: ERRORS[404], 409: ERRORS[409],
                        422: ERRORS[422], 503: ERRORS[503]},
             summary="Link a verified reading history",
             description="Verify a user-claimed Book-Crossing reader id against the loaded "
                         "dataset and its usable interactions before storing the mapping.")
    def link_reader(
        query: ReaderLinkRequest,
        user=Depends(current_user),
        service: RecommendationService = Depends(ready_service),
        accounts: AccountService = Depends(ready_accounts),
    ):
        linked = accounts.link_reader(user, query.reader_id, service)
        return {"dataset_reader_id": linked["dataset_reader_id"],
                "state": accounts.detect_state(linked, service)}

    @app.post(f"{API}/users/me/history", response_model=HistoryEntry, tags=["Activity"],
              responses={401: ERRORS[401], 404: ERRORS[404], 422: ERRORS[422],
                         503: ERRORS[503]},
              summary="Mark a catalog book as read")
    def add_history(
        query: HistoryRequest,
        user=Depends(current_user),
        service: RecommendationService = Depends(ready_service),
        accounts: AccountService = Depends(ready_accounts),
    ):
        return accounts.add_history(user, query.isbn, service)

    @app.post(f"{API}/users/me/ratings", response_model=RatingEntry, tags=["Activity"],
              responses={401: ERRORS[401], 404: ERRORS[404], 422: ERRORS[422],
                         503: ERRORS[503]},
              summary="Submit an application rating",
              description="Persist a 1-5 star rating for a catalog book. The book also enters "
                          "the account's reading history. Application ratings are stored for "
                          "the account only and are not direct training inputs to the fitted "
                          "models; dataset-scale 1-10/implicit-0 semantics remain unchanged.")
    def add_rating(
        query: AppRatingRequest,
        user=Depends(current_user),
        service: RecommendationService = Depends(ready_service),
        accounts: AccountService = Depends(ready_accounts),
    ):
        return accounts.save_rating(user, query.isbn, query.rating, service)

    @app.post(f"{API}/users/me/recommendations", response_model=RoutedResults,
              tags=["Recommendations"],
              responses={401: ERRORS[401], 422: ERRORS[422], 503: ERRORS[503]},
              summary="State-routed recommendations for the signed-in account",
              description="Selects the method from persisted account state: a verified "
                          "dataset reader receives hybrid recommendations, an account with "
                          "saved preferences receives knowledge-based recommendations, and "
                          "an account without either receives the cold-start fallback.")
    def my_recommendations(
        query: RoutedQuery,
        user=Depends(current_user),
        service: RecommendationService = Depends(ready_service),
        accounts: AccountService = Depends(ready_accounts),
    ):
        return accounts.recommend(user, service, query.top_n)

    @app.post(f"{API}/recommendations/hybrid", response_model=HybridResults,
              tags=["Recommendations"], responses={**ERRORS, 200: {"content": {"application/json": {
                  "example": {"items": [], "scenario": "S5_explicit_preferences",
                              "strategy": "rrf", "reason": "no_candidates"}
              }}}}, description="Rank eligible catalog books using the existing hybrid engine and exclude known interactions.")
    def hybrid(query: HybridQuery, service: RecommendationService = Depends(ready_service)):
        return service.recommend_hybrid(query)

    @app.post(f"{API}/recommendations/knowledge-based", response_model=KnowledgeResults,
              tags=["Recommendations"], responses={**ERRORS, 200: {"content": {"application/json": {
                  "example": {"items": [], "reason": "no_candidates"}
              }}}}, description="Apply required catalog filters before ranking optional preferences.")
    def knowledge(query: KnowledgeQueryBody, service: RecommendationService = Depends(ready_service)):
        return service.recommend_knowledge(query)

    @app.post(f"{API}/predictions/rating", response_model=RatingResult,
              tags=["Predictions"], responses=ERRORS,
              description="Estimate an internal 1-10 explicit rating only when the fitted "
                          "factorization can score the pair. This is a model diagnostic score, "
                          "not a user-facing 1-5 star review.")
    def rating(query: RatingQuery, service: RecommendationService = Depends(ready_service)):
        return service.predict_rating(query)

    @app.get(f"{API}/catalog/books", response_model=CatalogPage, tags=["Catalog"],
             responses={422: ERRORS[422], 503: ERRORS[503]},
             summary="Browse the processed book catalog",
             description="Paginated catalog browsing over the processed Book-Crossing books. "
                         "Supports title/author/ISBN search and returns metadata/covers for the UI.")
    def catalog_books(
        q: str | None = None,
        page: int = 1,
        page_size: int = 12,
        service: RecommendationService = Depends(ready_service),
    ):
        query = CatalogQuery(q=q or "", page=page, page_size=page_size)
        return service.browse_catalog(q=query.q, page=query.page, page_size=query.page_size)

    @app.get(f"{API}/system/info", response_model=SystemInfo, tags=["System"],
             responses={503: ERRORS[503]}, description="List the loaded models and observed dataset counts.")
    def system_info(service: RecommendationService = Depends(ready_service)):
        return service.info()

    return app


app = create_app()
