# LongTail Scout

**Every new & trending Solana pool, graded A–F by a deterministic scorecard.**

Built for the **Long Tail hackathon** (CoinGecko API × Superteam) — Analytics track.
Submissions close **Dec 15, 2026, 23:59 UTC** on Superteam Earn.

**Live dashboard:** https://longtail-scout-sol.amplify.app/

**Demo video:** https://www.loom.com/share/670935864a1d4b25bed2b1d866c47f11
(deployed on AWS Amplify; data refreshed every 15 minutes — see Architecture)

## What it does

Solana's long tail launches thousands of pools a week; most are untradeable
within hours. LongTail Scout pulls the newest and trending pools from the
CoinGecko onchain API and grades each one on the things that decide whether
an exit even exists:

| Factor | Max | What it measures |
|---|---|---|
| Liquidity | 25 | Reserve in USD — can you get out? |
| Volume health | 15 | 24h volume vs market cap |
| Trader breadth | 15 | Unique traders in 24h |
| Buy/sell balance | 15 | Buyers vs sellers — two-sided or one-way flow? |
| Pool age | 15 | Survival past the launch danger window |
| Momentum sanity | 10 | Orderly move vs blow-off / collapse |

**Hard gates cap the grade** no matter how well the rest scores:
liquidity under $5K → F cap; under $25K → D cap; pool under 1 hour old → C cap;
+1000% in 24h → C cap; sellers 3-to-1 into a falling price → D cap.

Grades: A ≥ 80 · B 65–79 · C 50–64 · D 35–49 · F < 35.
Every grade ships with plain-language reasons (top strengths + top risks).

## Run it

```bash
python3 fetch_score.py   # pulls pools, scores them, writes data.json
# then serve the folder statically, e.g.:
python3 -m http.server 8000   # open http://localhost:8000
```

No dependencies beyond Python 3 stdlib.

## Data & API key

Development uses the keyless CoinGecko onchain (GeckoTerminal) API.
Hackathon builders receive the CoinGecko **Analyst plan free until
Dec 31, 2026** — set it and the fetcher sends it automatically:

```bash
export COINGECKO_API_KEY=...   # never commit this
python3 fetch_score.py
```

## Files

- `fetch_score.py` — data pull + deterministic scoring engine (local)
- `lambda_function.py` — the same engine as an AWS Lambda refresher
- `index.html` — the dashboard (filters, search, sort, expandable scorecards)
- `data.json` — generated snapshot (regenerated on every fetch)

## Architecture (live, every 15 minutes)

EventBridge (every 15 minutes) → Lambda `longtail-scout-refresh` pulls new +
trending Solana pools from the CoinGecko onchain API, scores them, and
writes `data.json` to S3 → the Amplify dashboard reads it from S3.
No manual re-uploads; the timestamp on the board is the last pull.

## Status

- [x] Scoring engine + live data pull
- [x] Dashboard with grade filters, search, sort, and expandable scorecards
- [x] CoinGecko Analyst-plan access connected (fetcher sends the key when
  `COINGECKO_API_KEY` is set)
- [x] Public GitHub repo — https://github.com/rm495-cmd/longtailscout
- [x] Public hosting — AWS Amplify manual deploy,
  https://longtail-scout-sol.amplify.app/
- [x] 15-minute auto-refresh — Lambda + EventBridge → S3 → Amplify
- [ ] Demo video (≤ 3 min)
- [ ] Superteam Earn submission (by Dec 15, 23:59 UTC)

## Honest limits

Grades use only what CoinGecko onchain data supports. Holder concentration,
LP lock status, and contract safety are shown as explicit unknowns, not
guessed. No wallet connection, no trading, no buy language.

*Grades are a risk screen, not financial advice. Most new pools go to zero —
the F pile is the point.*
