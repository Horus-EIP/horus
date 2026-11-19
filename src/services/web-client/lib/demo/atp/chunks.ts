/**
 * Splits a document into retrieval chunks (sections with headings).
 * Pure and deterministic: used by the ATP dataset (source chips) and by the
 * search provider (snippets), for seeded and uploaded documents alike.
 */
export interface DocChunk {
  /** Stable id, `<docId>-chunk-<index>`. Index 0 is the document header. */
  chunkId: string;
  docId: string;
  /** 1-based "page" shown on the source chip (the section order). */
  page: number;
  /** Section heading without the leading `## `, e.g. "3. Operating Expenses". */
  heading: string;
  text: string;
}

const MAX_FALLBACK_CHUNK = 700;

function normalize(text: string): string {
  return text.replace(/\r\n?/g, "\n");
}

/** Chunks of a Markdown-ish text: one per `## ` section, plus the header. */
export function chunkDocument(docId: string, content: string): DocChunk[] {
  const text = normalize(content).trim();
  if (!text) return [];
  const sections: { heading: string; body: string[] }[] = [{ heading: "Header", body: [] }];
  for (const line of text.split("\n")) {
    const match = /^##\s+(.*)$/.exec(line);
    if (match) {
      sections.push({ heading: match[1].trim(), body: [] });
    } else {
      sections[sections.length - 1].body.push(line);
    }
  }
  let parts: { heading: string; text: string }[];
  if (sections.length === 1) {
    // No headings: group paragraphs into chunks of about MAX_FALLBACK_CHUNK characters.
    parts = [];
    let current = "";
    for (const para of text.split(/\n{2,}/)) {
      if (current && current.length + para.length > MAX_FALLBACK_CHUNK) {
        parts.push({ heading: `Part ${parts.length + 1}`, text: current.trim() });
        current = "";
      }
      current += `${para}\n\n`;
    }
    if (current.trim()) parts.push({ heading: `Part ${parts.length + 1}`, text: current.trim() });
  } else {
    parts = sections
      .map((s) => ({
        heading: s.heading,
        text: s.body.join("\n").replace(/^\s*---\s*$/gm, "").trim(),
      }))
      .filter((s) => s.text.length > 0);
  }
  return parts.map((p, i) => ({
    chunkId: `${docId}-chunk-${i}`,
    docId,
    page: i + 1,
    heading: p.heading,
    text: p.text,
  }));
}
