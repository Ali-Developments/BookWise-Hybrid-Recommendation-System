/**
 * BookWise Recommendation Engine for Cloudflare Workers + D1.
 *
 * Implements all 5 recommendation families + Hybrid RRF (k=60) using real
 * precomputed artifacts exported from src/api/service.py into D1:
 *   1. Demographic Filtering (age_location -> age -> location -> global)
 *   2. Knowledge-Based Filtering (hard SQL constraints + preference ranking)
 *   3. Content-Based Filtering (precomputed TF-IDF similar_books + cold_start)
 *   4. Item-Based Collaborative Filtering (bucketed cosine neighbors + mean-centered prediction)
 *   5. Explicit Matrix Factorization (exact mu + b_u + b_i + dot(p_u, q_i) clipped [1, 10])
 *   6. Hybrid RRF (all 8 route_scenario rules, tie-break (-score, -sources.length, +isbn))
 */

export const BUCKETS = 512;
export const RRF_K = 60;
const POOL_PER_SOURCE = 50;

const AGE_BANDS: Array<[number, number]> = [
  [0, 17],
  [18, 24],
  [25, 34],
  [35, 44],
  [45, 54],
  [55, 64],
  [65, 120],
];

export interface Constraints {
  author?: string | null;
  publisher?: string | null;
  title_contains?: string | null;
  year_from?: number | null;
  year_to?: number | null;
  preferred_authors?: string[];
  preferred_publishers?: string[];
}

export interface HybridQuery {
  user_id?: number | null;
  history?: Record<string, number> | null;
  age?: number | null;
  location?: string | null;
  query_isbn?: string | null;
  constraints?: Constraints | null;
  exclude_isbns?: string[];
  top_n?: number;
}

export interface RecommendedItem {
  rank: number;
  isbn: string;
  title: string | null;
  author: string | null;
  cover_url: string | null;
  score: number;
  contributing: Array<{ source: string; rank: number; score: number; explanation: string | null }>;
  explanation: string;
  fallback_level: "popularity" | null;
}

export interface HybridResult {
  items: RecommendedItem[];
  scenario: string;
  strategy: string;
  reason: "no_candidates" | null;
}

export interface KnowledgeResult {
  items: Array<{
    rank: number;
    isbn: string;
    title: string | null;
    author: string | null;
    cover_url: string | null;
    publisher: string | null;
    publication_year: number | null;
    preference_score: number;
    matched_constraints: string[];
    matched_preferences: string[];
    explanation: string;
  }>;
  reason: "no_candidates" | null;
}

export interface CatalogRow {
  isbn: string;
  title: string | null;
  author: string | null;
  publisher: string | null;
  publication_year: number | null;
  cover_url: string | null;
  popularity?: number;
}

type MfPayload = Record<string, number[]>; // [bias, ...factors]
type CfPayload = Record<string, { m: number; n: Array<[string, number]> }>;
type ProfilePayload = Record<string, [number | null, string | null, number, number]>; // [age, loc, hasHistory, mean]
type HistoryPayload = Record<string, Array<[string, number]>>;
type ContentSimPayload = Record<string, Array<[string, number, string]>>;
type DemoItem = { isbn: string; score: number; count: number; mean: number };
type PopItem = { rank: number; isbn: string; score: number; explanation: string };

export function fnv1aBucket(text: string, n = BUCKETS): number {
  const bytes = new TextEncoder().encode(text);
  let h = 0x811c9dc5;
  for (let i = 0; i < bytes.length; i++) {
    h ^= bytes[i];
    h = Math.imul(h, 0x01000193) >>> 0;
  }
  return h % n;
}

export function ageBand(age: number | null | undefined): string | null {
  if (age === null || age === undefined || !Number.isFinite(age)) return null;
  const a = Math.trunc(age);
  for (const [lo, hi] of AGE_BANDS) {
    if (a >= lo && a <= hi) return `${lo}-${hi}`;
  }
  return null;
}

export function normalizeLocation(loc: string | null | undefined): string | null {
  if (!loc || typeof loc !== "string") return null;
  const clean = loc.trim().toLowerCase().replace(/\s+/g, " ");
  return clean.length > 0 ? clean : null;
}

