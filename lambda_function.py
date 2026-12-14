"""
LongTail Scout — Lambda refresher.

Runs every 15 minutes via EventBridge: pulls new + trending Solana pools from the
CoinGecko onchain API (GeckoTerminal), scores them with the same
deterministic scorecard as fetch_score.py, and writes data.json to S3.
The dashboard on Amplify reads that S3 object, so the board stays current
without anyone touching it.

Env vars:
  BUCKET  — S3 bucket that holds data.json (required)
  KEY     — object key, default "data.json"
  COINGECKO_API_KEY — optional; sent as x-cg-demo-api-key when set
  MIN_POOLS — refuse to publish a board with fewer pools than this, default 40

Safety: if any API page still fails after a retry, or the board has fewer than
MIN_POOLS pools, the run raises instead of uploading, so the last good
data.json stays live and the failure shows in the Lambda's Errors metric.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

BASE = "https://api.geckoterminal.com/api/v2"
NETWORK = "solana"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data.json")

API_KEY = os.environ.get("COINGECKO_API_KEY", "").strip()
HEADERS = {"Accept": "application/json;version=20230302"}
if API_KEY:
    HEADERS["x-cg-demo-api-key"] = API_KEY


MIN_POOLS = int(os.environ.get("MIN_POOLS", "40"))


class RefreshError(Exception):
    """The fetched data is incomplete; the existing data.json is kept."""


def fetch(url, retries=1, backoff=5.0):
    """GET JSON; retry once on rate limits, server errors and network errors."""
    for attempt in range(retries + 1):
        req = urllib.request.Request(url, headers=HEADERS)
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if attempt >= retries or not (e.code == 429 or e.code >= 500):
                raise
        except (urllib.error.URLError, TimeoutError):
            if attempt >= retries:
                raise
        time.sleep(backoff)


def fnum(x, default=0.0):
    try:
        if x is None:
            return default
        return float(x)
    except (TypeError, ValueError):
        return default


def score_pool(p, now):
    a = p["attributes"]
    reserve = fnum(a.get("reserve_in_usd"))
    vol24 = fnum(a.get("volume_usd", {}).get("h24"))
    fdv = fnum(a.get("fdv_usd"))
    true_mcap = fnum(a.get("market_cap_usd"))
    # Many new tokens report no market cap; size volume against FDV instead, and say so
    mcap = true_mcap or fdv
    mcap_is_fdv = not true_mcap and bool(fdv)
    # None when the API reports no 24h change: unknown, not "flat"
    chg24_raw = (a.get("price_change_percentage") or {}).get("h24")
    chg24 = fnum(chg24_raw, default=None) if chg24_raw not in (None, "") else None
    tx = a.get("transactions", {}).get("h24", {}) or {}
    buys = int(tx.get("buys", 0) or 0)
    sells = int(tx.get("sells", 0) or 0)
    buyers = int(tx.get("buyers", 0) or 0)
    sellers = int(tx.get("sellers", 0) or 0)
    traders = int(tx.get("unique_traders", 0) or 0)
    created = a.get("pool_created_at")
    age_h = None
    if created:
        try:
            dt = datetime.fromisoformat(created.replace("Z", "+00:00"))
            age_h = max(0.0, (now - dt).total_seconds() / 3600.0)
        except ValueError:
            age_h = None

    factors = []  # (key, label, points, max_points, note, kind) kind: pro|risk|neutral

    # 1) Liquidity — can you actually exit?
    liq_steps = [(1_000_000, 25), (500_000, 22), (250_000, 19), (100_000, 15),
                 (50_000, 11), (25_000, 8), (10_000, 5), (5_000, 2)]
    liq_pts = next((pts for thr, pts in liq_steps if reserve >= thr), 0)
    if reserve >= 250_000:
        factors.append(("liquidity", "Liquidity", liq_pts, 25,
                        f"Deep pool — ${reserve:,.0f} in reserve", "pro"))
    elif reserve >= 50_000:
        factors.append(("liquidity", "Liquidity", liq_pts, 25,
                        f"Workable liquidity — ${reserve:,.0f} in reserve", "neutral"))
    else:
        factors.append(("liquidity", "Liquidity", liq_pts, 25,
                        f"Thin liquidity — only ${reserve:,.0f} in reserve; exits will slip hard", "risk"))

    # 2) Volume vs market cap — is the activity real relative to size?
    if mcap > 0:
        ratio = vol24 / mcap
        if ratio >= 1.0:
            v_pts, note, kind = 15, f"Volume is {ratio:.1f}x market cap in 24h — heavily traded", "pro"
        elif ratio >= 0.5:
            v_pts, note, kind = 12, f"Volume/mcap {ratio:.2f} — active", "pro"
        elif ratio >= 0.25:
            v_pts, note, kind = 9, f"Volume/mcap {ratio:.2f} — moderate activity", "neutral"
        elif ratio >= 0.1:
            v_pts, note, kind = 6, f"Volume/mcap {ratio:.2f} — light activity", "neutral"
        elif ratio >= 0.03:
            v_pts, note, kind = 3, f"Volume/mcap {ratio:.2f} — quiet", "risk"
        else:
            v_pts, note, kind = 1, f"Volume/mcap {ratio:.2f} — nearly dormant", "risk"
    else:
        v_pts, note, kind = 3, "No market cap reported — volume can't be sized against it", "risk"
        ratio = None
    factors.append(("volume", "Volume health", v_pts, 15, note, kind))

    # 3) Trader breadth — how many distinct wallets showed up?
    tr_steps = [(5000, 15), (1000, 12), (500, 10), (200, 7), (100, 5), (50, 3), (20, 1)]
    tr_pts = next((pts for thr, pts in tr_steps if traders >= thr), 0)
    if traders >= 1000:
        factors.append(("breadth", "Trader breadth", tr_pts, 15,
                        f"{traders:,} unique traders in 24h — broad participation", "pro"))
    elif traders >= 200:
        factors.append(("breadth", "Trader breadth", tr_pts, 15,
                        f"{traders:,} unique traders in 24h", "neutral"))
    else:
        factors.append(("breadth", "Trader breadth", tr_pts, 15,
                        f"Only {traders:,} unique traders in 24h — a handful of wallets can move this", "risk"))

    # 4) Buy/sell balance — two-sided market or one-way flow?
    tot = buyers + sellers
    if tot >= 10:
        share = buyers / tot
        if 0.45 <= share <= 0.65:
            b_pts, note, kind = 15, f"Balanced flow — {buyers:,} buyers vs {sellers:,} sellers", "pro"
        elif 0.65 < share <= 0.75:
            b_pts, note, kind = 11, f"Buyer-heavy — {buyers:,} buyers vs {sellers:,} sellers", "neutral"
        elif 0.35 <= share < 0.45:
            b_pts, note, kind = 10, f"Slightly seller-heavy — {buyers:,} buyers vs {sellers:,} sellers", "neutral"
        elif 0.75 < share <= 0.85:
            b_pts, note, kind = 7, f"Very one-sided buying ({share:.0%} buyers) — frothy, often manufactured", "risk"
        elif 0.25 <= share < 0.35:
            b_pts, note, kind = 6, f"Seller-heavy — {buyers:,} buyers vs {sellers:,} sellers", "risk"
        elif share > 0.85:
            b_pts, note, kind = 3, f"Almost no sellers ({share:.0%} buyers) — one-sided flow rarely lasts", "risk"
        else:
            b_pts, note, kind = 2, f"Distribution — only {share:.0%} buyers", "risk"
    else:
        b_pts, note, kind = 2, "Too few traders in 24h to judge flow", "risk"
        share = None
    factors.append(("balance", "Buy/sell balance", b_pts, 15, note, kind))

    # 5) Age — survival is evidence
    if age_h is None:
        a_pts, note, kind = 3, "Pool creation time not reported", "risk"
    elif age_h >= 24 * 30:
        a_pts, note, kind = 15, f"Pool is {age_h/24:.0f} days old — survived the danger window", "pro"
    elif age_h >= 24 * 7:
        a_pts, note, kind = 13, f"Pool is {age_h/24:.0f} days old", "pro"
    elif age_h >= 24 * 3:
        a_pts, note, kind = 11, f"Pool is {age_h/24:.0f} days old", "neutral"
    elif age_h >= 24:
        a_pts, note, kind = 9, f"Pool is {age_h/24:.1f} days old", "neutral"
    elif age_h >= 6:
        a_pts, note, kind = 6, f"Pool is only {age_h:.0f} hours old", "neutral"
    elif age_h >= 1:
        a_pts, note, kind = 4, f"Pool is only {age_h:.0f} hours old — most new pools die here", "risk"
    elif age_h >= 0.25:
        a_pts, note, kind = 2, "Pool is under an hour old", "risk"
    else:
        a_pts, note, kind = 0, "Pool is minutes old — pure launch noise", "risk"
    factors.append(("age", "Pool age", a_pts, 15, note, kind))

    # 6) Momentum sanity — orderly moves score, blow-offs and collapses don't
    if chg24 is None:
        m_pts, note, kind = 3, "24h price change not reported", "risk"
    elif -20 <= chg24 <= 50:
        m_pts, note, kind = 10, f"Orderly 24h move ({chg24:+.0f}%)", "pro"
    elif 50 < chg24 <= 150:
        m_pts, note, kind = 7, f"Strong 24h run ({chg24:+.0f}%) — hot but not parabolic", "neutral"
    elif -50 <= chg24 < -20:
        m_pts, note, kind = 5, f"Down {chg24:.0f}% in 24h — falling, watch for a floor", "neutral"
    elif 150 < chg24 <= 400:
        m_pts, note, kind = 4, f"Up {chg24:+.0f}% in 24h — late-stage momentum risk", "risk"
    elif -80 <= chg24 < -50:
        m_pts, note, kind = 2, f"Down {chg24:.0f}% in 24h — heavy damage", "risk"
    elif chg24 > 400:
        m_pts, note, kind = 1, f"Up {chg24:+.0f}% in 24h — blow-off territory", "risk"
    else:
        m_pts, note, kind = 0, f"Down {chg24:.0f}% in 24h — collapse", "risk"
    factors.append(("momentum", "Momentum sanity", m_pts, 10, note, kind))

    raw = sum(f[2] for f in factors)

    # Hard gates — some facts cap the grade no matter what else scores well
    caps = []  # (max_score, reason)
    if reserve < 5_000:
        caps.append((24, f"Liquidity under $5K (${reserve:,.0f}) — an exit is theoretical"))
    elif reserve < 25_000:
        caps.append((49, f"Liquidity under $25K (${reserve:,.0f}) — capped at D"))
    if age_h is not None and age_h < 1:
        caps.append((64, "Under 1 hour old — unproven, capped at C"))
    if chg24 is not None and chg24 > 1000:
        caps.append((64, f"Up {chg24:+.0f}% in 24h — parabolic, capped at C"))
    if tot >= 10 and sellers >= 3 * max(buyers, 1) and chg24 is not None and chg24 < 0:
        caps.append((49, "Sellers outnumber buyers 3-to-1 into a falling price — capped at D"))

    score = raw
    gate_notes = []
    for cap, reason in caps:
        if score > cap:
            score = cap
            gate_notes.append(reason)

    def grade(s):
        return "A" if s >= 80 else "B" if s >= 65 else "C" if s >= 50 else "D" if s >= 35 else "F"

    pros = [f[4] for f in sorted((f for f in factors if f[5] == "pro"),
                                 key=lambda f: f[2] / f[3], reverse=True)][:2]
    risks = [f[4] for f in sorted((f for f in factors if f[5] == "risk"),
                                  key=lambda f: f[2] / f[3])][:2]
    risks = gate_notes + risks

    rel = p.get("relationships", {})
    base_id = (rel.get("base_token", {}).get("data", {}) or {}).get("id", "")
    token_address = base_id.replace("solana_", "") if base_id else ""
    dex_id = (rel.get("dex", {}).get("data", {}) or {}).get("id", "")

    name = a.get("name", "?")
    symbol = name.split(" / ")[0].strip() if " / " in name else name

    return {
        "pool_address": a.get("address"),
        "name": name,
        "symbol": symbol,
        "token_address": token_address,
        "dex": dex_id,
        "price_usd": fnum(a.get("base_token_price_usd")),
        # The page formats this as a number, so an unknown change is sent as 0;
        # the scorecard above already treats it as unknown.
        "change_h24": chg24 if chg24 is not None else 0.0,
        "change_h1": fnum(a.get("price_change_percentage", {}).get("h1")),
        "reserve_usd": reserve,
        "volume_h24": vol24,
        "mcap_usd": mcap or None,
        "mcap_is_fdv": mcap_is_fdv,  # the page labels mcap_usd "FDV" when true
        "fdv_usd": fdv or None,
        "unique_traders_h24": traders,
        "buys_h24": buys,
        "sells_h24": sells,
        "buyers_h24": buyers,
        "sellers_h24": sellers,
        "age_hours": round(age_h, 2) if age_h is not None else None,
        "created_at": created,
        "score": score,
        "raw_score": raw,
        "grade": grade(score),
        "factors": [
            {"key": f[0], "label": f[1], "points": f[2], "max": f[3], "note": f[4], "kind": f[5]}
            for f in factors
        ],
        "pros": pros,
        "risks": risks[:3],
        "geckoterminal_url": f"https://www.geckoterminal.com/solana/pools/{a.get('address')}",
    }


def build_data():
    now = datetime.now(timezone.utc)
    pools = {}
    sources = {}
    failed = []
    for kind in ("new_pools", "trending_pools"):
        for page in (1, 2):
            url = f"{BASE}/networks/{NETWORK}/{kind}?page={page}&include=base_token,dex"
            try:
                d = fetch(url)
            except Exception as e:
                print(f"fetch failed {kind} p{page}: {e}", file=sys.stderr)
                failed.append(f"{kind} p{page}")
                continue
            for p in d.get("data", []):
                addr = p["attributes"].get("address")
                if not addr:
                    continue
                pools.setdefault(addr, p)
                sources.setdefault(addr, set()).add(
                    "new" if kind == "new_pools" else "trending")
            time.sleep(1.2)  # stay polite on the keyless tier

    # Never replace a good board with a partial or empty one
    if failed:
        raise RefreshError(f"{len(failed)} of 4 API pages failed ({', '.join(failed)}); "
                           f"kept the existing data.json")
    if len(pools) < MIN_POOLS:
        raise RefreshError(f"only {len(pools)} pools fetched (minimum {MIN_POOLS}); "
                           f"kept the existing data.json")

    scored = []
    for addr, p in pools.items():
        s = score_pool(p, now)
        s["sources"] = sorted(sources.get(addr, []))
        scored.append(s)
    scored.sort(key=lambda s: (-s["score"], -s["volume_h24"]))

    dist = {g: sum(1 for s in scored if s["grade"] == g) for g in "ABCDF"}
    out = {
        "generated_at": now.isoformat(),
        "network": NETWORK,
        "pool_count": len(scored),
        "grade_distribution": dist,
        "data_source": "CoinGecko onchain API (GeckoTerminal)" + ("" if API_KEY else ", keyless tier"),
        "pools": scored,
    }
    print(f"built data: {len(scored)} pools, distribution {dist}")
    return out


if __name__ == "__main__":
    data = build_data()
    with open(OUT, "w") as fh:
        json.dump(data, fh, indent=1)
    print(f"wrote {OUT}")


def lambda_handler(event, context):
    bucket = os.environ["BUCKET"]
    key = os.environ.get("KEY", "data.json")
    import boto3  # in the Lambda runtime; imported here so local runs don't need it

    data = build_data()  # raises RefreshError rather than return a bad board
    boto3.client("s3").put_object(
        Bucket=bucket,
        Key=key,
        Body=json.dumps(data, indent=1).encode("utf-8"),
        ContentType="application/json",
        CacheControl="max-age=300",
    )
    return {
        "statusCode": 200,
        "body": json.dumps({
            "pool_count": data["pool_count"],
            "grade_distribution": data["grade_distribution"],
            "generated_at": data["generated_at"],
        }),
    }
