# Onboarding — Web Client & Knowledge Store

> One-page "how to work on my service" guide. Owner: **Matheus Lopez**.
> Ramp target: a peer should be productive here in under an hour.

## What these cover

Two user-facing surfaces:

- **Web client** — the Next.js app: conversations, dashboards, real-time analytics,
  and the admin → observability pages.
- **Knowledge Store** — document ingestion, categorisation, and vector search over ChromaDB.

- Code: `src/services/web-client/` and `src/services/knowledge-store/`
- Stack: Next.js · React · Tailwind · WebSocket · FastAPI · ChromaDB

## Run it locally

```bash
./stack-up.sh                            # full stack
./scripts/dev/run-knowledge-store.sh     # run the Knowledge Store
# web client: see src/services/web-client/README for the dev server
```

## Where things live

| You want to… | Look in |
|--------------|---------|
| Add a page / dashboard widget | `src/services/web-client/app/` |
| Touch the admin observability view | `src/services/web-client/.../admin` + `lib/observability` |
| Change document ingestion / search | `src/services/knowledge-store/` |
| Check accessibility (WCAG) | component-level; keep contrast + keyboard nav |

## Conventions

- Keep the dashboard load under 3 s (BTP F22).
- WebSocket events must clean up on unmount; no orphaned listeners.
- One **cross-domain** reviewer required (Loup or Noah).
- English only (code, docs, commits, UI copy).
