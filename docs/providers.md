# External provider contracts

- Discovery: POST configured HTTPS DISCOVERY_URL with bearer token and JSON {city,query}. Return at most 100 schema-valid Experience records, with trustworthy sources and timezone-aware timestamps. Inventory is not independently guaranteed.
- Booking: POST BOOKING_URL with Idempotency-Key, experience_id and source. Return reference and status. Provider must independently validate availability, payment, eligibility and price. Ambiguous mutation outcomes require reconciliation.
- Model routing: optional MODEL_BASE_URL/chat/completions, OpenAI-compatible JSON contract. Only request intent sent when opted in. Invalid model output falls back to all categories.
- Embeddings: EMBED_BASE_URL/embeddings, explicit separate ingest/query opt-ins. Provider policy and retention require review.
- Meta: approved Graph API version, credentials, app review and account eligibility required for Page, Instagram, WhatsApp and Messenger adapters. No private social graph access. Local MCP needs approved connector transport/auth for Meta AI. A dedicated Muse Model API implementation is documented in [muse.md](muse.md); live credentials and sandbox verification are required. Vibes uses a manual official-product handoff; Android glasses capture uses DAT 1.1.0, pending build/device validation. Native Quest and iOS integrations are not implemented.