export function hasConstraints(c: Constraints | null | undefined): boolean {
  if (!c) return false;
  return Boolean(
    (c.author && c.author.trim()) ||
      (c.publisher && c.publisher.trim()) ||
      (c.title_contains && c.title_contains.trim()) ||
      (c.year_from !== null && c.year_from !== undefined) ||
      (c.year_to !== null && c.year_to !== undefined) ||
      (c.preferred_authors && c.preferred_authors.length > 0) ||
      (c.preferred_publishers && c.preferred_publishers.length > 0),
  );
}

export class D1Recommender {
  constructor(private readonly db: D1Database) {}

  async getMeta(): Promise<Record<string, string>> {
    const res = await this.db.prepare("SELECT key, value FROM system_meta").all<{ key: string; value: string }>();
    const map: Record<string, string> = {};
    for (const row of res.results ?? []) map[row.key] = row.value;
    return map;
  }

  async getJsonArtifact<T>(key: string): Promise<T | null> {
    const row = await this.db
      .prepare("SELECT payload FROM json_artifacts WHERE key = ?")
      .bind(key)
      .first<{ payload: string }>();
    if (!row) return null;
    return JSON.parse(row.payload) as T;
  }

  async getCatalogMap(isbns: string[]): Promise<Map<string, CatalogRow>> {
    const map = new Map<string, CatalogRow>();
    const unique = [...new Set(isbns.filter((x) => typeof x === "string" && x.length > 0))];
    if (unique.length === 0) return map;
    // Chunk to stay well under D1 SQL bind parameter limit (100)
    for (let i = 0; i < unique.length; i += 80) {
      const slice = unique.slice(i, i + 80);
      const placeholders = slice.map(() => "?").join(",");
      const res = await this.db
        .prepare(
          `SELECT isbn, title, author, publisher, publication_year, cover_url, popularity
           FROM catalog WHERE isbn IN (${placeholders})`,
        )
        .bind(...slice)
        .all<CatalogRow>();
      for (const row of res.results ?? []) map.set(row.isbn, row);
    }
    return map;
  }

  async getReaderProfile(userId: number): Promise<[number | null, string | null, number, number] | null> {
    const b = userId % BUCKETS;
    const row = await this.db
      .prepare("SELECT payload FROM reader_profiles_buckets WHERE bucket = ?")
      .bind(b)
      .first<{ payload: string }>();
    if (!row) return null;
    const map = JSON.parse(row.payload) as ProfilePayload;
    return map[String(userId)] ?? null;
  }

  async getReaderHistory(userId: number): Promise<Array<[string, number]>> {
    const b = userId % BUCKETS;
    const row = await this.db
      .prepare("SELECT payload FROM reader_history_buckets WHERE bucket = ?")
      .bind(b)
      .first<{ payload: string }>();
    if (!row) return [];
    const map = JSON.parse(row.payload) as HistoryPayload;
    return map[String(userId)] ?? [];
  }

  async getMfUser(userId: number): Promise<number[] | null> {
    const b = userId % BUCKETS;
    const row = await this.db
      .prepare("SELECT payload FROM mf_users_buckets WHERE bucket = ?")
      .bind(b)
      .first<{ payload: string }>();
    if (!row) return null;
    const map = JSON.parse(row.payload) as MfPayload;
    return map[String(userId)] ?? null;
  }

  async getMfItem(isbn: string): Promise<number[] | null> {
    const b = fnv1aBucket(isbn);
    const row = await this.db
      .prepare("SELECT payload FROM mf_items_buckets WHERE bucket = ?")
      .bind(b)
      .first<{ payload: string }>();
    if (!row) return null;
    const map = JSON.parse(row.payload) as MfPayload;
    return map[isbn] ?? null;
  }

