# Skills Matrix

The three-column skills map produced at the [kick-off](../meetings/2025-05-13-kickoff.md):
each member's **strongest stack**, the **areas they wanted to grow** in, and the
**service they were matched to**. This is what drove the ownership split.

| Member | Strongest stack | Growth area (stretch) | Matched to |
|--------|-----------------|-----------------------|------------|
| **Loup Marquez** | Python, LLM + RAG pipelines, system design, technical leadership | Distributed messaging internals | Agent Service · RAG pipeline · coordination |
| **Noah Gibelli** | Distributed systems, async messaging, CI/CD, observability | LLM serving / vLLM tuning | MAS Orchestrator · benchmarks · CI/CD · observability |
| **Matheus Lopez** | TypeScript + React, WebSocket, UX, vector search | Backend knowledge-store internals | Web client · Knowledge Store · UI/UX |

## How to read it

- **Matched to** is the service the member owns end-to-end (tests, docs, CI).
- **Growth area** is the one stretch domain each member deliberately took on, so nobody
  stayed boxed into a single skill. Cross-domain PR reviews (one reviewer outside the
  author's service) turned these stretch areas into real shipped commits over time.
- Skill coverage is intentionally overlapping: every service has at least two members
  who can review it — no single point of failure.

See [ownership.md](ownership.md) for the resulting owner table.
