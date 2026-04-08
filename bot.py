"""
Trading Alert Bot — Trend Following Strategy
Designed to capture large moves (5-15%) not just quick scalps.
Uses trailing stops + scaled exits to stay in winning trades longer.
"""
import os
import time
import logging
import requests
import pandas as pd
import numpy as np

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(message)s')
logger = logging.getLogger(__name__)

TELEGRAM_TOKEN   = os.getenv("TELEGRAM_TOKEN")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")

COINS = {
    "PEPEUSDT": "PEPE",
    "SOLUSDT":  "SOL",
    "BTCUSDT":  "BTC",
}

# ── Strategy Settings ─────────────────────────────────────────────────────────
RSI_PERIOD         = 14
RSI_ENTRY_MIN      = 35    # Not in freefall
RSI_ENTRY_MAX      = 55    # RSI cooled enough to enter
RSI_FIRST_TRIM     = 75    # Take SMALL first profit here (25% only)
RSI_SECOND_TRIM    = 80    # Take second profit here (another 25%)
RSI_CHASE_WARNING  = 73    # Warn not to chase

# Profit targets — bigger to stay in the move
STOP_LOSS_PCT      = 0.013  # 1.3% initial stop
TARGET1_PCT        = 0.030  # +3%   — sell just 25%
TARGET2_PCT        = 0.060  # +6%   — sell another 25%
TARGET3_PCT        = 0.100  # +10%  — sell another 25%
# Final 25% uses trailing stop to catch the full move

TRAIL_STOP_PCT     = 0.025  # Trailing stop follows price — 2.5% below high
CHECK_INTERVAL_SEC = 60
ALERT_COOLDOWN_SEC = 600    # 10 min cooldown

positions  = {}
last_alert = {}
price_highs = {}  # track highest price since entry for trailing stop


def cooldown_ok(symbol: str, alert_type: str) -> bool:
    key = f"{symbol}_{alert_type}"
    ok  = (time.time() - last_alert.get(key, 0)) > ALERT_COOLDOWN_SEC
    if ok:
        last_alert[key] = time.time()
    return ok


# ── Telegram ──────────────────────────────────────────────────────────────────

def send_telegram(message: str):
    if not TELEGRAM_TOKEN or not TELEGRAM_CHAT_ID:
        print("\n" + "="*50 + "\n" + message + "\n" + "="*50)
        return
    url     = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    payload = {"chat_id": TELEGRAM_CHAT_ID, "text": message, "parse_mode": "Markdown"}
    try:
        r = requests.post(url, json=payload, timeout=10)
        r.raise_for_status()
    except Exception as e:
        logger.error(f"Telegram error: {e}")


# ── Market Data ───────────────────────────────────────────────────────────────

def get_klines(symbol: str, interval: str = "15m", limit: int = 220) -> pd.DataFrame:
    url    = "https://api.binance.com/api/v3/klines"
    params = {"symbol": symbol, "interval": interval, "limit": limit}
    r = requests.get(url, params=params, timeout=10)
    r.raise_for_status()
    df = pd.DataFrame(r.json(), columns=[
        "open_time","open","high","low","close","volume",
        "close_time","quote_volume","trades","taker_buy_base","taker_buy_quote","ignore"
    ])
    for col in ["open","high","low","close","volume"]:
        df[col] = df[col].astype(float)
    return df


# ── Indicators ────────────────────────────────────────────────────────────────

def calc_rsi(series: pd.Series, period: int = 14) -> pd.Series:
    delta = series.diff()
    gain  = delta.clip(lower=0).rolling(period).mean()
    loss  = (-delta.clip(upper=0)).rolling(period).mean()
    rs    = gain / loss.replace(0, np.nan)
    return 100 - (100 / (1 + rs))


def calc_smas(df: pd.DataFrame) -> pd.DataFrame:
    for p in [9, 50, 100, 200]:
        df[f"sma{p}"] = df["close"].rolling(p).mean()
    return df


# ── Core Analysis ─────────────────────────────────────────────────────────────

