# LifeCanvas OS for Meta
**Agentic Social & Lifestyle Intelligence OS** · Independent reference implementation, not an official Meta product.

![LifeCanvas architecture](docs/architecture.svg)

![A personal operating system for everyday life](docs/graphics/01-product-vision.svg)

The product concept connects intent, authorized personal context and shared constraints to a grounded itinerary, private media or an explicitly approved external action. The following diagrams distinguish repository functionality from platform-dependent integrations.

LifeCanvas coordinates lifestyle discovery, shared interests, itineraries, private memories, creator drafts and approval-gated external execution. It demonstrates a real LangGraph runtime and working HTTP service, rather than a chatbot-only design. The catalog must be populated from legitimate sources. No private Meta social graph is assumed.

## Start locally

Python 3.11+ or Docker. Copy .env.example to .env, set LC_TOKENS to a JSON mapping of user IDs to unique high-entropy secrets and set LC_EXECUTOR_USER to the designated operator if external execution is needed. Set META_ALLOWED_RECIPIENTS to comma-separated approved IDs only if messaging is enabled. For Docker:

    docker compose up --build

Open http://127.0.0.1:8000, enter the token and import experiences. API docs: /docs. For native Python, export the environment variables directly (the application does not automatically load .env):

    python -m venv .venv
    pip install -e '.[test]'
    uvicorn lifecanvas.api:app --host 127.0.0.1 --port 8000
    pytest -q

## System design

![Parallel agents, reducer fan-in and recovery](docs/graphics/03-agent-runtime.svg)



```mermaid
flowchart TD
    A[Web UI or local MCP] --> B[Authenticated API]
    B --> C[Supervisor]
    C --> D[Parallel discovery]
    C --> E[Graph traversal and life twin]
    C --> F[Social and budget agents]
    D --> G[Group planning join]
    E --> G
    F --> G
    G --> H[Evaluator]
    H --> I[Recovery advice]
    I --> J[Creator and nostalgia]
    J --> K[(Tenant state)]
    B --> L[Pending action]
    L --> M{Human approval}
    M -->|Approve| N[Atomic claim]
    M -->|Reject| K
    N --> O[Provider adapter]
    O --> P[Meta Graph API or booking]
    O --> K
```

The API is the trust boundary. Every user request is authenticated using constant-time bearer token comparison. A request builds a read-only graph state from the owner's catalog and memory plus explicitly authorized participant interests. Parallel nodes use additive reducers for independent outputs; a list-form LangGraph edge is a barrier waiting for every discovery and intelligence branch. The planner performs bounded beam search for a feasible non-overlapping itinerary. The evaluator checks budget, time window, fixed inter-event buffer, provenance presence and nonempty results. Recovery attempts one bounded fallback before returning explicit replan advice. The creator drafts a caption and shot list. Plans are persisted; external effects are never graph nodes.

### Agents and responsibilities

![Experience discovery and personalized ranking](docs/graphics/04-discovery-ranking.svg)



| Agent | Implemented behavior | Scope |
|---|---|---|
| Supervisor | Normalize intent and combine interests; dispatch graph | Deterministic with optional validated model category routing |
| Life twin | Interest context and memory count | Explicit feedback and optional external embeddings |
| GraphRAG | Explicit preference or memory → tag → experience traversal | Local traversal or optional Neo4j; optional pgvector memory retrieval |
| Social compatibility | Compute shared interests | Mutual consent only |
| Social negotiation | Explain shared constraints | Persisted ballots and constraint reconciliation; no calendar agents |
| Opportunity | On-demand catalog discovery summary | Opt-in recurring read-only discovery worker |
| Dining | Filter and score restaurants | Catalog |
| Entertainment | Filter and score events | Catalog |
| Travel | Filter and score travel experiences | No routing or live inventory |
| Social | Filter and score social experiences | Catalog |
| Immersive | Filter and score virtual experiences | Catalog; no Quest app |
| Commerce | Filter and score commerce experiences | No checkout |
| Budget | Enforce request currency and budget | Minor units, no FX |
| Group planning | Beam search over eligible events | Per-person utility and configurable fixed travel buffer; no measured routing |
| Evaluator | Validate constraints and provenance presence | No LLM judge |
| Recovery | Suggest exclusions and replanning | Bounded fallback and user-triggered replan |
| Creator | Caption and vertical storyboard | Optional configured model text draft |
| Reels | Draft storyboards and approved video container workflow | Local montage or user-supplied video; authorized hosting required |
| Nostalgia | Private memory retrieval and titles | Local consented MP4 montage available via media API |
| Wearable | Consent-gated context capture endpoint | Client bridge required |
| Booking | Identify eligible experiences and create pending action | Contracted provider required |
| Trust | Tenant authentication, mutual consent and action approval | Single operator provider credentials |

