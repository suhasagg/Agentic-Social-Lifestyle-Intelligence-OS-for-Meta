# LifeCanvas × Meta Muse

Verified against the Meta Model API documentation on 2026-12-03. Independent integration; not an official or approved Meta connector.

![Muse architecture](graphics/18-muse-integration.svg)

## Setup

Obtain an eligible API key from https://dev.meta.ai/ and set LC_MODEL_PROVIDER=muse, MUSE_API_KEY. No keys are committed. The adapter fixes the upstream origin to https://api.meta.ai/v1 and rejects redirects. It does not retry billable requests. A call is capped by HTTP timeouts and response size, and token counters are recorded when reported. Existing application request rate limits are not a dollar spend cap; set provider-side budgets and quotas before deployment.

| Workload | Model | Contract |
|---|---|---|
| Advisory supervisor | muse-wonder-1.0 | Chat completions, bounded function tool loop |
| Creator and image understanding | muse-spark-1.3 | Chat completions, text or base64 image |
| Classification and routing | muse-ember-1.0 | Chat completions, validated category array |
| Image creation and edit | muse-image-1.0 | Images generations/edits |
| Recorded voice | muse-voice-transcribe-1.0 | ASR multipart transcribe |

Muse Wonder Full is not an API model. Model roles can be overridden among the three allowed reasoning IDs. No real-time voice or self-hosted open-weight deployment is included.

## Data and execution flow

```mermaid
flowchart TD
    A[Authorized LifeCanvas request] --> C{Explicit model opt-in}
    C -->|No| D[Deterministic LangGraph]
    C -->|Yes| E[Ember category routing]
    E --> D
    D --> F[Constraint-evaluated itinerary]
    F --> G[Wonder advisory tool loop]
    G --> H[Read-only supplied catalog lookup]
    H --> G
    F --> I[Spark creator draft]
    G --> J[Human review]
    I --> J
    J --> K[Existing approval gateway]
```

Model output does not set budgets, create external actions or bypass evaluator. The Wonder tool loop reads at most 20 already selected experiences; maximum three model turns and four tool calls per turn. Unknown tools or invalid arguments fail. Every tool message carries its matching call ID. Advice is untrusted text, not a modified itinerary. The Ember route output is validated against six categories; failure uses all categories. The default deterministic workflow remains available.

## API examples

Use Authorization: Bearer LIFE_CANVAS_TOKEN on all requests. To enable model routing send model_routing:true in POST /v1/plans. POST /v1/muse/plans/{id}/advice accepts {"prompt":"Explain the tradeoffs","consent":true}. This explicitly sends the prompt and a bounded subset of itinerary fields to Meta, not private profile/memory data.

POST /v1/muse/images accepts {"prompt":"A stylized sunset travel postcard","consent":true} and optionally image_id for editing an existing owner image. Provider-side image/web/shell tools are disabled. Returned base64 is decoded, normalized through the existing media service and stored privately as an AI-generated asset. POST /v1/muse/images/{id}/describe accepts the prompt and consent, sends the owner's image, and returns description without storing it. Use existing montage endpoint to combine generated or uploaded assets. No automatic publishing.

POST /v1/muse/voice/transcribe accepts raw WAV with X-Muse-Consent: yes; the adapter checks mono 16-bit PCM, 16/24 kHz, up to 300 seconds and 16 MiB, then uses the documented request/audio multipart contract. Transcript is returned to caller and not stored or automatically interpreted as an action.

## Remote MCP bridge

Run a separate process:

    uvicorn lifecanvas.remote_mcp:app --host 127.0.0.1 --port 8001

LC_CONNECTOR_TOKENS is a JSON mapping of existing user IDs to distinct high-entropy bearer tokens (different from LC_TOKENS). LC_API_URL points to the private LifeCanvas API. The streamable HTTP endpoint is /mcp. Deploy behind TLS, preserve authorization header, configure allowed hosts/origins for the SDK and validate with an MCP client. Connector token can only call plan_experience and list_catalog; no stored memory retrieval, approval or external writes. A plan proposal persists local planning state. This is a bearer-authenticated bridge, not OAuth 2.1 discovery or an enrolled consumer Muse integration. Meta AI Connectors are subject to developer preview enrollment and review. Do not expose on the public internet before security review.

## Test and release

MockTransport tests verify request URL, model ID, tool call/result pairing, invalid tools, image payload, audio multipart and consent rejection. Live smoke testing requires an approved key and incurs provider charges; no real API calls are made by tests. Existing repository CI failures are a release blocker. No claims of native Vibes, Quest, Ray-Ban, Muse Personal Agent deployment, or Wonder Full integration.

## Official references

- https://dev.meta.ai/docs/choose-a-model
- https://dev.meta.ai/docs/protocols/chat-completions
- https://dev.meta.ai/docs/tool-calling
- https://dev.meta.ai/docs/image-generation
- https://dev.meta.ai/docs/speech-to-text
- https://dev.meta.ai/products/connectors
