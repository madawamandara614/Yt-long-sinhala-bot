# Dr. Bob Sinhala Horror YouTube Bot (Buffer GraphQL)

Automatically fetches popular videos under 30 minutes from `https://www.youtube.com/@Dr_Bob`, rewrites the transcript into spooky Sinhala horror narration using Gemini API, voices it with `si-LK-SameeraNeural` (Microsoft Edge Neural TTS — free), renders a dark horror 16:9 video, and publishes to YouTube via Buffer GraphQL API (`https://api.buffer.com`).

## Required GitHub Secrets
Add these under **Repo Settings -> Secrets and variables -> Actions**:

- `BUFFER_API_KEY` (Required) — Personal API key from Buffer (`https://publish.buffer.com/settings/api`)
- `GEMINI_API_KEY` (Required) — Free API key from Google AI Studio (`https://aistudio.google.com/apikey`)
- `GROQ_API_KEY` (Recommended) — Free API key from Groq (`https://console.groq.com/keys`) for Whisper transcription fallback & Gemini fallback
- `BUFFER_YOUTUBE_CHANNEL_ID` (Optional) — Auto-detected from Buffer if omitted
- `YT_COOKIES_B64` (Optional) — Base64-encoded `cookies.txt` if YouTube asks for bot verification
- `RAPIDAPI_KEY` (Optional) — Fallback channel video fetcher

## Local Offline Test
```bash
python bot.py --test
```
