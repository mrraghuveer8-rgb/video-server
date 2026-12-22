# Video server (yt-dlp + FFmpeg) - UNTESTED starter

Endpoints (all need header `X-API-Key: <API_KEY>` except /health):
- POST /process-video  body: {videoId, logoUrl, outroUrl}  -> {downloadUrl}
- GET  /files/<name>   -> edited mp4

Edits applied: 720p normalise, light colour correction, loudness normalise, logo bottom-right, outro appended.
(trim-silence and fade-transitions from the workflow are ignored: silence trimming desyncs audio from video.)

## Deploy (Railway / Render / any VPS with Docker)
1. Put these 4 files in a GitHub repo (or upload to a VPS).
2. Create a service from the Dockerfile. Needs ~1 GB RAM, a persistent volume at /data.
3. Environment variables:
   - API_KEY = a long random string (you choose it)
   - PUBLIC_BASE_URL = the public https URL of the service
   - YTDLP_COOKIES_FILE = optional path to a cookies.txt (see below)
4. Open https://<your-url>/health -> should say {"ok": true}.

## Important
YouTube often blocks downloads from datacenter IPs ("Sign in to confirm you're not a bot").
If that happens, export cookies.txt from a browser logged into your own account, put it on the /data volume,
and set YTDLP_COOKIES_FILE=/data/cookies.txt.

## n8n credential
Create a custom-auth credential with header: X-API-Key = <API_KEY>, and use it on the two HTTP nodes.
