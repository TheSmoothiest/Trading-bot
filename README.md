# 📈 Crypto Trading Alert Bot
Sends Telegram alerts for entry signals, exit signals, and full trade plans for PEPE, SOL, and BTC.

---

## 🚀 SETUP GUIDE (Step by Step)

### STEP 1 — Create a Telegram Account
1. Download the Telegram app on your phone
2. Sign up with your phone number
3. Done!

### STEP 2 — Create Your Telegram Bot
1. Open Telegram and search for **@BotFather**
2. Send it the message: `/newbot`
3. Give your bot a name (e.g. "My Trade Alerts")
4. Give it a username ending in `bot` (e.g. "mytraderalerts_bot")
5. BotFather will give you a **TOKEN** — copy and save it (looks like: `123456789:ABCdef...`)

### STEP 3 — Get Your Chat ID
1. Search for **@userinfobot** on Telegram
2. Start it and it will reply with your **Chat ID** (a number like `987654321`)
3. Save that number

### STEP 4 — Deploy on Railway (Free Hosting)
1. Go to **railway.app** and sign up with GitHub
2. Click **"New Project"** → **"Deploy from GitHub repo"**
3. Upload this folder to a GitHub repo first (github.com → New Repo → upload files)
4. Connect Railway to your GitHub repo
5. In Railway, go to **Variables** and add:
   - `TELEGRAM_TOKEN` = your token from Step 2
   - `TELEGRAM_CHAT_ID` = your chat ID from Step 3
6. Railway will automatically run the bot 24/7 for free!

### STEP 5 — Add More Coins
Open `bot.py` and find this section:
```python
COINS = {
    "PEPEUSDT": "PEPE",
    "SOLUSDT":  "SOL",
    "BTCUSDT":  "BTC",
}
```
Add any coin you want by adding a line like:
```python
    "LINKUSDT": "LINK",
```
Use the Binance trading pair name (symbol + USDT).

---

## 📱 What Alerts Look Like

**Entry Alert:**
```
🟢 ENTRY ALERT — PEPE
Price: 0.00000342
RSI 15m: 48.2 | RSI 1H: 52.1
MA Ribbon: ✅ Bullish

TRADE PLAN
🔴 Stop Loss:      0.00000338 (-1.2%)
🎯 Target 1 (33%): 0.00000349 (+2%)
🎯 Target 2 (33%): 0.00000354 (+3.5%)
🎯 Target 3 (33%): 0.00000361 (+5.5%)

Action: Buy now. Sell 1/3 at each target.
Move stop up after each target hit.
```

**Exit Alert:**
```
🔴 EXIT ALERT — PEPE
Price: 0.00000375
RSI 15m: 74.3 ⚠️ OVERBOUGHT
RSI 1H: 68.2

Action: Consider taking profits.
If in trade: sell at least 50% now,
move stop up on remainder.
```

---

## ⚙️ Adjusting Settings
In `bot.py` you can change:
- `RSI_OVERSOLD = 35` — lower = only alerts on deeper dips
- `RSI_OVERBOUGHT = 72` — raise to let trades run longer before exit alert
- `ALERT_COOLDOWN_SEC = 900` — minutes between repeat alerts for same coin
- `CHECK_INTERVAL_SEC = 60` — how often it scans (in seconds)

---

## ❗ Important Notes
- This bot gives alerts based on technical analysis — always use your own judgment
- Never risk money you can't afford to lose
- Past signals do not guarantee future results
