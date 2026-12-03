# Wearable and Vibes integrations

![Wearables](graphics/19-wearables-native.svg)
![Vibes](graphics/20-vibes-handoff.svg)

## Supported native Android path

The native companion in [mobile/android](../mobile/android) uses DAT 1.1.0. The Android client registers with Meta AI, requests OS Bluetooth and DAT camera permissions, waits for the device session to start, attaches a camera and captures an in-stream still photo. The reviewed image is normalized locally, then uploaded only after an explicit confirmation. A separate action sends an owned asset to Muse Spark for scene description; another stores a private multimodal memory linking the asset and user note. No continuous streaming to the backend or hidden recording is performed. The camera is stopped on backgrounding. Origin metadata is caller-declared, not device attestation.

## Vibes

Meta describes Vibes as an AI-video creation and sharing product; no documented public Vibes generation/publishing API was located as of 2026-12-03. LifeCanvas provides a public, user-operated workflow: prepare and save a prompt with optional itinerary scenes, copy it, open the official Vibes product, manually create or remix, export a video where supported and import it privately. Imported MP4 is validated, normalized by FFmpeg, and marked unverified user import. Existing Reels publishing remains a separate approval flow requiring authorized hosting and permissions. No cookie automation, private endpoint or automated Vibes publication is implemented.

## API contracts

| Endpoint | Purpose |
|---|---|
| GET /v1/vibes/status | Handoff capability and official product URL |
| POST /v1/vibes/briefs | Consent + prompt, optional owner plan/images |
| GET /v1/vibes/briefs/{id} | Owner-only brief retrieval |
| POST /v1/vibes/import | Raw MP4, X-Media-Consent: yes, optional brief_id |
| POST /v1/wearables/photos | Raw image, X-Media-Consent: yes |
| POST /v1/wearables/photos/{id}/remember | Consent + note/title/tags; memory reference |

Media upload is size-limited; video import accepts MP4 only, at most 40 MiB and 60 seconds, and uses fixed FFmpeg arguments and a local-file protocol allowlist. Use isolated transcoding workers, quotas and security updates before production deployment. Native app build, DAT hardware testing, official Vibes UX/export availability and live Muse calls are unverified. No iOS app, on-glasses display app, motion/speech SDK features or native Vibes API are included.

References: [DAT overview](https://developers.meta.com/wearables/device-access-toolkit/), [Android SDK](https://github.com/meta/meta-wearables-dat-android), [official Vibes](https://ai.meta.com/vibes/), [Vibes launch](https://about.fb.com/news/2025/09/introducing-vibes-ai-videos/).
