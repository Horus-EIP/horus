# Service Ownership

One clear owner per service. The owner is accountable for that service's tests, docs and
CI staying green; every change still needs one **cross-domain** reviewer. Derived from the
[skills matrix](skills-matrix.md) at the [kick-off](../meetings/2025-05-13-kickoff.md).

| Service / area | Owner | Backup reviewer(s) | Key responsibilities |
|----------------|-------|--------------------|----------------------|
| Agent Service · RAG pipeline | **Loup Marquez** | Noah, Matheus | Agent runtime, retrieval/RAG quality, tool calling |
| MAS Orchestrator | **Noah Gibelli** | Loup | Task queue, agent routing, heartbeats, delegation |
| CI/CD · observability · benchmarks | **Noah Gibelli** | Loup | GitHub Actions, Prometheus/Tempo/Loki, perf scripts |
| Web client (Next.js) · UI/UX | **Matheus Lopez** | Loup | Dashboards, WebSocket UX, admin observability pages |
| Knowledge Store · ChromaDB | **Matheus Lopez** | Loup | Document ingestion, vector search, knowledge API |
| Project coordination | **Loup Marquez** | — | Milestones, jury deliverables, cross-service integration |

## Rules

- **Accountability:** the owner merges only after CI is green and one cross-domain review.
- **Bus-factor:** every service lists at least one backup reviewer; git history shows
  multi-author commits per service.
- **Escalation:** a cross-service decision is taken in a PR or an [ADR](../adr/), never only
  in a voice call.
