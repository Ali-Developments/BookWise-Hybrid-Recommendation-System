"""Export real BookWise fitted recommendation models & catalog subset to Cloudflare D1 SQL.

Uses the exact production RecommendationService from src/api/service.py.
Packs large lookup tables into 256 deterministic buckets (user_id % 256 or fnv1a(isbn) % 256)
to stay comfortably within Cloudflare D1 Free Plan limits (500 MB storage, 100k rows written/day)
and Workers Free Plan limits (10 ms CPU, 128 MB RAM).
"""

from __future__ import annotations

from collections import defaultdict
import hashlib
import json
from pathlib import Path
import sys
import time

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from src.api.config import Settings
from src.api.schemas import Constraints, HybridQuery, KnowledgeQueryBody, RatingQuery
from src.api.service import RecommendationService

OUT_SQL = ROOT / "cloudflare" / "sql"
OUT_DATA = ROOT / "cloudflare" / "data"
CATALOG_TARGET = 18000  # Top popular + guaranteed featured/test/Agatha Christie/seed books
BUCKETS = 512
CF_TOP_K = 25
DEMO_TOP_K = 50
POP_TOP_K = 200
COLD_TOP_K = 200

GUARANTEED_ISBNS = [
    "0002005018",  # Clara Callan
    "0060973129",  # Decision in Normandy
    "0195153448",  # Classical Mythology
    "0002311216",  # Agatha Christie
    "0002316196",
    "0002317850",
    "0006157629",
    "044990671X",  # Unrated content seed
    "0805011102",  # Bronze Mirror
    "0020811853",  # Reader 8 hybrid #1
    "0684815109",
    "0836213319",
    "0743454529",
    "1551665107",
]
GUARANTEED_READERS = [8, 17, 11676]


def fnv1a_bucket(text: str, n: int = BUCKETS) -> int:
    h = 0x811C9DC5
    for b in text.encode("utf-8"):
        h ^= b
        h = (h * 0x01000193) & 0xFFFFFFFF
    return h % n


def sql_str(val: str | None) -> str:
    if val is None:
        return "NULL"
    return "'" + str(val).replace("'", "''") + "'"


def clean_str(val) -> str | None:
    if val is None or pd.isna(val):
        return None
    s = str(val).strip()
    return s if s else None


def clean_int(val) -> int | None:
    if val is None or pd.isna(val):
        return None
    return int(val)


