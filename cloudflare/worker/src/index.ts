/**
 * BookWise Production API — Cloudflare Worker + D1
 *
 * Preserves the FastAPI REST contract from src/api/main.py:
 *   GET  /health
 *   GET  /health/ready
 *   POST /api/v1/auth/register
 *   POST /api/v1/auth/login
 *   POST /api/v1/auth/logout
 *   GET  /api/v1/auth/me
 *   PUT  /api/v1/users/me/preferences
 *   POST /api/v1/users/me/reader-link
 *   POST /api/v1/users/me/history
 *   POST /api/v1/users/me/ratings
 *   POST /api/v1/users/me/recommendations
 *   POST /api/v1/recommendations/hybrid
 *   POST /api/v1/recommendations/knowledge-based
 *   POST /api/v1/predictions/rating
 *   GET  /api/v1/catalog/books
 *   GET  /api/v1/system/info
 */

import {
  expiresIso,
  generateSessionToken,
  hashPassword,
  isValidEmail,
  normalizeEmail,
  nowIso,
  sha256Hex,
  verifyPassword,
} from "./auth";
import { D1Recommender, type Constraints, type HybridQuery } from "./recommender";

export interface Env {
  DB: D1Database;
  BOOK_CORS_ORIGINS?: string;
  BOOK_PBKDF2_ITERATIONS?: string;
}

interface UserRow {
  id: number;
  full_name: string;
  email: string;
  password_hash: string;
  created_at: string;
  dataset_reader_id: number | null;
}

class ApiError extends Error {
  constructor(
    public readonly status: number,
    public readonly code: string,
    message: string,
  ) {
    super(message);
  }
}

function allowedOrigins(env: Env): string[] {
  return (env.BOOK_CORS_ORIGINS ?? "")
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);
}

function corsHeaders(req: Request, env: Env): Headers {
  const headers = new Headers();
  const origin = req.headers.get("Origin");
  const allowed = allowedOrigins(env);
  if (origin && (allowed.includes("*") || allowed.includes(origin) || origin.endsWith(".pages.dev"))) {
    headers.set("Access-Control-Allow-Origin", origin);
    headers.set("Vary", "Origin");
  }
  headers.set("Access-Control-Allow-Methods", "GET, POST, PUT, OPTIONS");
  headers.set("Access-Control-Allow-Headers", "Authorization, Content-Type");
  headers.set("Access-Control-Max-Age", "86400");
  return headers;
}

function jsonResponse(body: unknown, status: number, req: Request, env: Env): Response {
  const headers = corsHeaders(req, env);
  headers.set("Content-Type", "application/json; charset=utf-8");
  return new Response(JSON.stringify(body), { status, headers });
}

function errorResponse(status: number, code: string, message: string, req: Request, env: Env): Response {
  return jsonResponse({ error: { code, message } }, status, req, env);
}

function publicUser(user: UserRow) {
  return {
    id: user.id,
    full_name: user.full_name,
    email: user.email,
    registered_at: user.created_at,
  };
}

function bearerToken(req: Request): string {
  const auth = req.headers.get("Authorization");
  if (!auth || !auth.startsWith("Bearer ")) {
    throw new ApiError(401, "not_authenticated", "Sign in to continue.");
  }
  const token = auth.slice(7).trim();
  if (!token) {
    throw new ApiError(401, "not_authenticated", "Sign in to continue.");
  }
  return token;
}

async function readJson<T>(req: Request): Promise<T> {
  try {
    return (await req.json()) as T;
  } catch {
    throw new ApiError(422, "invalid_request", "The request body must be valid JSON.");
  }
}

