"""Configuration for one serving process."""

from dataclasses import dataclass
import os
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    processed_dir: Path
    enable_rating_model: bool = True
    cors_origins: tuple[str, ...] = ("http://127.0.0.1:5173", "http://localhost:5173")
    database_path: Path = Path("data") / "bookwise.db"

    @classmethod
    def from_environment(cls):
        default_dir = Path(__file__).resolve().parents[2] / "data" / "processed"
        directory = os.environ.get("BOOK_CROSSING_PROCESSED_DIR", str(default_dir))
        enabled = os.environ.get("BOOK_CROSSING_ENABLE_MF", "1")
        if enabled not in ("0", "1"):
            raise ValueError("BOOK_CROSSING_ENABLE_MF must be 0 or 1.")
        default_db = Path(__file__).resolve().parents[2] / "data" / "bookwise.db"
        database = Path(os.environ.get("BOOK_CROSSING_ACCOUNT_DB", str(default_db)))
        origins = tuple(
            origin.strip()
            for origin in os.environ.get("BOOK_CORS_ORIGINS", "").split(",")
            if origin.strip()
        ) or cls.cors_origins
        for origin in origins:
            if not origin.startswith(("http://", "https://")) or origin.rstrip("/") != origin:
                raise ValueError("BOOK_CORS_ORIGINS must be comma-separated http(s) origins.")
        return cls(Path(directory), enabled == "1", origins, database)