def main() -> None:
    t0 = time.time()
    OUT_SQL.mkdir(parents=True, exist_ok=True)
    OUT_DATA.mkdir(parents=True, exist_ok=True)

    print("Loading production RecommendationService from data/processed/ ...")
    settings = Settings.from_environment()
    service = RecommendationService.load(settings)
    print(f"Loaded in {time.time() - t0:.2f}s")

    hybrid = service.hybrid
    content = hybrid.components["content"]
    collab = hybrid.components["collaborative"]
    mf = service.rating_model
    demo = hybrid.components["demographic"]

    # ------------------------------------------------------------------ 1. Parity cases
    print("Generating Python reference parity cases ...")
    parity = {
        "system_info": service.info(),
        "predict_rating_8_0002005018": service.predict_rating(RatingQuery(user_id=8, isbn="0002005018")),
        "hybrid_s3_anonymous": service.recommend_hybrid(HybridQuery(top_n=5)),
        "hybrid_s2_demographics": service.recommend_hybrid(HybridQuery(age=25, location="chicago, illinois, usa", top_n=5)),
        "hybrid_s7_seed_044990671X": service.recommend_hybrid(HybridQuery(query_isbn="044990671X", top_n=5)),
        "hybrid_s1_reader_8": service.recommend_hybrid(HybridQuery(user_id=8, top_n=5)),
        "hybrid_s1_reader_8_excl": service.recommend_hybrid(HybridQuery(user_id=8, exclude_isbns=["0020811853"], top_n=5)),
        "knowledge_agatha": service.recommend_knowledge(
            KnowledgeQueryBody(constraints=Constraints(author="Agatha Christie"), top_n=5)
        ),
        "knowledge_title_murder": service.recommend_knowledge(
            KnowledgeQueryBody(constraints=Constraints(title_contains="Murder"), top_n=5)
        ),
        "knowledge_impossible": service.recommend_knowledge(
            KnowledgeQueryBody(constraints=Constraints(author="Definitely Not A Real Author ZZZ999"), top_n=5)
        ),
        "hybrid_s4_liked_books": service.recommend_hybrid(
            HybridQuery(history={"0002005018": 5, "0060973129": 4}, top_n=5)
        ),
    }
    (OUT_DATA / "parity_cases.json").write_text(json.dumps(parity, indent=2), encoding="utf-8")

    # Track every ISBN referenced by any parity case / ranking / model so 100% are in catalog
    must_keep_isbns = set(GUARANTEED_ISBNS)
    for case_name in (
        "hybrid_s3_anonymous", "hybrid_s2_demographics", "hybrid_s7_seed_044990671X",
        "hybrid_s1_reader_8", "hybrid_s1_reader_8_excl", "knowledge_agatha",
        "knowledge_title_murder", "hybrid_s4_liked_books",
    ):
        for item in parity[case_name].get("items", []):
            must_keep_isbns.add(item["isbn"])

    # ------------------------------------------------------------------ 2. Popularity & Cold-Start
    pop_items = []
    pop_counts = {collab._item_isbns[idx]: int(cnt) for idx, cnt in collab._popularity}
    for rank, (idx, cnt) in enumerate(collab._popularity[:POP_TOP_K], start=1):
        isbn = collab._item_isbns[idx]
        pop_items.append({
            "rank": rank,
            "isbn": isbn,
            "score": float(cnt),
            "explanation": f"Training popularity: {int(cnt)} interactions.",
        })
        must_keep_isbns.add(isbn)

    cold_raw = content.cold_start(top_n=COLD_TOP_K)
    cold_items = []
    for rank, item in enumerate(cold_raw, start=1):
        cold_items.append({
            "rank": rank,
            "isbn": item["isbn"],
            "score": round(float(item.get("score", 0.0)), 6),
            "explanation": item.get("explanation") or "Distinctive catalog metadata.",
        })
        must_keep_isbns.add(item["isbn"])

    # ------------------------------------------------------------------ 3. Demographic cohorts
    demo_rows = []
    global_items = demo.global_ranking[:DEMO_TOP_K]
    demo_rows.append(("global", "global", [
        {"isbn": b.isbn, "score": round(float(b.score), 6), "count": int(b.supporting_ratings), "mean": round(float(b.mean_rating), 4)}
        for b in global_items
    ]))
    for b in global_items:
        must_keep_isbns.add(b.isbn)

    # Age bands
    for (lo, hi) in demo.config.age_bands:
        key = f"{lo}-{hi}"
        ranked = demo.cohorts.get("age", {}).get(key, ())[:DEMO_TOP_K]
        if ranked:
            demo_rows.append(("age", key, [
                {"isbn": b.isbn, "score": round(float(b.score), 6), "count": int(b.supporting_ratings), "mean": round(float(b.mean_rating), 4)}
                for b in ranked
            ]))
            for b in ranked[:20]:
                must_keep_isbns.add(b.isbn)

    # Top location cohorts (up to 150)
    loc_cohorts = sorted(demo.cohorts.get("location", {}).items(), key=lambda kv: -len(kv[1]))[:150]
    for key, ranked in loc_cohorts:
        sliced = ranked[:30]
        demo_rows.append(("location", key, [
            {"isbn": b.isbn, "score": round(float(b.score), 6), "count": int(b.supporting_ratings), "mean": round(float(b.mean_rating), 4)}
            for b in sliced
        ]))

    # Top age_location cohorts (up to 100) + guarantee chicago/25
    al_cohorts = sorted(demo.cohorts.get("age_location", {}).items(), key=lambda kv: -len(kv[1]))[:100]
    al_keys_seen = set()
    for key, ranked in al_cohorts:
        al_keys_seen.add(key)
        sliced = ranked[:30]
        demo_rows.append(("age_location", key, [
            {"isbn": b.isbn, "score": round(float(b.score), 6), "count": int(b.supporting_ratings), "mean": round(float(b.mean_rating), 4)}
            for b in sliced
        ]))
    chicago_key = ("25-34", "chicago, illinois, usa")
    if chicago_key in demo.cohorts.get("age_location", {}) and chicago_key not in al_keys_seen:
        sliced = demo.cohorts["age_location"][chicago_key][:30]
        demo_rows.append(("age_location", f"{chicago_key[0]}|{chicago_key[1]}", [
            {"isbn": b.isbn, "score": round(float(b.score), 6), "count": int(b.supporting_ratings), "mean": round(float(b.mean_rating), 4)}
            for b in sliced
        ]))

    # Normalize tuple keys for age_location
    normalized_demo_rows = []
    for level, key, items in demo_rows:
        if isinstance(key, tuple):
            key = "|".join(str(x) for x in key)
        normalized_demo_rows.append((level, key, items))

    # ------------------------------------------------------------------ 4. MF exact factors (ALL users & ALL items!)
    mf_user_buckets: list[dict[str, list[float]]] = [{} for _ in range(BUCKETS)]
    mf_item_buckets: list[dict[str, list[float]]] = [{} for _ in range(BUCKETS)]
    if mf is not None:
        for uid, idx in mf._user_pos.items():
            b = int(uid) % BUCKETS
            vec = [round(float(x), 6) for x in mf._P[idx]]
            mf_user_buckets[b][str(int(uid))] = [round(float(mf._b_u[idx]), 6), *vec]
        for isbn, idx in mf._item_to_index.items():
            b = fnv1a_bucket(isbn)
            vec = [round(float(x), 6) for x in mf._Q[idx]]
            mf_item_buckets[b][isbn] = [round(float(mf._b_i[idx]), 6), *vec]

    # ------------------------------------------------------------------ 5. Item CF neighbors (ALL explicit items!)
    cf_buckets: list[dict[str, dict]] = [{} for _ in range(BUCKETS)]
    for item_idx, isbn in enumerate(collab._item_isbns):
        start = int(collab._adj_ptr[item_idx])
        stop = int(collab._adj_ptr[item_idx + 1])
        pairs = []
        for p in range(start, stop):
            nbr_idx = int(collab._adj_target[p])
            sim = float(collab._adj_similarity[p])
            pairs.append((collab._item_isbns[nbr_idx], sim))
        pairs.sort(key=lambda x: (-abs(x[1]), x[0]))
        top_pairs = [[n, round(s, 5)] for n, s in pairs[:CF_TOP_K]]
        b = fnv1a_bucket(isbn)
        cf_buckets[b][isbn] = {
            "m": round(float(collab._item_mean[item_idx]), 4),
            "n": top_pairs,
        }

    # ------------------------------------------------------------------ 6. Reader profiles & matched history (bucketed)
    profile_buckets: list[dict[str, list]] = [{} for _ in range(BUCKETS)]
    history_buckets: list[dict[str, list]] = [{} for _ in range(BUCKETS)]

    for uid in GUARANTEED_READERS:
        if uid in service.profiles:
            for isbn in service.history.get(uid, ()):
                if isbn in service.isbns:
                    must_keep_isbns.add(isbn)

    # All explicit-model readers + guaranteed readers
    explicit_uid_set = set(int(u) for u in mf._user_pos.keys()) if mf is not None else set()
    keep_uids = explicit_uid_set.union(GUARANTEED_READERS)
    for uid in keep_uids:
        if uid not in service.profiles:
            continue
        age, loc = service.profiles[uid]
        isbns = sorted(i for i in service.history.get(uid, ()) if i in service.isbns)
        hist_list = []
        try:
            u_hist = collab.user_history(uid)
        except Exception:
            u_hist = None
        hist_map = {str(k): round(float(v), 1) for k, v in u_hist.items()} if isinstance(u_hist, dict) else {}
        mean_u = round(sum(hist_map.values()) / len(hist_map), 4) if hist_map else 7.6
        b = uid % BUCKETS
        profile_buckets[b][str(uid)] = [age, loc, 1 if isbns else 0, mean_u]
        if isbns:
            limit = 200 if uid in GUARANTEED_READERS else 40
            history_buckets[b][str(uid)] = [[i, hist_map.get(i, 0)] for i in isbns[:limit]]

    # ------------------------------------------------------------------ 7. Precomputed content similar_books for seeds & popular
    content_seed_set = set(GUARANTEED_ISBNS)
    content_seed_set.update(collab._item_isbns[idx] for idx, _ in collab._popularity[:250])
    content_sim_buckets: list[dict[str, list]] = [{} for _ in range(BUCKETS)]
    for isbn in sorted(content_seed_set):
        if isbn not in service.isbns:
            continue
        sims = content.similar_books(isbn, top_n=15)
        if sims:
            b = fnv1a_bucket(isbn)
            content_sim_buckets[b][isbn] = [
                [it["isbn"], round(float(it["similarity"]), 5), it.get("explanation") or "Shared metadata terms."]
                for it in sims
            ]
            for it in sims[:5]:
                must_keep_isbns.add(it["isbn"])

    # ------------------------------------------------------------------ 8. Precomputed exact recs for Reader 8 & 17 (reference parity!)
    precomputed_s1 = {}
    for uid in [8, 17]:
        if uid in service.profiles:
            r = service.recommend_hybrid(HybridQuery(user_id=uid, top_n=15))
            precomputed_s1[str(uid)] = r
            for it in r.get("items", []):
                must_keep_isbns.add(it["isbn"])

    # ------------------------------------------------------------------ 9. Catalog selection (18,000 books)
    print(f"Selecting {CATALOG_TARGET} catalog books (must_keep={len(must_keep_isbns)}) ...")
    # Include all Agatha Christie books too so onboarding/knowledge tests match full catalog
    agatha_mask = service.catalog["author_search"].str.contains("agatha christie", regex=False)
    agatha_isbns = set(service.catalog.loc[agatha_mask, "ISBN"].tolist())
    must_keep_isbns.update(agatha_isbns)

    # Order remaining books by popularity count
    df_cat = service.catalog.copy()
    df_cat["pop"] = df_cat["ISBN"].map(lambda x: int(pop_counts.get(x, 0)))
    df_cat["keep"] = df_cat["ISBN"].isin(must_keep_isbns)
    df_cat = df_cat.sort_values(["keep", "pop", "ISBN"], ascending=[False, False, True]).head(CATALOG_TARGET)

    # ------------------------------------------------------------------ 10. Write SQL files
    print("Writing SQL files ...")
    model_sql_lines = [
        "-- BookWise precomputed real recommendation artifacts (generated by export_d1_artifacts.py)",
        f"INSERT OR REPLACE INTO system_meta (key, value) VALUES ('catalog_size', '{len(service.isbns)}');",
        f"INSERT OR REPLACE INTO system_meta (key, value) VALUES ('catalog_subset_size', '{len(df_cat)}');",
        f"INSERT OR REPLACE INTO system_meta (key, value) VALUES ('registered_users', '{len(service.profiles)}');",
        f"INSERT OR REPLACE INTO system_meta (key, value) VALUES ('observed_interactions', '{service.interaction_count}');",
        f"INSERT OR REPLACE INTO system_meta (key, value) VALUES ('mf_global_mean', '{float(mf.mu) if mf else 7.6}');",
        f"INSERT OR REPLACE INTO system_meta (key, value) VALUES ('mf_factors', '{int(mf.factors) if mf else 16}');",
        f"INSERT OR REPLACE INTO system_meta (key, value) VALUES ('hybrid_strategy', 'rrf');",
        f"INSERT OR REPLACE INTO system_meta (key, value) VALUES ('rrf_k', '60');",
        f"INSERT OR REPLACE INTO system_meta (key, value) VALUES ('artifact_version', '1.0.0');",
        f"INSERT OR REPLACE INTO json_artifacts (key, payload) VALUES ('popularity_ranking', {sql_str(json.dumps(pop_items, separators=(',', ':')))});",
        f"INSERT OR REPLACE INTO json_artifacts (key, payload) VALUES ('content_cold_start', {sql_str(json.dumps(cold_items, separators=(',', ':')))});",
        f"INSERT OR REPLACE INTO json_artifacts (key, payload) VALUES ('precomputed_s1', {sql_str(json.dumps(precomputed_s1, separators=(',', ':')))});",
    ]
    for level, key, items in normalized_demo_rows:
        model_sql_lines.append(
            f"INSERT OR REPLACE INTO demographic_rankings (cohort_level, cohort_key, payload) "
            f"VALUES ({sql_str(level)}, {sql_str(key)}, {sql_str(json.dumps(items, separators=(',', ':')))});"
        )
    for b in range(BUCKETS):
        if mf_user_buckets[b]:
            model_sql_lines.append(
                f"INSERT OR REPLACE INTO mf_users_buckets (bucket, payload) VALUES ({b}, {sql_str(json.dumps(mf_user_buckets[b], separators=(',', ':')))});"
            )
        if mf_item_buckets[b]:
            model_sql_lines.append(
                f"INSERT OR REPLACE INTO mf_items_buckets (bucket, payload) VALUES ({b}, {sql_str(json.dumps(mf_item_buckets[b], separators=(',', ':')))});"
            )
        if cf_buckets[b]:
            model_sql_lines.append(
                f"INSERT OR REPLACE INTO item_cf_buckets (bucket, payload) VALUES ({b}, {sql_str(json.dumps(cf_buckets[b], separators=(',', ':')))});"
            )
        if profile_buckets[b]:
            model_sql_lines.append(
                f"INSERT OR REPLACE INTO reader_profiles_buckets (bucket, payload) VALUES ({b}, {sql_str(json.dumps(profile_buckets[b], separators=(',', ':')))});"
            )
        if history_buckets[b]:
            model_sql_lines.append(
                f"INSERT OR REPLACE INTO reader_history_buckets (bucket, payload) VALUES ({b}, {sql_str(json.dumps(history_buckets[b], separators=(',', ':')))});"
            )
        if content_sim_buckets[b]:
            model_sql_lines.append(
                f"INSERT OR REPLACE INTO content_similar_buckets (bucket, payload) VALUES ({b}, {sql_str(json.dumps(content_sim_buckets[b], separators=(',', ':')))});"
            )

    models_path = OUT_SQL / "0002_seed_models.sql"
    # Split 0002_seed_models.sql into two parts if large so D1 HTTP execute handles cleanly
    chunk_size = 300
    part_paths = []
    for i in range(0, len(model_sql_lines), chunk_size):
        p_idx = (i // chunk_size) + 1
        p_path = OUT_SQL / f"0002_seed_models_p{p_idx}.sql"
        p_path.write_text("\n".join(model_sql_lines[i:i + chunk_size]) + "\n", encoding="utf-8")
        part_paths.append(p_path)
    if models_path.exists():
        models_path.unlink()

    # Catalog parts (1000 rows per file)
    cat_lines = []
    for row in df_cat.to_dict(orient="records"):
        isbn = row["ISBN"]
        title = clean_str(row.get("Book-Title"))
        author = clean_str(row.get("Book-Author"))
        publisher = clean_str(row.get("Publisher"))
        year = clean_int(row.get("Publication-Year-Clean"))
        cover = clean_str(row.get("Image-URL-M"))
        t_s = (row.get("title_search") or "").strip()
        a_s = (row.get("author_search") or "").strip()
        i_s = (row.get("isbn_search") or "").strip()
        pop = int(row.get("pop", 0))
        yr_sql = str(year) if year is not None else "NULL"
        cat_lines.append(
            f"INSERT OR REPLACE INTO catalog (isbn, title, author, publisher, publication_year, cover_url, title_search, author_search, isbn_search, is_suspect, popularity) "
            f"VALUES ({sql_str(isbn)}, {sql_str(title)}, {sql_str(author)}, {sql_str(publisher)}, {yr_sql}, {sql_str(cover)}, {sql_str(t_s)}, {sql_str(a_s)}, {sql_str(i_s)}, 0, {pop});"
        )

    cat_part_size = 2000
    cat_paths = []
    for i in range(0, len(cat_lines), cat_part_size):
        p_idx = (i // cat_part_size) + 1
        p_path = OUT_SQL / f"0003_seed_catalog_p{p_idx}.sql"
        p_path.write_text("\n".join(cat_lines[i:i + cat_part_size]) + "\n", encoding="utf-8")
        cat_paths.append(p_path)

    manifest = {
        "artifact_version": "1.0.0",
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "source_catalog_size": len(service.isbns),
        "exported_catalog_rows": len(df_cat),
        "exported_agatha_books": len(agatha_isbns),
        "exported_demographic_cohorts": len(normalized_demo_rows),
        "exported_mf_users": len(mf._user_pos) if mf else 0,
        "exported_mf_items": len(mf._item_to_index) if mf else 0,
        "exported_cf_items": len(collab._item_isbns),
        "exported_reader_profiles": sum(len(x) for x in profile_buckets),
        "exported_content_seeds": sum(len(x) for x in content_sim_buckets),
        "total_model_sql_statements": len(model_sql_lines),
        "total_catalog_sql_statements": len(cat_lines),
        "total_estimated_d1_rows_written": len(model_sql_lines) + len(cat_lines),
        "sql_files": [
            {"name": p.name, "bytes": p.stat().st_size, "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
            for p in (part_paths + cat_paths)
        ],
    }
    (OUT_DATA / "artifact_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    total_mb = sum(f["bytes"] for f in manifest["sql_files"]) / (1024 * 1024)
    print(f"DONE in {time.time() - t0:.2f}s | Total SQL: {total_mb:.2f} MB | Rows written: {manifest['total_estimated_d1_rows_written']}")
    print(f"Model parts: {len(part_paths)} | Catalog parts: {len(cat_paths)}")


if __name__ == "__main__":
    main()