async function requireUser(req: Request, env: Env): Promise<{ user: UserRow; tokenDigest: string }> {
  const token = bearerToken(req);
  const digest = await sha256Hex(token);
  const row = await env.DB.prepare(
    `SELECT u.id, u.full_name, u.email, u.password_hash, u.created_at, u.dataset_reader_id, s.expires_at
     FROM sessions s JOIN users u ON u.id = s.user_id
     WHERE s.token_digest = ?`,
  )
    .bind(digest)
    .first<UserRow & { expires_at: string }>();

  if (!row) {
    throw new ApiError(401, "not_authenticated", "Your session is no longer valid.");
  }
  if (Date.parse(row.expires_at) <= Date.now()) {
    await env.DB.prepare("DELETE FROM sessions WHERE token_digest = ?").bind(digest).run();
    throw new ApiError(401, "not_authenticated", "Your session has expired. Sign in again.");
  }
  return { user: row, tokenDigest: digest };
}

async function getPreferences(db: D1Database, userId: number): Promise<{ author: string | null; title_contains: string | null } | null> {
  const row = await db
    .prepare("SELECT author, title_contains FROM preferences WHERE user_id = ?")
    .bind(userId)
    .first<{ author: string | null; title_contains: string | null }>();
  if (!row) return null;
  if (!row.author && !row.title_contains) return null;
  return { author: row.author ?? null, title_contains: row.title_contains ?? null };
}

type UserState = "new_user" | "returning_user" | "existing_dataset_reader";

async function detectState(
  db: D1Database,
  rec: D1Recommender,
  user: UserRow,
): Promise<UserState> {
  if (user.dataset_reader_id !== null) {
    const profile = await rec.getReaderProfile(user.dataset_reader_id);
    if (profile && profile[2] === 1) {
      return "existing_dataset_reader";
    }
  }
  const prefs = await getPreferences(db, user.id);
  if (prefs && (prefs.author || prefs.title_contains)) {
    return "returning_user";
  }
  const anyHist = await db
    .prepare("SELECT 1 FROM history WHERE user_id = ? LIMIT 1")
    .bind(user.id)
    .first();
  if (anyHist) {
    return "returning_user";
  }
  const anyRating = await db
    .prepare("SELECT 1 FROM ratings WHERE user_id = ? LIMIT 1")
    .bind(user.id)
    .first();
  if (anyRating) {
    return "returning_user";
  }
  return "new_user";
}

async function requireCatalogBook(db: D1Database, isbnRaw: unknown): Promise<string> {
  if (typeof isbnRaw !== "string" || !isbnRaw.trim()) {
    throw new ApiError(422, "invalid_request", "A valid non-empty ISBN is required.");
  }
  const isbn = isbnRaw.trim();
  const exists = await db.prepare("SELECT isbn FROM catalog WHERE isbn = ?").bind(isbn).first<{ isbn: string }>();
  if (!exists) {
    throw new ApiError(404, "unknown_isbn", "The requested ISBN is not in the catalog.");
  }
  return isbn;
}

