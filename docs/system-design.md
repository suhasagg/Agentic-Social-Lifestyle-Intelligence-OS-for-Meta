# LifeCanvas stateful intelligence design

![Memory system](memory.svg)

## Runtime and agent architecture

```mermaid
flowchart TB
  A[Authenticated request] --> R[Memory retrieval and optional model routing]
  R --> C[Native solo checkpoint]
  C --> S[Supervisor]
  S --> D[Six discovery branches]
  S --> G[Property graph traversal]
  S --> T[Life twin and social compatibility]
  S --> B[Opportunity and budget]
  D --> J[Join barrier]
  G --> J
  T --> J
  B --> J
  J --> P[Beam planner]
  P --> E[Evaluator]
  E --> Q{Recovery decision}
  Q -->|One bounded fallback| F[Single candidate fallback]
  F --> E
  Q -->|Complete| O[Creator and plan output]
  O --> DB[(Owner-scoped state)]
```

The API authenticates before retrieving owner data. Initial retrieval uses current intent and up to four previous session intents. Supervisor merges explicit interests and recalled memory tags. Optional validated model categories restrict discovery branches. Reducers merge independent outputs and the join waits for all branches. Graph paths contribute a bounded ranking bonus, explicit feedback contributes a utility weight, and the beam retains 64 feasible alternatives over at most 100 candidates. Currency, integer budget, request window and fixed inter-event buffer are respected. The buffer is not measured travel time. Evaluator rechecks constraints; one bounded single-event fallback is allowed. The graph is read-only.

| Agent | Inputs and output | Limits |
|---|---|---|
| Supervisor | Intent/profile/memory → terms and category routes | Validated optional model |
| Life twin | Interest context and feedback | No sensitive inference |
| GraphRAG | Profile/memory → tag → experience paths | Bounded local graph |
| Social compatibility | Mutually consented interests → overlap | No private Meta graph |
| Social negotiation | Human ballots → reconciled constraints | No synthetic acceptance |
| Opportunity | Catalog → discovery summary | On demand |
| Dining/entertainment/travel/social/immersive/commerce | Catalog → eligible scored items | Contracted feed optional |
| Budget | Currency and spending limit | No FX |
| Group planner | Candidates → bounded beam search | Heuristic |
| Evaluator | Itinerary → deterministic constraints | No LLM judge |
| Recovery | Failed evaluation → constrained fallback | No constraint relaxation |
| Creator | Itinerary → caption and shot list | Optional model text |
| Nostalgia | Recalled memory metadata | Private photo montage; no generative cinematic model |
| Reels | Storyboard and approval-gated publish | Hosted video required |
| Wearable | Explicit context input | No native SDK |
| Booking | Bookable catalog ID → pending action | Contracted provider |
| Trust | Identity, mutual consent, CAS approval | Static bearer tokens |

## Memory
Working memory retains 20 session turns, four used for retrieval. Episodic, semantic, procedural and multimodal categories are explicit user-supplied records with tags, timestamps and importance. Procedural text is context, not executable policy. Local signed unigram/bigram hashing (256 dimensions) supports cosine scoring alongside lexical overlap, temporal decay and importance. This is not a trained semantic encoder. Optional external embeddings use a separate opt-in for ingestion and query, validate vector dimensions and match model identity. The graph connects explicit preference and recalled-memory tags to catalog experiences (300 paths maximum). Consolidation produces a non-destructive frequent-tag summary and explicit feedback weights. The planner uses retrieved tags and graph matches, not raw memory notes.

## Checkpoints
Solo runs use LangGraph SqliteSaver or PostgresSaver with a server-generated owner-hashed thread ID. Failed runs can resume pending tasks or persist a completed snapshot. Group runs omit checkpoints. CAS protects a failed run from competing resume requests. Hard crashes and concurrent session updates require further recovery/coordination; run/plan/session persistence is not one transaction. Deletion purges registered solo threads and summary; plan/session derived references may remain.

## Group negotiation
```mermaid
sequenceDiagram
    participant O as Organizer
    participant A as API
    participant M as Member
    O->>A: Create consented group
    A-->>M: Persist invitation event
    M->>A: Submit accept, decline or counter
    O->>A: Reconcile constraints
    A-->>O: Intersection or conflict
    O->>A: Submit reconciled plan request
```
CAS prevents lost competing ballot updates. Member access and reconciliation recheck consent. No automatic social messaging or final itinerary acceptance is inferred.

## Deployment
PostgreSQL holds owner objects, actions, events, audit and native checkpoints. Redis atomically increments expiring fixed-window counters; failure is closed. SQLite remains supported for local usage. Event history is queryable, not Kafka delivery. Discovery accepts an operator-configured HTTPS URL and bearer token; validate the whole response before storing results. Native Muse compatibility requires verification of actual approved API protocol. Existing Meta mutation adapters remain subject to app review and approval. TLS, OIDC, distributed retention, migration discipline, shared object storage, fault injection and load testing remain rollout gates.

## Multimodal media and nostalgia

```mermaid
flowchart LR
  U[Consented image upload] --> V[Byte and pixel validation]
  V --> N[JPEG normalization]
  N --> M[(Owner media directory)]
  M --> R[Bounded FFmpeg renderer]
  R --> P[Private vertical MP4]
  P --> H[Authorized external hosting]
  H --> A[Separate Reel approval]
```

The media API caps uploads at 10 MiB, normalizes decoded images to RGB JPEG with EXIF stripped, and uses owner-scoped IDs. The renderer accepts only local normalized images, fixed subprocess arguments, temporary directories, a 90-second timeout and at most 60 seconds of source duration. The resulting MP4 is a slideshow, not AI-generated cinematic video. User-level erasure deletes the local media directory; individual asset deletion, quotas, moderation, object storage, worker isolation and signed public hosting remain production rollout gates. Concurrent erasure/rendering is not coordinated.

## Optional indexed memory and persistent graph

PostgreSQL can create a vector(256) table with an HNSW cosine index using LC_PGVECTOR=true. Writes/deletes of newly ingested local memory vectors are in the same SQL transaction as the source object. Existing memories require backfill. Tenant-filtered nearest neighbors supplement the bounded local pool, and application scoring combines lexical, local vector and temporal signals. Approximate search can under-return filtered rows. Optional external embeddings remain in JSON and are scored in application memory, not this index.

When Neo4j is configured, solo runs rebuild a tenant-hashed property graph snapshot from explicit profile/catalog/recalled-memory tags inside one write transaction. Cypher matches profile or memory → tag ← experience paths; group runs use only the local transient graph. Neo4j is a derived store, and erasure clears its snapshot. Cross-database erasure and concurrent updates are not atomic; coordinate these operationally. Provision uniqueness constraints and database privileges before scaling. No private Meta graph is accessed.

## Recurring discovery and reference orchestration
Explicit subscriptions are stored as owner objects. The worker compares next_due with the clock, atomically advances the due time, fetches a read-only provider response, validates it, rechecks subscription state and imports experiences. It records success/failure events; there is no automated messaging. No delivery guarantee or exact scheduling SLA is asserted. The Kubernetes example uses one API replica for local media and a separate discovery worker with external service configuration. CI and operational validation remain release gates.