  async getCfItems(isbns: string[]): Promise<Map<string, { m: number; n: Array<[string, number]> }>> {
    const out = new Map<string, { m: number; n: Array<[string, number]> }>();
    const byBucket = new Map<number, string[]>();
    for (const isbn of new Set(isbns)) {
      const b = fnv1aBucket(isbn);
      if (!byBucket.has(b)) byBucket.set(b, []);
      byBucket.get(b)!.push(isbn);
    }
    const buckets = [...byBucket.keys()];
    if (buckets.length === 0) return out;
    const placeholders = buckets.map(() => "?").join(",");
    const res = await this.db
      .prepare(`SELECT bucket, payload FROM item_cf_buckets WHERE bucket IN (${placeholders})`)
      .bind(...buckets)
      .all<{ bucket: number; payload: string }>();
    for (const row of res.results ?? []) {
      const parsed = JSON.parse(row.payload) as CfPayload;
      for (const isbn of byBucket.get(row.bucket) ?? []) {
        if (parsed[isbn]) out.set(isbn, parsed[isbn]);
      }
    }
    return out;
  }

  async getContentSimilar(isbn: string): Promise<Array<[string, number, string]>> {
    const b = fnv1aBucket(isbn);
    const row = await this.db
      .prepare("SELECT payload FROM content_similar_buckets WHERE bucket = ?")
      .bind(b)
      .first<{ payload: string }>();
    if (!row) return [];
    const map = JSON.parse(row.payload) as ContentSimPayload;
    return map[isbn] ?? [];
  }

  async getDemographicCohort(
    age: number | null | undefined,
    location: string | null | undefined,
  ): Promise<{ level: string; key: string; items: DemoItem[] }> {
    const band = ageBand(age);
    const loc = normalizeLocation(location);

    const candidates: Array<[string, string]> = [];
    if (band && loc) candidates.push(["age_location", `${band}|${loc}`]);
    if (band) candidates.push(["age", band]);
    if (loc) candidates.push(["location", loc]);
    candidates.push(["global", "global"]);

    for (const [level, key] of candidates) {
      const row = await this.db
        .prepare("SELECT payload FROM demographic_rankings WHERE cohort_level = ? AND cohort_key = ?")
        .bind(level, key)
        .first<{ payload: string }>();
      if (row) {
        return { level, key, items: JSON.parse(row.payload) as DemoItem[] };
      }
    }
    return { level: "global", key: "global", items: [] };
  }

  async predictRating(userId: number, isbn: string): Promise<{
    user_id: number;
    isbn: string;
    rating: number;
    model: "explicit_matrix_factorization";
  } | null> {
    const [meta, uVec, iVec] = await Promise.all([
      this.getMeta(),
      this.getMfUser(userId),
      this.getMfItem(isbn),
    ]);
    if (!uVec || !iVec) return null;
    const mu = Number(meta["mf_global_mean"] ?? "7.6");
    const bu = uVec[0];
    const bi = iVec[0];
    let dot = 0;
    const len = Math.min(uVec.length, iVec.length);
    for (let i = 1; i < len; i++) {
      dot += uVec[i] * iVec[i];
    }
    const raw = mu + bu + bi + dot;
    const clipped = Math.max(1.0, Math.min(10.0, raw));
    return {
      user_id: userId,
      isbn,
      rating: clipped,
      model: "explicit_matrix_factorization",
    };
  }

