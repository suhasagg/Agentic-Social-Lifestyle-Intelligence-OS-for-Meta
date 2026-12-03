# LifeCanvas native Android glasses companion

This is an independent Android client using the public Meta Wearables Device Access Toolkit **1.1.0** core and camera artifacts. JDK 17, Android SDK 36, Android 12+ (API 31) and Gradle 8.13/Android Studio are required. The project does not include a Gradle wrapper binary; open in Android Studio or run an installed compatible Gradle distribution: gradle :app:assembleDebug. Build and device validation have not been run.

1. Install Meta AI on the handset and pair compatible glasses. Enable Developer Mode for local testing.
2. Set mwdat_application_id and mwdat_client_token in local.properties for approved release-channel access (development placeholders default to 0).
3. Launch the companion. Enter your HTTPS LifeCanvas base URL and owner bearer token. Credentials remain in process UI state; no persistent token storage.
4. Register through Meta AI, grant Bluetooth and DAT camera permissions, explicitly start a session, then capture a photo. Review it before uploading. The camera is stopped when the app leaves the foreground.
5. Upload to /v1/wearables/photos, optionally send the owner image to Muse via separate consent, or save its reference and note as a private multimodal memory.
6. Use the Android share chooser for a reviewed photo or open the official Vibes experience. Receiving apps determine supported media; this does not directly post to Vibes.

DAT references: https://developers.meta.com/wearables/device-access-toolkit/ and https://github.com/meta/meta-wearables-dat-android . No unofficial Bluetooth protocol, background capture, passive recording, raw audio, display, motion, or Hey Meta voice invocation is implemented. The SDK remains subject to supported hardware and developer terms. Use official MockDeviceKit sample for setup and test permission denial, device disconnect, app background, capture/HEIC, server failures, and consent flows before release.
