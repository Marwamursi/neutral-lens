# Neutral Lens | العدسة المحايدة

AI tool for Sudan political news: highlights biased wording, suggests a neutral rewrite, and checks claims with web search. It can make mistakes; always check the sources yourself.

Live: https://neutral-lens.vercel.app

## Run locally

1. `pip install -r requirements.txt`
2. Create a `.env` file containing `GROQ_API_KEY=your_key` (never commit it).
3. `python server.py` then open http://127.0.0.1:8000 (or `streamlit run app.py` for the older Streamlit version).

## Deploy

The Vercel version is in `deploy/`. Add `GROQ_API_KEY` in Vercel and run `npx vercel --prod` from that folder.

## Pro subscription (bank transfer)

The Vercel version has a paid Pro plan: 100 analyses and 50 source checks a day for 30 days, paid by transfer to a Sudanese bank account (Faisal Islamic Bank by default).

How it works:

1. The visitor transfers the price, then enters their name, phone or email, and the transfer reference on the site. They get a Pro token at once, marked "pending".
2. The owner checks the transfer in the bank app, then approves or rejects it on `/admin.html`.
3. Approval gives 30 days of Pro. Paying again with the same token adds 30 more days. Each transfer reference can be used once.

Terms and refund policy: `/terms.html`. Without the bank settings the Pro box stays hidden and the site works as before.

Setup:

1. **Upstash** (upstash.com) → create a free Redis database → copy its REST URL and REST token. It keeps orders, tokens and daily counts when Vercel restarts. Without it, orders are lost on every restart.
2. **Vercel** → Project → Settings → Environment Variables, add:

   | Name | Value |
   | --- | --- |
   | `BANK_ACCOUNT` | the account number |
   | `BANK_ACCOUNT_NAME` | the account holder's name as the bank shows it |
   | `BANK_NAME` | optional, defaults to بنك فيصل الإسلامي السوداني |
   | `PRO_PRICE_SDG` | the price in Sudanese pounds, digits only, e.g. `15000` |
   | `PRO_DAYS` | optional, defaults to `30` |
   | `ADMIN_PASSWORD` | a long password for `/admin.html` (5 wrong tries lock it for 15 minutes) |
   | `CONTACT` | an email or phone shown on the terms page for refunds |
   | `UPSTASH_REDIS_REST_URL`, `UPSTASH_REDIS_REST_TOKEN` | from step 1 |

3. Redeploy: `npx vercel --prod` from `deploy/`.

## Tests

`python tests/test_payments.py` checks the daily limits, bank orders and the admin page. Groq is faked, so it needs no keys.

`python tests/test_core.py` checks that a bad reply from the model is tried again, and that only source links the search tool really opened are shown.

## Limits

The live site is a demo on a free API plan. The analysis and the source check use different Groq models (`GROQ_MODEL`, `GROQ_SEARCH_MODEL`), because Groq limits each model separately and one source check can use up most of a day's tokens. Each visitor (by IP) gets about 5 analyses and 3 source checks per day; Pro subscribers get 100 and 50. With Upstash set, the counters survive restarts; without it they are kept in memory and are best effort only.