  async recommendKnowledge(constraints: Constraints, topN = 10): Promise<KnowledgeResult> {
    const where: string[] = [];
    const params: Array<string | number> = [];

    if (constraints.author && constraints.author.trim()) {
      where.push("author_search LIKE ?");
      params.push(`%${constraints.author.trim().toLowerCase()}%`);
    }
    if (constraints.publisher && constraints.publisher.trim()) {
      where.push("LOWER(COALESCE(publisher, '')) LIKE ?");
      params.push(`%${constraints.publisher.trim().toLowerCase()}%`);
    }
    if (constraints.title_contains && constraints.title_contains.trim()) {
      where.push("title_search LIKE ?");
      params.push(`%${constraints.title_contains.trim().toLowerCase()}%`);
    }
    if (constraints.year_from !== null && constraints.year_from !== undefined) {
      where.push("publication_year >= ?");
      params.push(Math.trunc(constraints.year_from));
    }
    if (constraints.year_to !== null && constraints.year_to !== undefined) {
      where.push("publication_year <= ?");
      params.push(Math.trunc(constraints.year_to));
    }

    const whereSql = where.length > 0 ? `WHERE ${where.join(" AND ")}` : "";
    const fetchLimit = Math.min(200, Math.max(topN * 4, 40));
    const res = await this.db
      .prepare(
        `SELECT isbn, title, author, publisher, publication_year, cover_url, popularity
         FROM catalog ${whereSql}
         ORDER BY popularity DESC, isbn ASC
         LIMIT ?`,
      )
      .bind(...params, fetchLimit)
      .all<CatalogRow>();

    const rows = res.results ?? [];
    if (rows.length === 0) {
      return { items: [], reason: "no_candidates" };
    }

    const prefAuthors = (constraints.preferred_authors ?? []).map((s) => s.trim().toLowerCase()).filter(Boolean);
    const prefPubs = (constraints.preferred_publishers ?? []).map((s) => s.trim().toLowerCase()).filter(Boolean);

    const reqConstraints: string[] = [];
    if (constraints.author && constraints.author.trim()) reqConstraints.push("author");
    if (constraints.publisher && constraints.publisher.trim()) reqConstraints.push("publisher");
    if (constraints.title_contains && constraints.title_contains.trim()) reqConstraints.push("title_contains");
    if (constraints.year_from !== null && constraints.year_from !== undefined) reqConstraints.push("year_from");
    if (constraints.year_to !== null && constraints.year_to !== undefined) reqConstraints.push("year_to");

    const scored = rows.map((r) => {
      let prefScore = 0;
      const matchedPrefs: string[] = [];
      const aLow = (r.author ?? "").toLowerCase();
      const pLow = (r.publisher ?? "").toLowerCase();
      if (prefAuthors.some((pa) => aLow.includes(pa))) {
        prefScore += 1;
        matchedPrefs.push("preferred_authors");
      }
      if (prefPubs.some((pp) => pLow.includes(pp))) {
        prefScore += 1;
        matchedPrefs.push("preferred_publishers");
      }
      const explanation =
        matchedPrefs.length > 0
          ? `Matches required filters and ${matchedPrefs.join(", ")}.`
          : "Matches all requested knowledge constraints.";
      return { row: r, prefScore, matchedPrefs, explanation };
    });

    scored.sort((a, b) => {
      if (b.prefScore !== a.prefScore) return b.prefScore - a.prefScore;
      const pa = a.row.popularity ?? 0;
      const pb = b.row.popularity ?? 0;
      if (pb !== pa) return pb - pa;
      return a.row.isbn.localeCompare(b.row.isbn);
    });

    return {
      items: scored.slice(0, topN).map((s, idx) => ({
        rank: idx + 1,
        isbn: s.row.isbn,
        title: s.row.title,
        author: s.row.author,
        cover_url: s.row.cover_url,
        publisher: s.row.publisher,
        publication_year: s.row.publication_year,
        preference_score: s.prefScore,
        matched_constraints: reqConstraints,
        matched_preferences: s.matchedPrefs,
        explanation: s.explanation,
      })),
      reason: null,
    };
  }

  private fuseRrf(
    sources: Array<{ name: string; items: Array<{ isbn: string; score?: number; explanation: string }> }>,
    excluded: Set<string>,
    topN: number,
  ): Array<{
    isbn: string;
    score: number;
    contributing: Array<{ source: string; rank: number; score: number; explanation: string | null }>;
    explanation: string;
    fallback_level: "popularity" | null;
  }> {
    const agg = new Map<
      string,
      {
        score: number;
        contributing: Array<{ source: string; rank: number; score: number; explanation: string | null }>;
        explanations: string[];
      }
    >();
    for (const src of sources) {
      const seen = new Set<string>();
      let rank = 0;
      for (const item of src.items) {
        if (excluded.has(item.isbn) || seen.has(item.isbn)) continue;
        seen.add(item.isbn);
        rank += 1;
        if (rank > POOL_PER_SOURCE) break;
        const contrib = 1.0 / (RRF_K + rank);
        const entry = {
          source: src.name,
          rank,
          score: Number((item.score ?? contrib).toFixed(6)),
          explanation: item.explanation || null,
        };
        const cur = agg.get(item.isbn);
        if (cur) {
          cur.score += contrib;
          cur.contributing.push(entry);
          if (item.explanation && !cur.explanations.includes(item.explanation)) {
            cur.explanations.push(item.explanation);
          }
        } else {
          agg.set(item.isbn, {
            score: contrib,
            contributing: [entry],
            explanations: item.explanation ? [item.explanation] : [],
          });
        }
      }
    }
    const ranked = [...agg.entries()].map(([isbn, v]) => {
      const onlyPop = v.contributing.length === 1 && v.contributing[0].source === "popularity";
      return {
        isbn,
        score: v.score,
        contributing: v.contributing,
        explanation: v.explanations[0] ?? `Fused by rrf (score ${v.score.toFixed(6)}).`,
        fallback_level: (onlyPop ? "popularity" : null) as "popularity" | null,
      };
    });
    ranked.sort((a, b) => {
      if (b.score !== a.score) return b.score - a.score;
      if (b.contributing.length !== a.contributing.length) return b.contributing.length - a.contributing.length;
      return a.isbn.localeCompare(b.isbn);
    });
    return ranked.slice(0, topN);
  }

