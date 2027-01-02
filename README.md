# Forge API

Python (FastAPI) backend for the Forge partnership app. Auth and data live in **Supabase**; this service sits between the app and Supabase and also talks to **M-Pesa (Daraja)**. Hosted on **Render**.

```
app (Expo)  --login-->  Supabase Auth
app (Expo)  --Bearer token-->  Forge API (Render)  --user's token (RLS)-->  Supabase Postgres
Safaricom   --callback-->  Forge API  --service role-->  mpesa_deposits
```

Because the API forwards the caller's own token to Postgres, row level security decides what each partner can read or write. The service-role key is used only to complete M-Pesa deposits from Safaricom's callback.

## 1. Supabase setup

1. Create a project at supabase.com.
2. **SQL Editor**: run these in order
   - `sql/001_core_schema.sql`
   - `sql/002_mpesa.sql`
3. **Authentication > Providers > Email**: turn **off** "Allow new users to sign up" (the app has no sign-up screen; accounts are created by you).
4. **Authentication > Users > Add user** for each partner (email, password, tick "Auto Confirm User"). Optionally add `{"full_name": "Deon"}` as user metadata.
5. **Settings > API**: copy the project URL, the anon/publishable key and the service role key.

## 2. Run locally

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                  # fill in the Supabase values
uvicorn app.main:app --reload
```

Docs at http://localhost:8000/docs. Tests: `pytest`.

## 3. Deploy on Render

1. Push this repo to GitHub, then in Render choose **New > Blueprint** and select it (`render.yaml` is read automatically), or create a Web Service with:
   - Build: `pip install -r requirements.txt`
   - Start: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
2. Set the environment variables from `.env.example`. After the first deploy, set `PUBLIC_BASE_URL` to the service URL (e.g. `https://forge-api.onrender.com`).
3. Check `https://<your-service>/health`.

The free plan sleeps after inactivity, so the first request can take about a minute.

## 4. M-Pesa

M-Pesa prompts go through **PayHero first** (`PAYHERO_USERNAME`, `PAYHERO_PASSWORD`, `PAYHERO_CHANNEL_ID`), and fall back to Daraja if PayHero fails or isn't set up. For the Daraja fallback, create an app at developer.safaricom.co.ke, then set `MPESA_CONSUMER_KEY` and `MPESA_CONSUMER_SECRET`. The sandbox shortcode (`174379`) and its public passkey are built in; the callback URL and its secret are derived automatically. Move to `MPESA_ENV=production` only with your own paybill/till and go-live approval.

## Endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/health` | Liveness |
| GET | `/me` | Signed-in user and partner seat |
| POST | `/partnerships` | Create a partnership and take a seat |
| POST | `/partnerships/join` | Take the other seat |
| GET | `/partnerships/{id}/events` | Read the ledger log (optional `after`) |
| POST | `/partnerships/{id}/events` | Append events (attributed to your own seat only) |
| POST | `/mpesa/stkpush` | Send an M-Pesa payment prompt |
| POST | `/mpesa/callback/{secret}` | Safaricom's result (not for the app) |
| GET | `/mpesa/deposits` | Recent deposits and their status |

Ledger events cannot be changed or deleted: the API has no such route and a database trigger rejects it for everyone.

## Accounts

There is no sign-up. Run `sql/001_core_schema.sql`, `sql/002_mpesa.sql`, then edit the emails and passwords at the top of `sql/003_create_partners.sql` and run it. It creates both logins, the shared partnership, and closes sign-ups. Also turn off *Allow new users to sign up* in Supabase Authentication.
