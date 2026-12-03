# Neutral Lens | العدسة المحايدة

AI tool for Sudan political news: highlights biased wording, suggests a neutral rewrite, and checks claims with web search. It can make mistakes; always check the sources yourself.

Live: https://neutral-lens.vercel.app

## Run locally

1. `pip install -r requirements.txt`
2. Create a `.env` file containing `GROQ_API_KEY=your_key` (never commit it).
3. `python server.py` then open http://127.0.0.1:8000 (or `streamlit run app.py` for the older Streamlit version).

## Deploy

The Vercel version is in `deploy/`. Add `GROQ_API_KEY` in Vercel and run `npx vercel --prod` from that folder.

## Limits

The live site is a demo on a free API plan. Each visitor (by IP) gets about 5 analyses and 3 source checks per day. The counter is kept in memory, so it is best effort, not a strict guarantee.
