# Onboarding — Agent Service & RAG pipeline

> One-page "how to work on my service" guide. Owner: **Loup Marquez**.
> Ramp target: a peer should be productive here in under an hour.

## What this service does

The Agent Service runs the AI agents and the Retrieval-Augmented-Generation (RAG)
pipeline: it takes a user/task request, retrieves relevant context from the Knowledge
Store, calls the LLM, and returns a cited answer.

- Code: `src/services/agent/`
- Stack: FastAPI · LangChain · ChromaDB client · pytest

## Run it locally

```bash
./stack-up.sh                 # brings up the full stack (brokers, stores, observability)
./scripts/test/run-agent.sh   # run the Agent Service test suite
```

## Where things live

| You want to… | Look in |
|--------------|---------|
| Add/adjust an agent profile | `src/services/agent/app/agent_server/profiles.py` |
| Change a tool (calculator, extractor…) | `src/services/agent/app/ai_agents/` |
| Touch retrieval/RAG quality | retrieval-quality benchmark in `scripts/perf/` |
| Understand the message flow | [../architecture.md](../architecture.md) |

## Conventions

- Every change starts as a GitHub Issue; branch `issue-<id>-<desc>`; squash-merge.
- One **cross-domain** reviewer required (Noah or Matheus).
- Keep the RAG retrieval-quality benchmark green; document any model swap in an [ADR](../adr/).
- English only (code, docs, commits).
