/**
 * Simulated smart-search (knowledge store search box), BM25-lite ranking over
 * the documents CURRENTLY in the context: a browser upload is searchable at
 * once, a deleted document never comes back (ATP F12, F13, F15).
 *
 * Fields: title (x3), summary (x2), entities (x2) and the text chunks (x1).
 * One hit per document (`id` = document id, which is how the page matches a
 * hit to its row); `content` is the best-matching section. `distance` is
 * lower-is-better (Chroma style). Pure and deterministic.
 */
import type {
  DemoContext,
  DemoDocument,
  DemoSearchProvider,
  SmartSearchHit,
  SmartSearchRequest,
} from "@/lib/demo/types";
import { chunkDocument, type DocChunk } from "@/lib/demo/atp/chunks";

const STOPWORDS = new Set(
  "a an the of to in on for and or is are was were be our we you your i me my it its this that what which who how when where why do does did can with by at from as about any all than then there their them they into out up so if not no".split(
    " "
  )
);

const DEFAULT_RESULTS = 10;
const K1 = 1.2;
const B = 0.75;

/** Lowercased word tokens; keeps numbers like "4.2m" or "1,850,000". */
export function tokenize(text: string): string[] {
  const raw = text.toLowerCase().match(/[\p{L}\p{N}]+(?:[.,][\p{L}\p{N}]+)*/gu) ?? [];
  return raw
    .map((w) => (w.length > 3 && w.endsWith("s") && !w.endsWith("ss") ? w.slice(0, -1) : w))
    .filter((w) => w.length > 1 && !STOPWORDS.has(w));
}

interface IndexedDoc {
  doc: DemoDocument;
  chunks: { chunk: DocChunk; terms: Map<string, number>; length: number }[];
  /** Weighted term frequencies over title, summary, entities. */
  meta: Map<string, number>;
  length: number;
}

function counts(tokens: string[], weight = 1, into: Map<string, number> = new Map()): Map<string, number> {
  for (const t of tokens) into.set(t, (into.get(t) ?? 0) + weight);
  return into;
}

function indexDoc(doc: DemoDocument): IndexedDoc {
  const meta = new Map<string, number>();
  counts(tokenize(doc.title.replace(/[_.]/g, " ")), 3, meta);
  counts(tokenize(doc.summary), 2, meta);
  counts(tokenize((doc.entities ?? []).map((e) => e.value).join(" ")), 2, meta);
  const source = doc.content || doc.excerpt || doc.summary;
  const chunks = chunkDocument(doc.id, source).map((chunk) => {
    const toks = tokenize(`${chunk.heading} ${chunk.text}`);
    return { chunk, terms: counts(toks), length: toks.length };
  });
  const length = chunks.reduce((n, c) => n + c.length, 0) + [...meta.values()].reduce((a, b) => a + b, 0);
  return { doc, chunks, meta, length };
}

function snippet(text: string, terms: Set<string>): string {
  const flat = text.replace(/[#*|]/g, " ").replace(/\s+/g, " ").trim();
  if (flat.length <= 360) return flat;
  const lower = flat.toLowerCase();
  let at = -1;
  terms.forEach((t) => {
    const i = lower.indexOf(t);
    if (i >= 0 && (at < 0 || i < at)) at = i;
  });
  const start = Math.max(0, (at < 0 ? 0 : at) - 80);
  return `${start > 0 ? "..." : ""}${flat.slice(start, start + 360).trim()}${start + 360 < flat.length ? "..." : ""}`;
}

export const searchProvider: DemoSearchProvider = {
  search(request: SmartSearchRequest, ctx: DemoContext): SmartSearchHit[] {
    const queryTerms = Array.from(new Set(tokenize(request.query ?? "")));
    if (queryTerms.length === 0) return [];

    const wantedCategories = (request.categories ?? []).map((c) => c.toLowerCase());
    const wantedEntities = (request.entities ?? []).map((e) => e.toLowerCase());
    const docs = ctx.documents
      .filter((d) => wantedCategories.length === 0 || wantedCategories.includes(d.category.toLowerCase()))
      .filter((d) => request.min_confidence === undefined || (d.confidence_score ?? 0) >= request.min_confidence)
      .filter((d) => !request.entity_type || (d.entities ?? []).some((e) => e.type === request.entity_type))
      .filter(
        (d) =>
          wantedEntities.length === 0 ||
          (d.entities ?? []).some((e) => wantedEntities.includes(e.value.toLowerCase()))
      );
    if (docs.length === 0) return [];

    const indexed = docs.map(indexDoc);
    const avgLen = indexed.reduce((n, d) => n + d.length, 0) / indexed.length || 1;
    const df = new Map<string, number>();
    for (const term of queryTerms) {
      df.set(term, indexed.filter((d) => d.meta.has(term) || d.chunks.some((c) => c.terms.has(term))).length);
    }
    const idf = (term: string) => Math.log(1 + (indexed.length - (df.get(term) ?? 0) + 0.5) / ((df.get(term) ?? 0) + 0.5));

    const scored = indexed.map((d) => {
      let score = 0;
      for (const term of queryTerms) {
        const tf = (d.meta.get(term) ?? 0) + d.chunks.reduce((n, c) => n + (c.terms.get(term) ?? 0), 0);
        if (tf === 0) continue;
        score += (idf(term) * (tf * (K1 + 1))) / (tf + K1 * (1 - B + (B * d.length) / avgLen));
      }
      let best: IndexedDoc["chunks"][number] | undefined;
      let bestScore = 0;
      for (const c of d.chunks) {
        const distinct = queryTerms.filter((t) => c.terms.has(t)).length;
        const s = distinct === 0 ? 0 : distinct * 1000 + queryTerms.reduce((n, t) => n + (c.terms.get(t) ?? 0), 0);
        if (s > bestScore) {
          best = c;
          bestScore = s;
        }
      }
      return { d, score, best };
    });

    const limit = Math.max(1, request.n_results ?? DEFAULT_RESULTS);
    const matched = scored
      .filter((s) => s.score > 0)
      .sort((a, b) => b.score - a.score || a.d.doc.id.localeCompare(b.d.doc.id))
      .slice(0, limit);
    const top = matched[0]?.score ?? 1;
    const terms = new Set(queryTerms);
    return matched.map(({ d, score, best }) => ({
      id: d.doc.id,
      content: snippet(best?.chunk.text ?? d.doc.excerpt ?? d.doc.summary, terms),
      metadata: {
        title: d.doc.title,
        date: d.doc.date,
        size: d.doc.size,
        auto_category: d.doc.category,
        auto_type: d.doc.document_type,
        auto_summary: d.doc.summary,
        confidence_score: d.doc.confidence_score,
        section: best?.chunk.heading,
        page: best?.chunk.page,
      },
      distance: Math.round((1 - score / (top * 1.25)) * 10_000) / 10_000,
    }));
  },
};