### State and agent orchestration

![Multi-objective itinerary planning](docs/graphics/05-itinerary-optimizer.svg)



```mermaid
flowchart LR
    S[Request and authorized profiles] --> A[Supervisor terms]
    A --> B[Parallel catalog filters]
    A --> C[Interest graph paths]
    A --> D[Social compatibility and budget]
    B --> E[Reducers and barrier]
    C --> E
    D --> E
    E --> F[Beam search]
    F --> G{Evaluation}
    G -->|Pass| H[Itinerary and storyboard]
    G -->|Fail| I[Replan suggestion]
```

State fields: request, profiles, catalog, memories, terms, candidates, insights, itinerary, evaluation, recovery and creator. Parallel nodes write only reducer-backed candidate/insight fields. The join writes itinerary and score; the GraphRAG branch separately writes graph matches. Candidate utility combines normalized relevance and average/minimum participant preference overlap. The beam retains 64 alternatives and examines up to 100 candidates; it is a bounded heuristic rather than globally optimal solver. All time comparisons are timezone-aware. Prices are integer minor units in the request currency. Source URLs are references, not independently verified evidence. Travel distance, opening hours and inventory must be verified separately before purchase.

### Persistence and execution

![Human approval and external action lifecycle](docs/graphics/06-action-lifecycle.svg)



```mermaid
stateDiagram-v2
    [*] --> pending
    pending --> rejected
    pending --> executing: explicit approval and atomic claim
    executing --> completed: provider returned response
    executing --> blocked: missing configuration
    executing --> unknown: ambiguous provider failure
    executing --> pending: Reel container not ready
    completed --> publish_prepared: create separate publish intent
```

SQLite WAL or PostgreSQL persists tenant objects, actions, audit events and webhook digests. The conditional update from pending to executing prevents concurrent approval replay. The booking adapter forwards an idempotency key. Meta mutations are not assumed idempotent; ambiguous delivery stays unknown and requires operator reconciliation. A crash can leave an executing action; reconcile manually before any new submission. The two-stage Reel flow creates a container then a separate publish intent. The container must report FINISHED before publishing. Preparation uses separate transactions; a crash between consume and proposal requires manual repair. Provider completion means a response was received, not that a booking is confirmed.

## Meta integration matrix

![Meta ecosystem integration boundaries](docs/graphics/02-meta-ecosystem.svg)



| Surface | Code in this repository | Required external work |
|---|---|---|
| Facebook | Page feed post adapter | Authorized Page token, app review, applicable permissions; no private feed/friend scraping |
| Instagram | Reels container creation and status-gated publishing | Professional account, approved permissions, hosted video |
| WhatsApp | Approved template send adapter, disabled by default | Permitted business use case, approved template and recipient opt-in; no general-purpose assistant |
| Messenger | Explicitly approved reply adapter | Eligible Page and valid messaging window; operator verifies eligibility |
| Meta AI | Local stdio MCP plus separate authenticated stateless HTTP connector | Connector enrollment, approved auth and deployment |
| Muse | Dedicated Meta Model API provider: Wonder, Spark, Ember, Image and Voice Transcribe | API key, eligible project and live sandbox verification |
| Vibes | Creative brief, official studio handoff and private video import | Manual creation/export; no public direct Vibes API located |
| Ray-Ban Meta | Native Android DAT 1.1.0 companion, consented capture, upload, Muse and memory | Android build, app registration and device testing required |
| Meta Quest | Immersive experience catalog category | Native XR client not implemented |
| Meta social graph | Mutual-consent LifeCanvas profile graph | No access to Meta private friend graph or private user history |

