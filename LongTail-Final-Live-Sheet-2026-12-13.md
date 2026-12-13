# LongTail Scout — final live sheet (Dec 13, 2026)

Use this once Lambda + EventBridge is live. It replaces the fixed-number
copy in the Dec 10 kit: with 15-minute refresh, any pool count written into
the submission, demo, or README goes stale within an hour and will not
match the board a judge opens. Everything below is evergreen — read
today's count/top pool off the screen when you record.

Fallback: if Lambda does not come up today, submit the snapshot version
from the kit instead (Dec 13 pull: 67 pools, 1 A / 22 B / 9 C / 5 D /
30 F, Punch A 83 — re-upload that zip first so screen and script match).
Do not claim 15-minute refresh anywhere unless Step 5 of the packet passed:
invoke Lambda, wait ~1 min, refresh, timestamp moves.

## Paste-ready Superteam fields (live version)

**Project name:** LongTail Scout

**Track:** Analytics

**One-liner:** A grading dashboard that scores long-tail Solana token
pools A–F on CoinGecko onchain data, refreshed every 15 minutes — with the
reasoning, and the unknowns, shown next to every grade.

**Description:**
Long-tail Solana pools are where discovery happens and where getting
rugged happens. LongTail Scout pulls new and trending pools from the
CoinGecko onchain API and grades each pool A–F from the signals that
data actually supports — liquidity, volume, pool age, trader breadth,
buy/sell balance, and momentum — with hard gates that cap the grade
when liquidity is too thin to exit or a pool is minutes old. Every pool
gets a scorecard with the inputs behind the grade and an explicit
unknowns panel for what this data alone cannot prove: holder
concentration, LP lock status, contract safety. No buy language, no
wallet connection, no trading — grades and evidence only, so a human
makes the call with eyes open. The board is live infrastructure, not a
snapshot: an AWS Lambda on an 15-minute EventBridge schedule re-pulls and
re-scores the pools and writes fresh data to S3, and the dashboard
(Amplify) reads it from there, so the grades stay current without
anyone touching it. In the ~26 hours between two manual pulls during
the build, 46 brand-new pools entered the board and 51 dropped off —
that churn is exactly why it refreshes itself.

**What it uses:** CoinGecko onchain API (new + trending Solana pools);
AWS Lambda + EventBridge (15-minute refresh), S3 (data), Amplify (hosting).

**Links:** https://longtail-scout-sol.amplify.app/ ·
https://github.com/rm495-cmd/longtailscout · [demo video URL, unlisted]

## Demo script (~2:30, read numbers off the board)

1. **0:00–0:20 — Problem.** "Thousands of Solana pools launch into the
   long tail. Most tools show you a price chart and hype. LongTail
   Scout shows you a grade, and exactly what that grade can't prove."
2. **0:20–0:50 — Board.** Show the list, point at the timestamp, use
   the grade filters. "These are the new and trending pools right now,
   graded A to F from CoinGecko onchain data, refreshed every 15 minutes by
   a Lambda on EventBridge. Filter to the A's and B's and the noise
   drops away." (Say the pool count you see on screen.)
3. **0:50–1:40 — One scorecard.** Open the top-graded pool on screen.
   Walk liquidity, volume, age, activity, then the unknowns panel:
   "Here's what the data does not tell us: holders, LP lock, contract
   safety. The grade never pretends otherwise."
4. **1:40–2:10 — The other end.** Open an F pool. "Same honesty at the
   bottom: thin liquidity and dead volume, named plainly, before
   anyone puts money near it."
5. **2:10–2:30 — Close.** "LongTail Scout: CoinGecko data, graded
   honestly, unknowns on the label, refreshed every 15 minutes so it stays true.
   Built for the Long Tail hackathon."

Keep API keys, email, and AWS account screens out of the recording.
Upload unlisted (not private), paste the link into the submission.

## LinkedIn post (after you submit)

I built a live risk screen for Solana's long tail.

LongTail Scout grades new and trending Solana pools A–F from CoinGecko
onchain data — liquidity, volume, age, trader breadth, buy/sell
balance, momentum — with hard caps when a pool is too thin to exit.
Every grade shows its reasoning and, just as important, what the data
can't prove: holder concentration, LP lock, contract safety.

It's not a snapshot. A Lambda on EventBridge re-scores the board every
hour, S3 holds the data, Amplify serves the dashboard. I never touch
it again.

Live: https://longtail-scout-sol.amplify.app/
Code: https://github.com/rm495-cmd/longtailscout

Built for the CoinGecko API × Superteam Long Tail hackathon. Grades
are a risk screen, not financial advice — most new pools go to zero,
and the F pile is the point.

## Finish order from the Acer

1. Packet Steps 1–4 (bucket, Lambda, test, 15-minute schedule).
2. Send Muse the bucket name → pre-edited index.html zip + README-live
   come back; one final Amplify deploy; verify timestamp moves.
3. GitHub: upload lambda_function.py, updated index.html, README-live
   (rename to README.md).
4. Record demo with script above → unlisted upload.
5. Paste fields above into Superteam Earn, add video link, submit
   (deadline Tue Dec 15, 6:59 PM ET — today beats Tuesday).
6. LinkedIn post above.