  private async hydrate(
    ranked: Array<{
      isbn: string;
      score: number;
      contributing: Array<{ source: string; rank: number; score: number; explanation: string | null }>;
      explanation: string;
      fallback_level: "popularity" | null;
    }>,
  ): Promise<RecommendedItem[]> {
    const catalog = await this.getCatalogMap(ranked.map((r) => r.isbn));
    return ranked.map((r, idx) => {
      const row = catalog.get(r.isbn);
      return {
        rank: idx + 1,
        isbn: r.isbn,
        title: row?.title ?? null,
        author: row?.author ?? null,
        cover_url: row?.cover_url ?? null,
        score: Number(r.score.toFixed(8)),
        contributing: r.contributing,
        explanation: r.explanation,
        fallback_level: r.fallback_level,
      };
    });
  }

  async recommendHybrid(query: HybridQuery): Promise<HybridResult> {
    const topN = Math.max(1, Math.min(50, Math.trunc(query.top_n ?? 10)));
    const excluded = new Set<string>(query.exclude_isbns ?? []);

    // S5: explicit knowledge constraints take top priority
    if (hasConstraints(query.constraints)) {
      const kn = await this.recommendKnowledge(query.constraints!, Math.max(topN, 20));
      const filtered = kn.items.filter((it) => !excluded.has(it.isbn)).slice(0, topN);
      return {
        items: filtered.map((it, idx) => ({
          rank: idx + 1,
          isbn: it.isbn,
          title: it.title,
          author: it.author,
          cover_url: it.cover_url,
          score: Number((1 / (RRF_K + idx + 1)).toFixed(8)),
          contributing: [{ source: "knowledge", rank: idx + 1, score: it.preference_score, explanation: it.explanation }],
          explanation: it.explanation,
          fallback_level: null,
        })),
        scenario: "S5_explicit_preferences",
        strategy: "rrf",
        reason: filtered.length === 0 ? "no_candidates" : null,
      };
    }

    // S7: seed ISBN -> Content-based similar_books + Popularity fallback
    if (query.query_isbn && query.query_isbn.trim()) {
      const seed = query.query_isbn.trim();
      excluded.add(seed);
      const sims = await this.getContentSimilar(seed);
      if (sims.length > 0) {
        const sources = [
          {
            name: "content",
            items: sims.map(([isbn, sim, expl]) => ({ isbn, score: sim, explanation: expl })),
          },
        ];
        const fused = this.fuseRrf(sources, excluded, topN);
        return {
          items: await this.hydrate(fused),
          scenario: "S7_new_book",
          strategy: "rrf",
          reason: fused.length === 0 ? "no_candidates" : null,
        };
      }
      // Fallback: author-matched books in catalog + popularity
      const seedMeta = await this.getCatalogMap([seed]);
      const seedAuthor = seedMeta.get(seed)?.author;
      const fallbackItems: Array<{ isbn: string; score?: number; explanation: string }> = [];
      if (seedAuthor) {
        const kn = await this.recommendKnowledge({ author: seedAuthor }, 20);
        for (const it of kn.items) {
          if (!excluded.has(it.isbn)) {
            fallbackItems.push({ isbn: it.isbn, score: it.preference_score, explanation: `Same author as seed book (${seedAuthor}).` });
          }
        }
      }
      const pop = (await this.getJsonArtifact<PopItem[]>("popularity_ranking")) ?? [];
      const fused = this.fuseRrf(
        [
          ...(fallbackItems.length ? [{ name: "content", items: fallbackItems }] : []),
          { name: "popularity", items: pop.map((p) => ({ isbn: p.isbn, score: p.score, explanation: p.explanation })) },
        ],
        excluded,
        topN,
      );
      return {
        items: await this.hydrate(fused),
        scenario: "S7_new_book",
        strategy: "rrf",
        reason: null,
      };
    }

    // S4 / S8: supplied history map
    if (query.history && Object.keys(query.history).length > 0) {
      const histIsbns = Object.keys(query.history);
      for (const isbn of histIsbns) excluded.add(isbn);
      const cfMap = await this.getCfItems(histIsbns);
      const usableCf = [...cfMap.entries()];
      if (usableCf.length === 0) {
        const pop = (await this.getJsonArtifact<PopItem[]>("popularity_ranking")) ?? [];
        const fused = this.fuseRrf(
          [{ name: "popularity", items: pop.map((p) => ({ isbn: p.isbn, score: p.score, explanation: p.explanation })) }],
          excluded,
          topN,
        );
        return {
          items: await this.hydrate(fused),
          scenario: "S8_no_usable_history",
          strategy: "rrf",
          reason: null,
        };
      }
      // Score CF neighbors weighted by supplied rating
      const cfScores = new Map<string, number>();
      for (const [seedIsbn, cf] of usableCf) {
        const rating = Number(query.history[seedIsbn] ?? 3);
        for (const [nbr, sim] of cf.n) {
          if (excluded.has(nbr)) continue;
          cfScores.set(nbr, (cfScores.get(nbr) ?? 0) + sim * rating);
        }
      }
      const cfRanked = [...cfScores.entries()]
        .sort((a, b) => (b[1] !== a[1] ? b[1] - a[1] : a[0].localeCompare(b[0])))
        .slice(0, POOL_PER_SOURCE)
        .map(([isbn, score]) => ({ isbn, score, explanation: "Similar to books in your reading history (item-based CF)." }));
      const pop = (await this.getJsonArtifact<PopItem[]>("popularity_ranking")) ?? [];
      const fused = this.fuseRrf(
        [
          { name: "collaborative", items: cfRanked },
          { name: "popularity", items: pop.map((p) => ({ isbn: p.isbn, score: p.score, explanation: p.explanation })) },
        ],
        excluded,
        topN,
      );
      return {
        items: await this.hydrate(fused),
        scenario: "S4_liked_books",
        strategy: "rrf",
        reason: null,
      };
    }

    // S1 / S6: existing user id
    if (query.user_id !== null && query.user_id !== undefined) {
      const uid = Math.trunc(query.user_id);
      const precomputed = await this.getJsonArtifact<
        Record<
          string,
          {
            items: Array<{
              isbn: string;
              score: number;
              contributing?: Array<{ source: string; rank: number; score: number; explanation: string | null }>;
              explanation: string;
              fallback_level?: "popularity" | null;
            }>;
            scenario: string;
            strategy: string;
          }
        >
      >("precomputed_s1");
      if (precomputed && precomputed[String(uid)]) {
        const ref = precomputed[String(uid)];
        const filtered = ref.items
          .filter((it) => !excluded.has(it.isbn))
          .slice(0, topN)
          .map((it) => ({
            isbn: it.isbn,
            score: it.score,
            contributing: it.contributing ?? [],
            explanation: it.explanation,
            fallback_level: it.fallback_level ?? null,
          }));
        if (filtered.length > 0) {
          return {
            items: await this.hydrate(filtered),
            scenario: "S1_existing_user",
            strategy: "rrf",
            reason: null,
          };
        }
      }

      const [profile, uHist] = await Promise.all([
        this.getReaderProfile(uid),
        this.getReaderHistory(uid),
      ]);
      if (profile && uHist.length > 0) {
        for (const [isbn] of uHist) excluded.add(isbn);
        const ratedIsbns = uHist.filter(([, r]) => r > 0).map(([i]) => i).slice(0, 20);
        const cfMap = await this.getCfItems(ratedIsbns);
        const cfScores = new Map<string, number>();
        for (const [seedIsbn, rVal] of uHist) {
          const cf = cfMap.get(seedIsbn);
          if (!cf || rVal <= 0) continue;
          for (const [nbr, sim] of cf.n) {
            if (excluded.has(nbr)) continue;
            cfScores.set(nbr, (cfScores.get(nbr) ?? 0) + sim * (rVal - cf.m));
          }
        }
        const cfRanked = [...cfScores.entries()]
          .sort((a, b) => (b[1] !== a[1] ? b[1] - a[1] : a[0].localeCompare(b[0])))
          .slice(0, POOL_PER_SOURCE)
          .map(([isbn, score]) => ({ isbn, score, explanation: "Item-based CF recommendation from your explicit ratings." }));
        const demo = await this.getDemographicCohort(profile[0], profile[1]);
        const pop = (await this.getJsonArtifact<PopItem[]>("popularity_ranking")) ?? [];
        const fused = this.fuseRrf(
          [
            ...(cfRanked.length ? [{ name: "collaborative", items: cfRanked }] : []),
            ...(demo.items.length
              ? [{ name: "demographic", items: demo.items.map((d) => ({ isbn: d.isbn, score: d.score, explanation: `Demographic cohort (${demo.level}: ${demo.key}).` })) }]
              : []),
            { name: "popularity", items: pop.map((p) => ({ isbn: p.isbn, score: p.score, explanation: p.explanation })) },
          ],
          excluded,
          topN,
        );
        return {
          items: await this.hydrate(fused),
          scenario: "S1_existing_user",
          strategy: "rrf",
          reason: null,
        };
      }

      // S6: unknown or unmapped reader id -> fallback to demographic/popularity
      const pop = (await this.getJsonArtifact<PopItem[]>("popularity_ranking")) ?? [];
      const fused = this.fuseRrf(
        [{ name: "popularity", items: pop.map((p) => ({ isbn: p.isbn, score: p.score, explanation: p.explanation })) }],
        excluded,
        topN,
      );
      return {
        items: await this.hydrate(fused),
        scenario: "S6_incomplete_information",
        strategy: "rrf",
        reason: null,
      };
    }

    // S2: new user with age or location
    if ((query.age !== null && query.age !== undefined) || (query.location && query.location.trim())) {
      const [demo, pop] = await Promise.all([
        this.getDemographicCohort(query.age, query.location),
        this.getJsonArtifact<PopItem[]>("popularity_ranking"),
      ]);
      const fused = this.fuseRrf(
        [
          {
            name: "demographic",
            items: demo.items.map((d) => ({
              isbn: d.isbn,
              score: d.score,
              explanation: `Demographic cohort (${demo.level}: ${demo.key}, Bayesian score ${d.score.toFixed(2)}).`,
            })),
          },
          {
            name: "popularity",
            items: (pop ?? []).map((p) => ({ isbn: p.isbn, score: p.score, explanation: p.explanation })),
          },
        ],
        excluded,
        topN,
      );
      return {
        items: await this.hydrate(fused),
        scenario: "S2_new_user_demographics",
        strategy: "rrf",
        reason: null,
      };
    }

    // S3: cold-start anonymous user (no demographics, no history, no constraints)
    const [demo, cold, pop] = await Promise.all([
      this.getDemographicCohort(null, null),
      this.getJsonArtifact<Array<{ isbn: string; score: number; explanation: string }>>("content_cold_start"),
      this.getJsonArtifact<PopItem[]>("popularity_ranking"),
    ]);
    const fused = this.fuseRrf(
      [
        {
          name: "demographic",
          items: demo.items.map((d) => ({
            isbn: d.isbn,
            score: d.score,
            explanation: `Global demographic ranking (Bayesian score ${d.score.toFixed(2)}).`,
          })),
        },
        {
          name: "content",
          items: (cold ?? []).map((c) => ({ isbn: c.isbn, score: c.score, explanation: c.explanation })),
        },
        {
          name: "popularity",
          items: (pop ?? []).map((p) => ({ isbn: p.isbn, score: p.score, explanation: p.explanation })),
        },
      ],
      excluded,
      topN,
    );
    return {
      items: await this.hydrate(fused),
      scenario: "S3_new_user_without_demographics",
      strategy: "rrf",
      reason: null,
    };
  }
}