Official references: [Meta developer documentation](https://developers.facebook.com/docs/), [WhatsApp Business Platform](https://developers.facebook.com/documentation/business-messaging/whatsapp/overview), [LangGraph StateGraph](https://reference.langchain.com/python/langgraph/graph/state/StateGraph). Configure the Graph API version supported by your approved application rather than assuming a version. Provider compatibility and permissions must be validated in a sandbox before production use.

## API walkthrough

All /v1 routes require Authorization: Bearer TOKEN. /docs includes schemas and interactive requests. Dates must include offsets. Prices are minor currency units.

1. PUT /v1/profile — interests, city, currency and sharing preference.
2. PUT /v1/catalog — create or replace a trusted experience record. Example payload:

```json
{
  "id": "cinema-01",
  "title": "Example cinema screening",
  "kind": "entertainment",
  "city": "Delhi",
  "tags": ["movies", "cinema"],
  "starts": "2030-01-01T18:00:00+05:30",
  "ends": "2030-01-01T20:00:00+05:30",
  "price_minor": 80000,
  "currency": "INR",
  "source": "https://example.com/placeholder",
  "bookable": false
}
```

This is a synthetic example, not a real listing. 80000 minor units equals INR 800.
3. POST /v1/plans — intent, city, starts, ends, budget_minor, currency and optional members/excluded_ids. Example:

```json
{"intent":"movies and dinner","city":"Delhi","starts":"2030-01-01T17:00:00+05:30","ends":"2030-01-01T23:00:00+05:30","budget_minor":250000,"currency":"INR","members":[]}
```

4. PUT /v1/consent/{other} — each participant grants access in both directions; target must enable sharing. DELETE revokes future retrieval. No individual member's raw profile is returned.
5. POST /v1/memory — private title, note, optional media URL. GET lists records, DELETE removes individual records. POST /v1/capture requires explicit consent.
6. POST /v1/creator/{plan_id} — optional configured text generation; sends plan caption to configured external model. No automatic publication.
7. POST /v1/actions — create booking, facebook_post, instagram_reel, whatsapp_template or messenger_reply proposal. GET /v1/actions/{id} inspects exact payload; POST /approve or /reject decides. Only LC_EXECUTOR_USER can execute against shared service credentials. For Reels, POST /prepare-publish on a completed container action and approve the new action after processing.
8. DELETE /v1/me — deletes local owner objects, actions and audit rows; provider data and backups require their own deletion processes.

### MCP

    LC_MCP_TOKEN=your-token LC_API_URL=http://127.0.0.1:8000 python -m lifecanvas.mcp_server

Three tools: plan_experience, get_plan, request_booking. Local stdio only. The MCP tool cannot approve actions; its token is still a general API credential, so configure a non-executor user for untrusted agent environments. Do not advertise a public MCP server without OAuth, transport security and capability scoping.

## Security / operational model

![Privacy and trust boundaries](docs/graphics/15-security-privacy.svg)



- Default-deny tenant access and external provider configuration; distinct per-user API tokens; single designated provider operator.
- Explicit approval, durable state transitions, no silent provider retry, and audit records.
- Mutual consent is evaluated at plan time; revocation prevents future reads but does not retroactively invalidate aggregate stored plans. Individual interests can be inferred from recommendations; use informed consent.
- HMAC SHA-256 verifies Meta webhooks and deduplicates identical bodies. Receipts do not parse or trigger business actions.
- No access tokens committed. Store production secrets in a secret manager. HTTPS reverse proxy, request-size enforcement, provider egress allowlisting and encrypted volume backups are required.
- Rate limiting uses Redis when configured, otherwise process-local. SQLite requires one API replica; the PostgreSQL/Redis profile is available but has not been load-tested.
- Token rotation, deletion workflow, retention enforcement, OIDC, distributed limiter, per-tenant provider OAuth, legal review, provider event processing, outbox/reconciliation worker and independent security testing remain rollout gates.
- Shared account publishing is operator-only; operators must verify recipient consent, messaging windows and template eligibility. No automated outreach, private graph extraction or arbitrary tool execution.
- External model drafts are untrusted text and cannot execute tools. Model use transfers caption content to the configured provider; obtain consent and review data terms.

### Deployment and reliability

![Production-oriented deployment topology](docs/graphics/16-deployment-topology.svg)



Docker runs as an unprivileged user, binds only localhost through Compose, and persists a dedicated volume. /health is liveness, /ready checks SQLite, /metrics exposes authenticated Prometheus counters. Use external TLS and a reverse proxy in deployment. CI compiles Python, runs tests and builds the image. No claim of live deployment or passed CI is made until verified. Dependencies use bounded version ranges, not a reproducible lockfile.

| Failure | Behavior |
|---|---|
| No suitable experience | Empty plan and failed nonempty check |
| Missing participant consent | HTTP 403 |
| Missing provider credentials | Blocked action |
| Provider timeout or unclear response | Unknown; manual reconciliation |
| Duplicate approval | HTTP 409 |
| Video processing | Pending until finished |
| Invalid webhook signature | HTTP 403 |
| Invalid token | HTTP 401 |
| Model unavailable | HTTP 502/503, deterministic planner unaffected |

## Stateful intelligence upgrade (0.2)

![Existing stateful memory overview](docs/memory.svg)

![Hybrid memory retrieval and personalization](docs/graphics/07-memory-retrieval.svg)

![GraphRAG: relationships that improve ranking](docs/graphics/08-graphrag.svg)

![Life twin and explicit preference learning](docs/graphics/09-session-learning.svg)

![Durable solo workflows and recovery](docs/graphics/10-checkpoint-resume.svg)

![Consent-first group negotiation](docs/graphics/11-group-negotiation.svg)



See [system design and agent contracts](docs/system-design.md) for detailed data flows and [memory architecture](docs/memory.svg).

The runtime adds native solo-run LangGraph checkpoints, resume after caught failures, owner-scoped hybrid memory retrieval, opt-in external embeddings, explicit feedback learning, group ballots and constraint reconciliation, bounded evaluator recovery, configurable discovery and PostgreSQL/Redis deployment. Plan requests accept session_id, memory_enabled, model_routing and travel_buffer_minutes.

| Endpoint | Function |
|---|---|
| POST /v1/memory/search | Lexical/vector/temporal retrieval |
| POST /v1/memory/consolidate | Derived tag and preference summary |
| POST /v1/feedback | Explicit experience feedback |
| GET /v1/sessions/{id} | Bounded session history |
| GET /v1/runs/{id} | Durable run status |
| POST /v1/runs/{id}/resume | Resume failed solo graph |
| POST /v1/groups | Create consented negotiation |
| GET /v1/groups/{organizer}/{id} | Inspect authorized negotiation |
| PUT /v1/groups/{organizer}/{id}/ballot | Accept, decline or counter |
| POST /v1/groups/{id}/reconcile | Intersect time and budget constraints |
| POST /v1/discovery | Validate contracted catalog results |
| GET /v1/events | Owner-scoped event history |

Reference PostgreSQL/Redis deployment: set POSTGRES_PASSWORD and application secrets, then run:

    docker compose -f compose.production.yaml up --build

PostgreSQL stores app state and checkpoint tables; Redis rate-limits via atomic fixed-window counters. Optional LC_PGVECTOR=true creates a 256-dimensional local feature vector table and HNSW cosine index in PostgreSQL; owner-scoped nearest neighbors augment the bounded lexical pool. Stored remote semantic vectors are ranked in application code. Configure LC_NEO4J_URI, LC_NEO4J_USER, LC_NEO4J_PASSWORD and optionally LC_NEO4J_DATABASE to enable persistent owner-scoped solo knowledge graph snapshots. Existing vectors are not automatically backfilled; re-ingest older memories or migrate them before enabling the index. Discovery is a configurable HTTPS contract accepting {city,query} and returning an array of Experience objects. Model routing is opt-in, transmits request intent only and validates categories. Embedding provider use requires separate explicit ingest/query consent.

### Private media and nostalgia studio

![From private images to vertical memory videos](docs/graphics/13-nostalgia-media.svg)

![Two-stage Reels publishing control flow](docs/graphics/14-reels-publishing.svg)



The media service accepts explicitly consented JPEG/PNG/WebP uploads (raw request body, X-Media-Consent: yes), normalizes to JPEG and strips metadata. POST /v1/media/montage accepts {"image_ids":["owner-image-uuid"],"seconds_per_image":3,"consent":true}. FFmpeg renders a real 720×1280 H.264 MP4 from 1–12 authorized images. GET /v1/media lists assets, GET /v1/media/{id} streams a private asset. Local Docker includes FFmpeg. Native installs need FFmpeg on PATH. Generated media is not automatically published; authorized hosting is required for the Instagram Reels adapter.

### Recurring opportunity discovery and deployment

![Recurring discovery without unsolicited actions](docs/graphics/12-opportunity-worker.svg)



PUT /v1/watch accepts {city,query,interval_minutes,consent:true}; the worker polls due subscriptions using a durable CAS claim. Run python -m lifecanvas.worker against the same configured PostgreSQL database. GET /v1/watch inspects and DELETE /v1/watch cancels future scans. Discoveries and failures are stored as owner-scoped events; no notifications or bookings are automatically sent. A claimed failed scan waits until the next interval. Cancellation cannot retract an already in-flight provider request. The worker is a polling service, not Kafka or a durable broker.

[Reference Kubernetes manifests](deploy/kubernetes.yaml) include API and discovery-worker workloads, private media PVC, probes and resource requests/limits. Supply a tested image, external database services, a Kubernetes Secret and TLS ingress. The manifest is not a deployed cluster. Run python -m evals.memory_benchmark for a tiny deterministic smoke evaluation; it is not a measured production-quality benchmark.

## Meta Muse Model API integration

![Muse model routing and connector architecture](docs/graphics/18-muse-integration.svg)

LifeCanvas includes a dedicated first-party Meta Model API client, rather than requiring a generic proxy. Enable it by setting LC_MODEL_PROVIDER=muse and MUSE_API_KEY. Default models are Wonder 1.0 (advisory planning tool loop), Spark 1.3 (creator drafts and image understanding) and Ember 1.0 (category routing). Model IDs are operator-configurable within the supported allowlist. Muse Wonder Full is exclusive to Muse Code and is not an API model. The deterministic plan evaluator and approval controls remain authoritative.

New endpoints: GET /v1/muse/status, POST /v1/muse/plans/{id}/advice, POST /v1/muse/images, POST /v1/muse/images/{id}/describe, POST /v1/muse/voice/transcribe. Explicit consent is required for new direct external model calls. For existing plan routing set model_routing=true; creator draft requests send the caption to the selected provider. Muse Image supports generation and owner-image editing; generated assets remain private. Voice accepts mono PCM16 WAV at 16 or 24 kHz, up to five minutes and 16 MiB. Transcription returns text for review, not automatic execution.

Remote MCP uses a distinct connector token per owner and exposes only catalog and itinerary proposal tools, with private memory and external actions disabled. See [Muse integration guide](docs/muse.md) for configuration, architecture, endpoints, and verification boundaries.

## Native Android wearable companion and Vibes workflow

![Native Meta wearable architecture](docs/graphics/19-wearables-native.svg)

The [Android companion](mobile/android/README.md) integrates official DAT 1.1.0 core/camera SDKs: registration, Bluetooth/device permission requests, session and camera lifecycle, foreground still capture, image review, explicit upload, optional Muse image understanding, memory storage and Android share chooser. It uses HTTPS and owner authentication. Hardware and Android compilation are not verified.

![Vibes creation handoff](docs/graphics/20-vibes-handoff.svg)

The Vibes studio workflow prepares a brief, opens the official Vibes product, and privately imports user-exported MP4 after validation and normalization. No documented public direct Vibes API was found, so user interaction is required. See [wearables and Vibes design and API contracts](docs/wearables-vibes.md). No private endpoints or automated Vibes account actions are used.

## Implementation boundaries

![Validation and production release gates](docs/graphics/17-validation-matrix.svg)



This is an executable, production-oriented reference implementation, not a fully deployed or audited production service. Live Meta features depend on credentials, permissions and use-case policy. Native iOS/display clients, private Meta social graph integration, direct Vibes generation/publishing API, live inventory without contracted providers, autonomous participant agents, multi-region infrastructure are **not implemented**. Solo checkpoints and failed-run resumption are implemented; shared group runs omit checkpoints to avoid retaining other participants' profile data. Hard crashes may leave running records requiring operator recovery. Memory deletion purges solo checkpoints but derived plans/session history may remain. The browser interface exposes a subset of the API; group consent and advanced memory/media features are managed via API. Integration tests use a mocked provider rather than sending real messages or making real bookings. No affiliation with or endorsement by Meta is implied.

## Visual architecture index

All graphics are original repository-local SVGs. They show the source-level implementation and explicitly marked integration or rollout boundaries, not evidence of live Meta access or passing CI.

| Diagram | Purpose |
|---|---|
| [A personal operating system for everyday life](docs/graphics/01-product-vision.svg) | Independent reference application for Meta-oriented social, lifestyle and creator workflows. |
| [Meta ecosystem integration boundaries](docs/graphics/02-meta-ecosystem.svg) | Separate implemented adapter code, configurable bridges and native platform work. |
| [Parallel agents, reducer fan-in and recovery](docs/graphics/03-agent-runtime.svg) | LangGraph coordinates read-only planning; external effects remain outside the graph. |
| [Experience discovery and personalized ranking](docs/graphics/04-discovery-ranking.svg) | The same validated catalog contract supports six specialized experience branches. |
| [Multi-objective itinerary planning](docs/graphics/05-itinerary-optimizer.svg) | A bounded heuristic chooses compatible experiences while respecting hard constraints. |
| [Human approval and external action lifecycle](docs/graphics/06-action-lifecycle.svg) | External writes require explicit approval by the configured executor identity. |
| [Hybrid memory retrieval and personalization](docs/graphics/07-memory-retrieval.svg) | Rank owner-scoped memories using explicit context, vector similarity and temporal signals. |
| [GraphRAG: relationships that improve ranking](docs/graphics/08-graphrag.svg) | Explicit preference and memory tags link to catalog experiences; no Meta private social graph. |
| [Life twin and explicit preference learning](docs/graphics/09-session-learning.svg) | Feedback and memories influence future rankings without inventing user preferences. |
| [Durable solo workflows and recovery](docs/graphics/10-checkpoint-resume.svg) | Owner-hashed thread identifiers and compare-and-swap protect failed-run resumption. |
| [Consent-first group negotiation](docs/graphics/11-group-negotiation.svg) | Members submit their own ballots; the service does not invent acceptance or availability. |
| [Recurring discovery without unsolicited actions](docs/graphics/12-opportunity-worker.svg) | An opt-in polling worker refreshes a contracted experience catalog. |
| [From private images to vertical memory videos](docs/graphics/13-nostalgia-media.svg) | Actual local photo montage rendering, distinct from generative video synthesis. |
| [Two-stage Reels publishing control flow](docs/graphics/14-reels-publishing.svg) | A private montage is not automatically exposed or posted to Instagram. |
| [Privacy and trust boundaries](docs/graphics/15-security-privacy.svg) | Defense-in-depth controls present in the reference application; rollout gates remain explicit. |
| [Production-oriented deployment topology](docs/graphics/16-deployment-topology.svg) | Reference Compose and Kubernetes configuration; no deployed cluster or SLA claimed. |
| [Validation and production release gates](docs/graphics/17-validation-matrix.svg) | Test coverage is source-level; a passing release pipeline and external verification are required. |
