# AI Medical Assistant — FastAPI Backend

FastAPI backend for visual medical-document understanding and user-confirmed reminders.

## Document understanding

- Google Gemini Vision is the only document-understanding provider. No OCR engine, OCR endpoint, or OCR fallback is used.
- Gemini model discovery uses the configured server key and caches the current API-supported `generateContent` models briefly. By default it selects an available Flash model (preferring Flash-Lite); optionally set `VISION_MODEL` to a currently listed generation-capable model. No model ID is assumed to remain available.
- Original image content is sent as visual image input to Gemini. PDF pages are rendered to images and sent visually; PDF text is never extracted for analysis.
- Pydantic schemas validate Gemini's structured output. Illegible prescription details and dates remain uncertain instead of being inferred.
- `POST /api/analyze/drawing` accepts one validated JPG, PNG, or WEBP image and returns a structured, non-diagnostic drawing explanation. It uses the same server-side Gemini configuration, authentication, rate limiting, and user-owned history as document analysis.
- Drawing reports include visible observations, a cautious possible interpretation, general educational context, next steps, uncertainty notes, and clearly separated visible-region explanations. The frontend reuses the existing multilingual voice, text-to-speech, and grounded document chat endpoints.
- Uploaded image bytes are processed in memory and are not saved with analysis history; only the structured analysis is retained. Users can delete saved analyses through the existing document deletion endpoint.
- Reminders are not created automatically from model output. A user must review and confirm the details and schedule.
- Reminder and notification records use the existing SQLite database and are isolated by user/session identifier.

## Local setup (Windows PowerShell)

```powershell
cd "D:\Affiliate Messo\AI Medical\AI Medical\AI Medical\backend"
copy .env.example .env
python -m pip install -r requirements.txt
```

Set `GEMINI_API_KEY` and `VISION_PROVIDER=gemini` in `backend/.env`, then run:

```powershell
python -m uvicorn app.main:app --reload --port 8000
```

The API docs are available at `http://127.0.0.1:8000/docs`.

## Web Push setup

Browser push requires HTTPS (except localhost) and server-side VAPID keys. Configure:

- `VAPID_PUBLIC_KEY`: base64url-encoded application server key (the frontend receives this public value).
- `VAPID_PRIVATE_KEY`: path to the generated private PEM file; keep it outside the repository.
- `VAPID_SUBJECT`: contact URI, such as `mailto:admin@example.com`.
- `PUSH_SUBSCRIPTION_ENCRYPTION_KEY`: Fernet key used to encrypt saved push subscriptions.

Generate the VAPID pair in a private directory outside the project. The command prints the public application server key:

```powershell
$keys = Join-Path $env:USERPROFILE "ai-medical-vapid"
New-Item -ItemType Directory -Force $keys | Out-Null
Push-Location $keys
vapid --gen --applicationServerKey
Pop-Location
```

Set `VAPID_PRIVATE_KEY` to the generated `private_key.pem` path and `VAPID_PUBLIC_KEY` to the printed application server key. Generate a Fernet encryption key separately:

```powershell
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

When VAPID or encryption configuration is absent, in-app notifications and reminder scheduling continue to work; browser push remains disabled. For production, set `ALLOW_DEMO_GUEST=false` and use the configured Supabase authentication.

## Tests

```powershell
python -m pytest -q
```