def analyze(symbol: str, name: str):
    try:
        df15 = get_klines(symbol, "15m")
        df1h = get_klines(symbol,  "1h")
    except Exception as e:
        logger.error(f"Data error {symbol}: {e}")
        return

    for df in [df15, df1h]:
        df["rsi"] = calc_rsi(df["close"], RSI_PERIOD)
        calc_smas(df)

    price    = df15["close"].iloc[-1]
    rsi_15   = df15["rsi"].iloc[-1]
    rsi_1h   = df1h["rsi"].iloc[-1]
    sma9     = df15["sma9"].iloc[-1]
    sma50    = df15["sma50"].iloc[-1]
    sma200   = df15["sma200"].iloc[-1]

    bullish_ribbon = sma9 > sma50

    pos   = positions.get(symbol)
    state = pos["state"] if pos else None

    # ── Update trailing high ───────────────────────────────────────────────────
    if state and state != "closed":
        prev_high = price_highs.get(symbol, price)
        price_highs[symbol] = max(prev_high, price)

    # ══════════════════════════════════════════════════════════════════════════
    # NO POSITION — Look for entry
    # ══════════════════════════════════════════════════════════════════════════
    if state is None or state == "closed":

        # Chase warning
        if rsi_15 >= RSI_CHASE_WARNING and cooldown_ok(symbol, "chase"):
            msg = (
                f"⚠️ *DON'T CHASE — {name}*\n"
                f"━━━━━━━━━━━━━━━━━━━━\n"
                f"💰 Price: `{price:.8f}`\n"
                f"📊 RSI 15m: `{rsi_15:.1f}` — OVERBOUGHT 🚨\n\n"
                f"🚫 This is where we *exit*, not enter.\n"
                f"⏳ Wait for RSI to cool back to *40–55*.\n"
                f"📌 The move already happened — next entry comes on the pullback."
            )
            send_telegram(msg)

        # Entry signal
        elif RSI_ENTRY_MIN <= rsi_15 <= RSI_ENTRY_MAX and rsi_1h < 65 and cooldown_ok(symbol, "entry"):
            stop = round(price * (1 - STOP_LOSS_PCT), 8)
            t1   = round(price * (1 + TARGET1_PCT),   8)
            t2   = round(price * (1 + TARGET2_PCT),   8)
            t3   = round(price * (1 + TARGET3_PCT),   8)
            trail_initial = round(price * (1 - TRAIL_STOP_PCT), 8)
            ribbon = "✅ Bullish" if bullish_ribbon else "⚠️ Mixed"

            positions[symbol]   = {"state": "entered", "entry": price, "stop": stop, "targets_hit": 0}
            price_highs[symbol] = price

            msg = (
                f"🟢 *ENTRY SIGNAL — {name}*\n"
                f"━━━━━━━━━━━━━━━━━━━━\n"
                f"💰 *Enter at:* `{price:.8f}`\n"
                f"📊 *RSI 15m:* `{rsi_15:.1f}` | *RSI 1H:* `{rsi_1h:.1f}`\n"
                f"📈 *MA Ribbon:* {ribbon}\n\n"
                f"📋 *TRADE PLAN — Stay in the move!*\n"
                f"🔴 *Stop Loss:* `{stop:.8f}` (-1.3%) — Set NOW\n\n"
                f"🎯 *Sell 25% at:* `{t1:.8f}` (+3%)\n"
                f"🎯 *Sell 25% at:* `{t2:.8f}` (+6%)\n"
                f"🎯 *Sell 25% at:* `{t3:.8f}` (+10%)\n"
                f"🎯 *Last 25%:* Trailing stop follows price up automatically\n\n"
                f"💡 *Strategy:* We sell in small pieces so we stay in big moves.\n"
                f"The trailing stop catches the rest if it keeps running! 📈"
            )
            send_telegram(msg)
            logger.info(f"{name} — Entry alert at {price}")

        else:
            logger.info(f"{name} | {price:.8f} | RSI15={rsi_15:.1f} | RSI1H={rsi_1h:.1f} — no signal")

    # ══════════════════════════════════════════════════════════════════════════
    # IN POSITION — Manage the trade
    # ══════════════════════════════════════════════════════════════════════════
    else:
        entry       = pos["entry"]
        stop        = pos["stop"]
        targets_hit = pos["targets_hit"]
        pct_gain    = ((price - entry) / entry) * 100
        high        = price_highs.get(symbol, price)
        trail_stop  = round(high * (1 - TRAIL_STOP_PCT), 8)

        # ── STOP / TRAIL STOP HIT ─────────────────────────────────────────────
        effective_stop = max(stop, trail_stop if targets_hit > 0 else 0)
        if price <= effective_stop:
            result = "profit" if pct_gain > 0 else "loss"
            emoji  = "✅" if pct_gain > 0 else "❌"
            msg = (
                f"🔴 *{'TRAILING STOP' if targets_hit > 0 else 'STOP LOSS'} HIT — {name}*\n"
                f"━━━━━━━━━━━━━━━━━━━━\n"
                f"💰 Price: `{price:.8f}`\n"
                f"📍 Entry: `{entry:.8f}`\n"
                f"{emoji} Result: `{pct_gain:+.2f}%` ({result})\n\n"
                f"📌 Exit any remaining position now.\n"
                f"{'Great trade — capital protected and profits locked! 🏆' if pct_gain > 0 else '✅ Stop worked — capital protected. Next setup coming.'}"
            )
            send_telegram(msg)
            positions[symbol]["state"] = "closed"
            return

        # ── TARGET 1 — Sell 25% at +3% ───────────────────────────────────────
        if targets_hit == 0 and price >= round(entry * (1 + TARGET1_PCT), 8) and cooldown_ok(symbol, "t1"):
            new_stop = round(entry * 1.003, 8)  # Move stop just above entry
            positions[symbol]["stop"]        = new_stop
            positions[symbol]["targets_hit"] = 1
            msg = (
                f"🎯 *TAKE FIRST PROFIT — {name}* (+3%)\n"
                f"━━━━━━━━━━━━━━━━━━━━\n"
                f"💰 Price: `{price:.8f}` (+{pct_gain:.2f}%)\n"
                f"📊 RSI 15m: `{rsi_15:.1f}`\n\n"
                f"✅ *Sell 25% of your position*\n"
                f"🔐 *Move stop to:* `{new_stop:.8f}` (just above entry)\n"
                f"💡 You can't lose now — let the other 75% run!\n\n"
                f"🎯 Next target: +6% at `{round(entry*(1+TARGET2_PCT),8):.8f}`"
            )
            send_telegram(msg)

        # ── RSI First trim — only 25% if RSI spikes ──────────────────────────
        elif targets_hit == 0 and rsi_15 >= RSI_FIRST_TRIM and cooldown_ok(symbol, "rsi_trim1"):
            new_stop = round(price * 0.988, 8)
            positions[symbol]["stop"]        = new_stop
            positions[symbol]["targets_hit"] = 1
            msg = (
                f"⚡ *RSI SPIKE — Trim 25% — {name}*\n"
                f"━━━━━━━━━━━━━━━━━━━━\n"
                f"💰 Price: `{price:.8f}` (+{pct_gain:.2f}%)\n"
                f"📊 RSI 15m: `{rsi_15:.1f}` ⚠️ Getting hot\n\n"
                f"✅ *Sell just 25%* — don't exit everything!\n"
                f"🔐 *Move stop to:* `{new_stop:.8f}`\n\n"
                f"📌 RSI heating up but we stay in the trade.\n"
                f"Selling a small piece and holding the rest for bigger gains."
            )
            send_telegram(msg)

        # ── TARGET 2 — Sell another 25% at +6% ───────────────────────────────
        elif targets_hit == 1 and price >= round(entry * (1 + TARGET2_PCT), 8) and cooldown_ok(symbol, "t2"):
            new_stop = round(price * 0.975, 8)
            positions[symbol]["stop"]        = new_stop
            positions[symbol]["targets_hit"] = 2
            msg = (
                f"🎯 *TAKE SECOND PROFIT — {name}* (+6%)\n"
                f"━━━━━━━━━━━━━━━━━━━━\n"
                f"💰 Price: `{price:.8f}` (+{pct_gain:.2f}%)\n"
                f"📊 RSI 15m: `{rsi_15:.1f}`\n\n"
                f"✅ *Sell another 25%*\n"
                f"🔐 *Move stop to:* `{new_stop:.8f}`\n\n"
                f"🎯 Next target: +10% at `{round(entry*(1+TARGET3_PCT),8):.8f}`\n"
                f"💡 50% already secured — last 50% is pure upside!"
            )
            send_telegram(msg)

        # ── RSI Second trim ───────────────────────────────────────────────────
        elif targets_hit == 1 and rsi_15 >= RSI_SECOND_TRIM and cooldown_ok(symbol, "rsi_trim2"):
            new_stop = round(price * 0.975, 8)
            positions[symbol]["stop"]        = new_stop
            positions[symbol]["targets_hit"] = 2
            msg = (
                f"⚡ *RSI EXTREME — Trim Another 25% — {name}*\n"
                f"━━━━━━━━━━━━━━━━━━━━\n"
                f"💰 Price: `{price:.8f}` (+{pct_gain:.2f}%)\n"
                f"📊 RSI 15m: `{rsi_15:.1f}` 🚨 Very overbought\n\n"
                f"✅ *Sell another 25%*\n"
                f"🔐 *Move stop to:* `{new_stop:.8f}`\n"
                f"💡 Trailing stop now following price — holding rest for the big move."
            )
            send_telegram(msg)

        # ── TARGET 3 — Sell another 25% at +10% ──────────────────────────────
        elif targets_hit == 2 and price >= round(entry * (1 + TARGET3_PCT), 8) and cooldown_ok(symbol, "t3"):
            positions[symbol]["targets_hit"] = 3
            msg = (
                f"🎯 *TAKE THIRD PROFIT — {name}* (+10%) 🏆\n"
                f"━━━━━━━━━━━━━━━━━━━━\n"
                f"💰 Price: `{price:.8f}` (+{pct_gain:.2f}%)\n"
                f"📊 RSI 15m: `{rsi_15:.1f}`\n\n"
                f"✅ *Sell another 25%*\n"
                f"🎯 *Last 25% running with trailing stop at:* `{trail_stop:.8f}`\n\n"
                f"💡 Let the final piece ride — trailing stop will exit automatically\n"
                f"when the move reverses. This is how we catch 15-20% moves! 🚀"
            )
            send_telegram(msg)

        # ── TRAILING STOP UPDATE — notify when stop moves up significantly ────
        elif targets_hit > 0 and cooldown_ok(symbol, "trail_update"):
            prev_stop = pos["stop"]
            if trail_stop > prev_stop * 1.005:  # Only notify if stop moved up meaningfully
                positions[symbol]["stop"] = trail_stop
                msg = (
                    f"📈 *TRAILING STOP MOVED UP — {name}*\n"
                    f"━━━━━━━━━━━━━━━━━━━━\n"
                    f"💰 Price: `{price:.8f}` (+{pct_gain:.2f}%)\n"
                    f"📊 RSI: `{rsi_15:.1f}`\n\n"
                    f"🔐 *New trailing stop:* `{trail_stop:.8f}`\n"
                    f"📌 Stop follows price up — locking in more profit as it runs."
                )
                send_telegram(msg)

        else:
            logger.info(f"{name} | {price:.8f} | RSI15={rsi_15:.1f} | +{pct_gain:.2f}% | Targets hit: {targets_hit}")


# ── Main Loop ─────────────────────────────────────────────────────────────────

def main():
    send_telegram(
        "🤖 *Trading Bot Started — Trend Following Mode*\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"👀 Monitoring: *{', '.join(COINS.values())}*\n\n"
        "📋 *Strategy: Stay in big moves*\n"
        "🟢 Entry when RSI cooled (35-55)\n"
        "🎯 Sell in 25% pieces — not all at once\n"
        "📈 Trailing stop follows price up\n"
        "⚠️ Chase warnings when RSI overbought\n"
        "🎯 Targets: +3%, +6%, +10%, then trail\n\n"
        "Go live your life — I'll watch the charts! 📈"
    )
    while True:
        for symbol, name in COINS.items():
            analyze(symbol, name)
            time.sleep(2)
        logger.info(f"Scan complete. Next in {CHECK_INTERVAL_SEC}s...")
        time.sleep(CHECK_INTERVAL_SEC)


if __name__ == "__main__":
    main()
