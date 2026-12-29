# PRISON360 — Multilingual Translation Guide (`MULTILINGUAL_TRANSLATION_GUIDE.md`)

- **Endpoint**: `POST /api/v1/translate`
- **Supported Target Languages**: English (`en`), Kannada (`kn`), Hindi (`hi`), Tamil (`ta`), Telugu (`te`). (ASR also preserves Malayalam `ml`.)
- **Behavior**: Detects `source_language`, returns `text_mode: "TRANSLATION"`, and returns `503 Service Unavailable` if the external translation endpoint is unreachable or returns empty output — never fabricating translations.
