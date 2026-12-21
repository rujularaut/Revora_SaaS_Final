# Local webhook testing with Twilio WhatsApp (development only)

This is a **local development** guide. ngrok is **not** part of the application and is
not referenced anywhere in `backend/`. Do not add it to application code.

## What you need

1. A Twilio account with a WhatsApp-capable sender (or the Twilio sandbox).
2. An **approved WhatsApp content template** with three Quick Reply buttons:

   | Button | Developer payload id |
   |--------|----------------------|
   | YES    | `review_yes`         |
   | EDIT   | `review_edit`        |
   | SKIP   | `review_skip`        |

   Body variables: `{{1}}` location, `{{2}}` customer name, `{{3}}` rating,
   `{{4}}` review text, `{{5}}` Gemini suggested reply.

3. `TWILIO_CONTENT_SID=HX...` set in `backend/.env` (do not commit it).

## 1. Run the backend locally

```bash
cd backend
venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

## 2. Expose it with ngrok (dev machine only)

```bash
ngrok http 8000
```

Copy the HTTPS URL it prints, e.g. `https://1a2b3c4d5e6f.ngrok-free.app`.

## 3. Point Twilio at the webhook

In the **Twilio Console -> Messaging -> WhatsApp -> Send test WhatsApp message** panel,
set *When to send* → *On message received* and paste:

```
https://<your-ngrok-host>/api/v1/webhooks/twilio/whatsapp
```

Choose the **POST** method. Save.

The backend validates the `X-Twilio-Signature` header against `TWILIO_AUTH_TOKEN`, so the
URL Twilio calls must match what you configure there exactly. ngrok ends HTTPS, so the backend
sees an `http://` address: put the full address from above in `TWILIO_WEBHOOK_URL` and restart.

## 4. Send yourself a test review

Create a negative review from the Revora dashboard (or `POST /api/v1/reviews`). Because
you now have a `TWILIO_CONTENT_SID`, Revora sends the template instead of a plain text
message, with the three Quick Reply buttons attached.

Tap **YES / EDIT / SKIP** and watch the review's status change on the dashboard.

## Troubleshooting

| Symptom | Cause |
|---|---|
| `403 invalid signature` | ngrok URL changed, `TWILIO_WEBHOOK_URL` is missing or outdated, or `TWILIO_AUTH_TOKEN` differs from the Twilio account. |
| Nothing happens, status stays `WAITING` | No open alert for that number. Confirm the alert's recipient matches the phone you are messaging from. |
| Twilio error `21654` | Outside the 24-hour window. Use the sandbox join code, or rely on an approved template. |
| Error `21211` | The `To` number is not valid E.164. |

## Driving the webhook without Twilio (fully local)

The automated tests do exactly this - see `backend/verify_whatsapp_workflow.py`. To do
it by hand, set `TWILIO_WEBHOOK_VALIDATE=false` **in your local environment only** and
POST the same form Twilio would send:

```bash
curl -X POST http://localhost:8000/api/v1/webhooks/twilio/whatsapp \
  -d "From=whatsapp:+919876543210" \
  -d "To=whatsapp:+15005550006" \
  -d "ButtonPayload=review_yes"
```

Every message id is handled once. Add `-d "MessageSid=SM-local-1"` to try that; a repeated id
does nothing.

The backend refuses to start with validation disabled unless `ENVIRONMENT` is `development` or
`test`.