export default {
  async fetch(req: Request, env: Env): Promise<Response> {
    if (req.method === "OPTIONS") {
      return new Response(null, { status: 204, headers: corsHeaders(req, env) });
    }

    const url = new URL(req.url);
    const path = url.pathname;
    const method = req.method;
    const rec = new D1Recommender(env.DB);
    const iterations = Number(env.BOOK_PBKDF2_ITERATIONS ?? "50000") || 50_000;

    try {
      // ------------------------------------------------------------- Health
      if (method === "GET" && path === "/health") {
        return jsonResponse({ status: "ok" }, 200, req, env);
      }

      if (method === "GET" && path === "/health/ready") {
        const meta = await env.DB.prepare("SELECT value FROM system_meta WHERE key = 'artifact_version'")
          .first<{ value: string }>();
        if (!meta) {
          return errorResponse(503, "not_ready", "Recommendation artifacts are not loaded yet.", req, env);
        }
        return jsonResponse({ status: "ready" }, 200, req, env);
      }

      // ------------------------------------------------------------- System info
      if (method === "GET" && path === "/api/v1/system/info") {
        const meta = await rec.getMeta();
        return jsonResponse(
          {
            models: ["demographic", "knowledge_based", "content_based", "collaborative", "explicit_mf", "hybrid"],
            catalog_size: Number(meta["catalog_subset_size"] ?? meta["catalog_size"] ?? "0"),
            source_catalog_size: Number(meta["catalog_size"] ?? "0"),
            registered_users: Number(meta["registered_users"] ?? "0"),
            observed_interactions: Number(meta["observed_interactions"] ?? "0"),
            rating_model_enabled: true,
            hybrid_strategy: meta["hybrid_strategy"] ?? "rrf",
            rrf_k: Number(meta["rrf_k"] ?? "60"),
            runtime: "cloudflare-workers-d1",
            artifact_version: meta["artifact_version"] ?? "1.0.0",
          },
          200,
          req,
          env,
        );
      }

      // ------------------------------------------------------------- Catalog browse
      if (method === "GET" && path === "/api/v1/catalog/books") {
        const q = (url.searchParams.get("q") ?? "").trim().toLowerCase();
        const pageRaw = Number(url.searchParams.get("page") ?? "1");
        const sizeRaw = Number(url.searchParams.get("page_size") ?? "12");
        if (!Number.isInteger(pageRaw) || pageRaw < 1 || !Number.isInteger(sizeRaw) || sizeRaw < 1 || sizeRaw > 50) {
          throw new ApiError(422, "invalid_request", "page must be >= 1 and page_size must be between 1 and 50.");
        }
        const offset = (pageRaw - 1) * sizeRaw;
        let total = 0;
        let rows: Array<{
          isbn: string;
          title: string | null;
          author: string | null;
          publisher: string | null;
          publication_year: number | null;
          cover_url: string | null;
        }> = [];

        if (q) {
          const like = `%${q}%`;
          const cnt = await env.DB.prepare(
            "SELECT COUNT(*) AS cnt FROM catalog WHERE title_search LIKE ? OR author_search LIKE ? OR isbn_search LIKE ?",
          )
            .bind(like, like, like)
            .first<{ cnt: number }>();
          total = cnt?.cnt ?? 0;
          const res = await env.DB.prepare(
            `SELECT isbn, title, author, publisher, publication_year, cover_url
             FROM catalog
             WHERE title_search LIKE ? OR author_search LIKE ? OR isbn_search LIKE ?
             ORDER BY popularity DESC, isbn ASC
             LIMIT ? OFFSET ?`,
          )
            .bind(like, like, like, sizeRaw, offset)
            .all<typeof rows[number]>();
          rows = res.results ?? [];
        } else {
          const cnt = await env.DB.prepare("SELECT COUNT(*) AS cnt FROM catalog").first<{ cnt: number }>();
          total = cnt?.cnt ?? 0;
          const res = await env.DB.prepare(
            `SELECT isbn, title, author, publisher, publication_year, cover_url
             FROM catalog
             ORDER BY popularity DESC, isbn ASC
             LIMIT ? OFFSET ?`,
          )
            .bind(sizeRaw, offset)
            .all<typeof rows[number]>();
          rows = res.results ?? [];
        }

        const totalPages = Math.max(1, Math.ceil(total / sizeRaw));
        return jsonResponse(
          {
            items: rows.map((r) => ({
              isbn: r.isbn,
              title: r.title,
              author: r.author,
              publisher: r.publisher,
              publication_year: r.publication_year,
              cover_url: r.cover_url,
            })),
            query: q,
            page: pageRaw,
            page_size: sizeRaw,
            total,
            total_pages: totalPages,
          },
          200,
          req,
          env,
        );
      }

      // ------------------------------------------------------------- Auth: register
      if (method === "POST" && path === "/api/v1/auth/register") {
        const body = await readJson<{ full_name?: string; email?: string; password?: string }>(req);
        const fullName = typeof body.full_name === "string" ? body.full_name.trim() : "";
        const email = typeof body.email === "string" ? normalizeEmail(body.email) : "";
        const password = typeof body.password === "string" ? body.password : "";

        if (fullName.length < 2 || fullName.length > 120) {
          throw new ApiError(422, "invalid_request", "Full name must be between 2 and 120 characters.");
        }
        if (!isValidEmail(email)) {
          throw new ApiError(422, "invalid_request", "Enter a valid email address.");
        }
        if (password.length < 8 || password.length > 128) {
          throw new ApiError(422, "invalid_request", "Password must be at least 8 characters.");
        }

        const existing = await env.DB.prepare("SELECT id FROM users WHERE email = ?").bind(email).first();
        if (existing) {
          throw new ApiError(409, "email_exists", "An account with this email already exists.");
        }

        const pwHash = await hashPassword(password, iterations);
        const createdAt = nowIso();
        const insert = await env.DB.prepare(
          "INSERT INTO users (full_name, email, password_hash, created_at) VALUES (?, ?, ?, ?)",
        )
          .bind(fullName, email, pwHash, createdAt)
          .run();

        const userId = Number(insert.meta.last_row_id);
        const token = generateSessionToken();
        const digest = await sha256Hex(token);
        await env.DB.prepare(
          "INSERT INTO sessions (token_digest, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
        )
          .bind(digest, userId, createdAt, expiresIso())
          .run();

        const user: UserRow = {
          id: userId,
          full_name: fullName,
          email,
          password_hash: pwHash,
          created_at: createdAt,
          dataset_reader_id: null,
        };
        return jsonResponse({ token, user: publicUser(user) }, 201, req, env);
      }

      // ------------------------------------------------------------- Auth: login
      if (method === "POST" && path === "/api/v1/auth/login") {
        const body = await readJson<{ email?: string; password?: string }>(req);
        const email = typeof body.email === "string" ? normalizeEmail(body.email) : "";
        const password = typeof body.password === "string" ? body.password : "";
        if (!email || !password) {
          throw new ApiError(422, "invalid_request", "Email and password are required.");
        }

        const user = await env.DB.prepare(
          "SELECT id, full_name, email, password_hash, created_at, dataset_reader_id FROM users WHERE email = ?",
        )
          .bind(email)
          .first<UserRow>();
        if (!user || !(await verifyPassword(password, user.password_hash))) {
          throw new ApiError(401, "invalid_credentials", "Incorrect email or password.");
        }

        const token = generateSessionToken();
        const digest = await sha256Hex(token);
        await env.DB.prepare(
          "INSERT INTO sessions (token_digest, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
        )
          .bind(digest, user.id, nowIso(), expiresIso())
          .run();

        return jsonResponse({ token, user: publicUser(user) }, 200, req, env);
      }

      // ------------------------------------------------------------- Auth: logout
      if (method === "POST" && path === "/api/v1/auth/logout") {
        const token = bearerToken(req);
        const digest = await sha256Hex(token);
        const res = await env.DB.prepare("DELETE FROM sessions WHERE token_digest = ?").bind(digest).run();
        if ((res.meta.changes ?? 0) === 0) {
          throw new ApiError(401, "not_authenticated", "Your session is no longer valid.");
        }
        return jsonResponse({ status: "ok" }, 200, req, env);
      }

      // ------------------------------------------------------------- Auth: me
      if (method === "GET" && path === "/api/v1/auth/me") {
        const { user } = await requireUser(req, env);
        const [state, prefs, histRes, rateRes] = await Promise.all([
          detectState(env.DB, rec, user),
          getPreferences(env.DB, user.id),
          env.DB.prepare("SELECT isbn, added_at FROM history WHERE user_id = ? ORDER BY added_at DESC")
            .bind(user.id)
            .all<{ isbn: string; added_at: string }>(),
          env.DB.prepare("SELECT isbn, rating, created_at FROM ratings WHERE user_id = ? ORDER BY created_at DESC")
            .bind(user.id)
            .all<{ isbn: string; rating: number; created_at: string }>(),
        ]);

        const histRows = histRes.results ?? [];
        const rateRows = rateRes.results ?? [];
        const rateByIsbn = new Map<string, number>();
        for (const r of rateRows) rateByIsbn.set(r.isbn, r.rating);
        const datasetHist =
          user.dataset_reader_id !== null ? await rec.getReaderHistory(user.dataset_reader_id) : [];
        const allIsbns = [
          ...histRows.map((r) => r.isbn),
          ...rateRows.map((r) => r.isbn),
          ...datasetHist.slice(0, 50).map(([i]) => i),
        ];
        const catMap = await rec.getCatalogMap(allIsbns);

        const appHistory: Array<{
          isbn: string;
          title: string | null;
          author: string | null;
          added_at: string | null;
          rating: number | null;
          source: "app" | "bookcrossing";
        }> = histRows.map((h) => {
          const b = catMap.get(h.isbn);
          return {
            isbn: h.isbn,
            title: b?.title ?? null,
            author: b?.author ?? null,
            added_at: h.added_at,
            rating: rateByIsbn.get(h.isbn) ?? null,
            source: "app",
          };
        });
        const seenIsbns = new Set(appHistory.map((h) => h.isbn));
        for (const [isbn, rVal] of datasetHist.slice(0, 50)) {
          if (seenIsbns.has(isbn)) continue;
          const b = catMap.get(isbn);
          appHistory.push({
            isbn,
            title: b?.title ?? null,
            author: b?.author ?? null,
            added_at: null,
            rating: rVal > 0 ? rVal : null,
            source: "bookcrossing" as const,
          });
        }

        return jsonResponse(
          {
            user: publicUser(user),
            state,
            dataset_reader_id: user.dataset_reader_id,
            preferences: prefs,
            history: appHistory,
            ratings: rateRows.map((r) => {
              const b = catMap.get(r.isbn);
              return {
                isbn: r.isbn,
                title: b?.title ?? null,
                author: b?.author ?? null,
                rating: r.rating,
                created_at: r.created_at,
              };
            }),
          },
          200,
          req,
          env,
        );
      }

      // ------------------------------------------------------------- Preferences
      if (method === "PUT" && path === "/api/v1/users/me/preferences") {
        const { user } = await requireUser(req, env);
        const body = await readJson<{ author?: string | null; title_contains?: string | null }>(req);
        const author = typeof body.author === "string" && body.author.trim() ? body.author.trim() : null;
        const titleContains =
          typeof body.title_contains === "string" && body.title_contains.trim() ? body.title_contains.trim() : null;

        await env.DB.prepare(
          `INSERT INTO preferences (user_id, author, title_contains, updated_at)
           VALUES (?, ?, ?, ?)
           ON CONFLICT(user_id) DO UPDATE SET
             author = excluded.author,
             title_contains = excluded.title_contains,
             updated_at = excluded.updated_at`,
        )
          .bind(user.id, author, titleContains, nowIso())
          .run();

        const prefs = author || titleContains ? { author, title_contains: titleContains } : null;
        const state = await detectState(env.DB, rec, user);
        return jsonResponse({ preferences: prefs, state }, 200, req, env);
      }

      // ------------------------------------------------------------- Reader link
      if (method === "POST" && path === "/api/v1/users/me/reader-link") {
        const { user } = await requireUser(req, env);
        const body = await readJson<{ reader_id?: number }>(req);
        const readerId = Number(body.reader_id);
        if (!Number.isInteger(readerId) || readerId < 1) {
          throw new ApiError(422, "invalid_request", "reader_id must be a positive integer.");
        }
        const profile = await rec.getReaderProfile(readerId);
        if (!profile) {
          throw new ApiError(404, "unknown_reader", "That Book-Crossing reader id is not in the loaded index.");
        }
        if (profile[2] !== 1) {
          throw new ApiError(409, "no_usable_history", "That reader id has no usable catalog history.");
        }
        const existingOwner = await env.DB.prepare("SELECT id FROM users WHERE dataset_reader_id = ? AND id != ?")
          .bind(readerId, user.id)
          .first();
        if (existingOwner) {
          throw new ApiError(409, "reader_already_linked", "That reader id is already linked to another account.");
        }
        await env.DB.prepare("UPDATE users SET dataset_reader_id = ? WHERE id = ?").bind(readerId, user.id).run();
        const updated = { ...user, dataset_reader_id: readerId };
        const state = await detectState(env.DB, rec, updated);
        return jsonResponse({ dataset_reader_id: readerId, state }, 200, req, env);
      }

      // ------------------------------------------------------------- History
      if (method === "POST" && path === "/api/v1/users/me/history") {
        const { user } = await requireUser(req, env);
        const body = await readJson<{ isbn?: string }>(req);
        const isbn = await requireCatalogBook(env.DB, body.isbn);
        const addedAt = nowIso();
        await env.DB.prepare(
          `INSERT INTO history (user_id, isbn, added_at) VALUES (?, ?, ?)
           ON CONFLICT(user_id, isbn) DO UPDATE SET added_at = excluded.added_at`,
        )
          .bind(user.id, isbn, addedAt)
          .run();
        const cat = await rec.getCatalogMap([isbn]);
        const b = cat.get(isbn);
        return jsonResponse(
          { isbn, title: b?.title ?? null, author: b?.author ?? null, cover_url: b?.cover_url ?? null, added_at: addedAt },
          200,
          req,
          env,
        );
      }

      // ------------------------------------------------------------- Ratings (1-5 stars)
      if (method === "POST" && path === "/api/v1/users/me/ratings") {
        const { user } = await requireUser(req, env);
        const body = await readJson<{ isbn?: string; rating?: unknown }>(req);
        const isbn = await requireCatalogBook(env.DB, body.isbn);
        const rating = body.rating;
        if (typeof rating !== "number" || !Number.isInteger(rating) || rating < 1 || rating > 5) {
          throw new ApiError(422, "invalid_request", "Application rating must be an integer between 1 and 5 stars.");
        }
        const createdAt = nowIso();
        await env.DB.batch([
          env.DB.prepare(
            `INSERT INTO ratings (user_id, isbn, rating, created_at) VALUES (?, ?, ?, ?)
             ON CONFLICT(user_id, isbn) DO UPDATE SET rating = excluded.rating, created_at = excluded.created_at`,
          ).bind(user.id, isbn, rating, createdAt),
          env.DB.prepare(
            `INSERT INTO history (user_id, isbn, added_at) VALUES (?, ?, ?)
             ON CONFLICT(user_id, isbn) DO UPDATE SET added_at = excluded.added_at`,
          ).bind(user.id, isbn, createdAt),
        ]);
        const cat = await rec.getCatalogMap([isbn]);
        const b = cat.get(isbn);
        return jsonResponse(
          {
            isbn,
            title: b?.title ?? null,
            author: b?.author ?? null,
            cover_url: b?.cover_url ?? null,
            rating,
            created_at: createdAt,
          },
          200,
          req,
          env,
        );
      }

      // ------------------------------------------------------------- Routed account recs
      if (method === "POST" && path === "/api/v1/users/me/recommendations") {
        const { user } = await requireUser(req, env);
        const body = await readJson<{ top_n?: number }>(req);
        const topN = Math.max(1, Math.min(50, Math.trunc(body.top_n ?? 10)));
        const state = await detectState(env.DB, rec, user);
        const histRes = await env.DB.prepare("SELECT isbn FROM history WHERE user_id = ?")
          .bind(user.id)
          .all<{ isbn: string }>();
        const excludeIsbns = (histRes.results ?? []).map((r) => r.isbn);

        if (state === "existing_dataset_reader" && user.dataset_reader_id !== null) {
          const result = await rec.recommendHybrid({
            user_id: user.dataset_reader_id,
            exclude_isbns: excludeIsbns,
            top_n: topN,
          });
          return jsonResponse(
            {
              method: "hybrid",
              state,
              items: result.items,
              reason: result.reason,
            },
            200,
            req,
            env,
          );
        }

        const prefs = await getPreferences(env.DB, user.id);
        if (prefs && (prefs.author || prefs.title_contains)) {
          const kn = await rec.recommendKnowledge(
            {
              author: prefs.author,
              title_contains: prefs.title_contains,
            },
            Math.max(topN, 20),
          );
          const filtered = kn.items.filter((it) => !excludeIsbns.includes(it.isbn)).slice(0, topN);
          return jsonResponse(
            {
              method: "knowledge",
              state,
              items: filtered.map((it) => ({
                isbn: it.isbn,
                title: it.title,
                author: it.author,
                publisher: it.publisher,
                publication_year: it.publication_year,
                preference_score: it.preference_score,
                matched_constraints: it.matched_constraints,
                matched_preferences: it.matched_preferences,
              })),
              reason: filtered.length === 0 ? "no_candidates" : null,
            },
            200,
            req,
            env,
          );
        }

        const cold = await rec.recommendHybrid({ exclude_isbns: excludeIsbns, top_n: topN });
        return jsonResponse(
          {
            method: "cold_start",
            state,
            items: cold.items,
            reason: cold.reason,
          },
          200,
          req,
          env,
        );
      }

      // ------------------------------------------------------------- Hybrid recs
      if (method === "POST" && path === "/api/v1/recommendations/hybrid") {
        const body = await readJson<HybridQuery>(req);
        if (body.top_n !== undefined && (!Number.isInteger(body.top_n) || body.top_n < 1 || body.top_n > 50)) {
          throw new ApiError(422, "invalid_request", "top_n must be an integer between 1 and 50.");
        }
        const result = await rec.recommendHybrid(body);
        return jsonResponse(result, 200, req, env);
      }

      // ------------------------------------------------------------- Knowledge recs
      if (method === "POST" && path === "/api/v1/recommendations/knowledge-based") {
        const body = await readJson<{ constraints?: Constraints; top_n?: number }>(req);
        const topN = body.top_n ?? 10;
        if (!Number.isInteger(topN) || topN < 1 || topN > 50) {
          throw new ApiError(422, "invalid_request", "top_n must be an integer between 1 and 50.");
        }
        const result = await rec.recommendKnowledge(body.constraints ?? {}, topN);
        return jsonResponse(result, 200, req, env);
      }

      // ------------------------------------------------------------- Rating prediction (MF 1-10)
      if (method === "POST" && path === "/api/v1/predictions/rating") {
        const body = await readJson<{ user_id?: number; isbn?: string }>(req);
        if (typeof body.user_id !== "number" || !Number.isInteger(body.user_id) || body.user_id < 1) {
          throw new ApiError(422, "invalid_request", "user_id must be a positive integer.");
        }
        if (typeof body.isbn !== "string" || !body.isbn.trim()) {
          throw new ApiError(422, "invalid_request", "isbn must be a non-empty string.");
        }
        const pred = await rec.predictRating(body.user_id, body.isbn.trim());
        if (!pred) {
          throw new ApiError(404, "prediction_unavailable", "No supported rating prediction for this reader and ISBN.");
        }
        return jsonResponse(pred, 200, req, env);
      }

      return errorResponse(404, "not_found", `Route ${method} ${path} does not exist.`, req, env);
    } catch (err) {
      if (err instanceof ApiError) {
        return errorResponse(err.status, err.code, err.message, req, env);
      }
      console.error("Worker error:", err);
      return errorResponse(500, "internal_error", "The request could not be completed.", req, env);
    }
  },
};

