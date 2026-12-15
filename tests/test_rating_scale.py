import tempfile
import unittest
from pathlib import Path

from src.api.store import UserStore


class RatingScaleTests(unittest.TestCase):
    def test_store_migrates_legacy_1_to_10_ratings_to_1_to_5_stars(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "legacy.db"
            store = UserStore(db)
            store.close()
            # Simulate legacy schema/data from before Phase 2.
            import sqlite3
            con = sqlite3.connect(db)
            con.executescript("""
            DROP TABLE ratings;
            CREATE TABLE ratings (
                user_id INTEGER NOT NULL,
                isbn TEXT NOT NULL,
                rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 10),
                created_at TEXT NOT NULL,
                PRIMARY KEY (user_id, isbn)
            );
            INSERT INTO ratings(user_id,isbn,rating,created_at) VALUES (1,'0001',8,'2026-01-01T00:00:00+00:00');
            INSERT INTO ratings(user_id,isbn,rating,created_at) VALUES (1,'0002',1,'2026-01-01T00:00:00+00:00');
            INSERT INTO ratings(user_id,isbn,rating,created_at) VALUES (1,'0003',10,'2026-01-01T00:00:00+00:00');
            INSERT INTO ratings(user_id,isbn,rating,created_at) VALUES (1,'0004',9,'2026-01-01T00:00:00+00:00');
            INSERT INTO ratings(user_id,isbn,rating,created_at) VALUES (1,'0005',2,'2026-01-01T00:00:00+00:00');
            """)
            con.commit()
            con.close()

            migrated = UserStore(db)
            try:
                rows = {r["isbn"]: r["rating"] for r in migrated._conn.execute("SELECT isbn,rating FROM ratings ORDER BY isbn").fetchall()}
            finally:
                migrated.close()
            # 1-2->1,3-4->2,5-6->3,7-8->4,9-10->5
            self.assertEqual(rows, {"0001": 4, "0002": 1, "0003": 5, "0004": 5, "0005": 1})

    def test_new_store_accepts_only_1_to_5_star_ratings(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = UserStore(Path(tmp) / "fresh.db")
            try:
                # create user row directly for constraint test
                store.create_user("Ada", "ada@example.com", "correct horse")
                store.add_history(1, "0001")
                store.save_rating(1, "0001", 5)
                row = store._conn.execute("SELECT rating FROM ratings WHERE user_id=1 AND isbn='0001'").fetchone()
                self.assertEqual(row["rating"], 5)
                with self.assertRaises(Exception):
                    store.save_rating(1, "0001", 0)
                with self.assertRaises(Exception):
                    store.save_rating(1, "0001", 6)
            finally:
                store.close()
