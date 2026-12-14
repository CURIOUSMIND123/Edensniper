# CPR Breakout alerts: live, free, without TradingView

Free TradingView accounts now show Nifty and Sensex 15 minutes late, and the live-data add-on costs over Rs 1,000 a
month. Brokers' charts (Groww, Dhan, Zerodha) show live prices for free but can't run our own indicator.

[`cprb_alerts.py`](cprb_alerts.py) follows the same rules as the indicator (`tradingview/cpr_breakout.pine`, its
default settings) on live 1-minute candles from Upstox's free public candle data. It doesn't need an Upstox account
or a login. It tells you:

- **before 9:15:** the plan for the day: CPR, narrow or not, the volume POC (Nifty), the 3-day volume lines, yesterday's high
  and low, the CPR Magnet trigger prices;
- **9:16:** CPR Magnet BUY / SELL, or "no magnet today";
- **9:30:** the 15-minute range and the one breakout trade that is still allowed: "SELL when price touches X". Set
  a price alert in Groww at X, so you aren't late;
- **9:30-2:30:** volume-line trades (and liquidity sweeps if switched on);
- **the volume check (Sensex):** a signal whose volume doesn't agree is skipped, with a message saying so;
- **every trade:** BUY = buy the ATM call, SELL = buy the ATM put, with the stop, the target (or when to book half
  and move the stop), and the exit with points and rupees. Each entry also names **T1** (where it books half; a
  volume-line trade: its target) and **T2 / T3**, the next two price levels beyond T1, for reference only.

Alerts appear on the screen (with a beep) and, if you set it up, on your phone through Telegram (free).

**Rules** (top of the file):

- `RULES = 'classic'` (default): the original rules (daily plan + 3-day volume lines; book half, trailing, out by
  3:15); **the volume check** (`VOLCHECK`, on for Sensex): a BUY only if, over the last 2 hours (`VOL_WINDOW` = 24
  five-minute candles), the up candles carried more NIFTYBEES volume than the down candles; a SELL only if the
  down candles did. A signal it stops is reported ("skipped: the volume doesn't agree"). About the same points as
  without it from a third fewer trades, with much smaller losing runs. `SWEEP = True` adds liquidity sweeps of
  yesterday's high / low (more points, twice the trades); `LADDER = True` the volume-line ladder.
  **The largest stop** (from 17 October 2026): `STOP_MAX = {'nifty': 55, 'sensex': 170}` points with `STOP_MODE =
  'stop'`: a wider stop (the other side of the 15-minute range, 0.3% Magnet, the previous line) is moved in to it;
  book half, the targets and the trail stay where they were; the alert says "capped at 55 / 170 points". 2023-2026
  (the program's own trades): Sensex +682 / +528 / +1,206 / +8,183 a year (before +805 / −738 / +972 / +9,166), worst
  trade −182 (before −789); Nifty −135 / −505 / −224 / +1,638 (before −275 / −267 / −416 / +2,389), worst −59 (before
  −183). 95% of the calls that reached T1 came back less than 55 / 171 points first (`research/quant/mae_study.py`).
  `STOP_MAX = {'nifty': 0, 'sensex': 0}` goes back to each setup's own stop.
  **CPR BREAK calls** (`CPR_CALLS = True`; on again from 21 October 2026, the user: "add whatever makes money"): their own trades next to the others (one at a
  time; one may be open together with another call). The first 1-minute touch of today's CPR top from below -> BUY,
  of its bottom from above -> SELL (each once a day, 9:16-2:30), at the close of that candle, when one of four things
  holds: today's CPR overlaps yesterday's; the touch is between 10:00 and 11:30; price is still inside the 15-minute
  range; the day opened beyond that side of the CPR, came back and broke out again with RSI 14 (5-minute) above 55
  (BUY) / below 45 (SELL). Target `CPR_TP` 60 / 200 points, stop `CPR_SL` 35 / 100, out by 3:15; the CPR-vs-yesterday,
  gap, POC and volume rules of the other calls don't apply. The alert says which of the four held. 2023 / 2024 /
  2025 / 2026 after costs: Nifty +131 / +211 / +111 / +636 points (91 / 145 / 128 / 81 trades), Sensex +2,734 /
  +419 / +2,594 / +1,366 (103 / 156 / 127 / 90); the target came first on 34-46% (break-even 41% / 37%)
  (`research/quant/cpr_plus.py`; the program's own trades match that test). `CPR_CALLS = False` turns them off.
  **More extra calls** (from 21 October 2026, their own trades): `OHL_CALLS` OPEN HIGH LOW on Nifty (9:30: the first
  15 minutes never above the open -> SELL, never below -> BUY; target 1x the stop), `GAPFILL_CALLS` GAP FILL on Sensex
  (9:20: a 0.5-1.5% gap and a first 5 minutes back against it -> toward the fill, half way), `REENTRY_CALLS` SECOND
  CHANCE on Sensex (a call stopped, then the day turns its way -> a limit order back at the CPR edge, stop 170, held
  to 3:15), `OIWALL_CALLS` OI WALL on Sensex (a 5-minute candle reaches yesterday's call OI wall - the strike with
  the most call open interest, from BSE's F&O file of the evening before, `oi_walls()` - and closes back under it ->
  SELL; the put wall and back over it -> BUY; not against today's CPR vs yesterday's; stop at that candle's high / low,
  at most 170; target 2x the stop). They made money in 2024-2026 (SECOND CHANCE: every year 2023-2026; OI WALL +464 /
  +401 / +406, Sensex OI exists from 2024) and win about 4-6 in 10 (`research/quant/classic_setups.py`, `reentry.py`,
  `oi_test.py`, `extras_check.py`).
  **D BUY / D SELL, paper only** (from 23 October 2026, `DELTA_CALLS`): each call is marked with what the near Nifty
  future's order-flow delta said in the 5 minutes before it (estimated from its 1-minute candles: volume x where the
  candle closed in its range): agreed (10%+ of the volume the call's way: an alert "D BUY / D SELL (PAPER, order
  flow)", a "D BUY" mark on the chart), against, or flat. The same trade as the call; nothing else changes. The score
  so far is on the app's Calls screen (`DATA_DIR/delta-paper.jsonl`); the chart's table shows the last 5 minutes' and
  the day's delta. Why: `research/quant/delta_test.py` (59 sessions; Nifty calls with the delta agreeing won 67%).
  **Trend / no reversal** (from 19 October 2026): at each 5-minute close from 9:35, a FALLING day (price below both
  the day's open and the CPR) or a RISING day (above both). From such moments in 2023-2026 price turned 60 / 200
  points the other way before 35 / 100 more only about 1 time in 3 before 10:30, 1 in 4 to 12:30, 1 in 5 after
  (`REV_CHANCE`; break-even 41% / 37%), and no reversal sign changed that (`research/quant/reversal_odds.py`). The
  chart shows it in a red / green bar at the top, the app on the Calls screen, and an alert says it once a day per
  direction: "FALLING DAY ... No sign of a reversal ... Don't BUY against it while price stays below X". A call
  (other than CPR BREAK) against the trend says "CAREFUL: this is against today's trend" (such calls won about 3 in
  10 and lost money).
  **Set for each index:** `VOLCHECK = {'nifty': False, 'sensex': True}` and `POC_DAYS = {'nifty': 1, 'sensex': 0}`:
  on Nifty the Magnet and the breakout buy only above yesterday's volume POC and sell only below it, with no volume
  check; on Sensex the volume check, with no POC filter (0). Tested on 2026 (`y2026_pocdays.py`): Nifty 93 trades,
  +2,389 (with the 30-day POC and the volume check +2,214); Sensex 82 trades, +9,166 (+8,001).
  `STOP_MAX = {'nifty': 30, 'sensex': 100}` holds every stop to that many points (`STOP_MODE`: 'pull' / 'stop' moves
  a wider stop in, 'skip' skips the trade). Tested on 2026 it about halved the profit (`y2026_stopcap.py`), so it
  is off (0).
- `RULES = 'rr'`, **1:4 trades**: every stop at most 0.21% of price (`STOP_PCT`), target 4x the stop
  (`RR_TARGET`), held until the target, the stop or 3:15; only the CPR Magnet and the breakout on the pullback
  (a limit order back at the broken 15-minute level).
- `RULES = 'small'`: stops of at most 150 Sensex / 45 Nifty points (`STOP_CAP`), out within 60 minutes
  (`HOLD_MIN`), target 2x the stop for the pullback, plus volume-line trades.

The chart shows a waiting limit order as a blue "LIMIT" line.

## The option chain and option charts

`/options` (with the key; also the app's Options screen): the current expiry's chain for both indices from Groww's public
data (`option_chain()`, refreshed at most every 3 seconds while someone looks), and a chart of any contract
(`option_chart()`: today's 1-minute candles from Upstox, the minutes after them from the live prices, the option's CPR
from its previous day). Data: `/api/options?i=nifty|sensex`, `/api/optchart?ex=NSE|BSE&t=<token>`.

Light, like TradingView and Groww (the chart page, the options page and the app; from 21 October 2026). The chart
page also has the indicator's table top right as on TradingView (Info: today's CPR, bias, the 15-minute range, the POC
/ value area, today's trades and points). Laid out like Groww's option chain on a wide screen (a computer): the chart on the left and the chain beside it; on a
phone (the app) the chart on top at full width and the chain under it. Above the chain: the PCR (put OI / call OI around the money), the call OI wall (the strike with
the most call OI: resistance) and the put OI wall (support); each strike shows its OI as a bar and its OI change, and
"OI table" switches to OI-only columns. Tap the index price for the index chart (`/api/optchart?t=index&i=`): today's
candles with the CPR, R1 / S1 / R2 / S2, yesterday's high / low, the 15-minute range, the POC and the OI walls.

OI recorder: in market hours the program writes each index's chain around the money once a minute to
`DATA_DIR/oi/<day>-<index>.jsonl` (minute, spot, PCR, walls, and per strike call OI / price, put OI / price) - free
intraday OI history doesn't exist for past days, so this builds it for later tests (about 1 MB a day).

Bitcoin (from 31 October 2026, `/btc`, the app's BTC screen): BTCUSDT perpetual from Binance's public data (spot
when Binance refuses its futures data where the server is), 1 / 5 / 15 minutes, with yesterday's (UTC) high / low,
the Asia range, the London range (1:30-1:45 pm IST), the 24-hour high / low and volume POC, the round $1,000s and the
order flow (taker buys minus sells). Paper calls (`BTC_CALLS`): the London opening-range breakout (the first 5-minute
close beyond that range until 5:30 pm IST, target 450 / stop 150 dollars), drawn as position boxes; alerts of kind
`btc`, off until "BTC alerts" is on (`/api/settings?btc_alerts=1`). Chosen on July - October 2026 (+$967 a BTC), it
FAILED the 2024-2026 re-check (`research/quant/btc_stop_autopsy.py`, the same rule): 2024 −$18,108, 2025 −$20,400,
2026 +$1,358 a BTC, no better than random entries, so the screen marks it "watch only"; nothing tested on BTC beat a
coin flip (`btc_scalp.py`, `btc_confluence.py`, `btc_signs.py`).

The Flow screen (from 8 December 2026; `flow.py`, `flow.html`, `/flow`, `/api/flow`, `FLOW_SCREEN`): a background
loop every 15 seconds works out, for Nifty, Sensex, MCX crude and gold, and Bitcoin, from free public data (Groww's
option chain and futures, Upstox 1-minute candles of the indices, the 10 heaviest stocks and the near MCX futures,
Yahoo for S&P 500 futures / Brent / WTI / COMEX gold / USD/INR, Binance, Deribit): the heavyweights' impulse against
the index, net dealer gamma and the zero-gamma flip (implied volatility from the option prices, Black-Scholes; dealers
assumed long calls and short puts), the basis and the futures' order-book imbalance, realised against implied
volatility, the futures' OI build-up and the 0.65-delta strikes. From 15:00 on an expiry day it uses the next
expiry's chain. Each minute one row goes to DATA_DIR/flow/<day>.jsonl, so these measures can be tested once there is
some history. The page is read from flow.html on every request (a change shows without a restart).
The answer on top (`verdict()`): five votes per asset (Nifty / Sensex: heavyweights' gap, the basis' 15-minute change,
the futures' order book +/-0.2, the futures' 15-minute OI build-up, price against the day's VWAP; crude / gold: volume
surge, OI build-up, VWAP, the premium's change, 15-minute momentum; Bitcoin: taker flow, order book, basis, OI, the
hour's VWAP); net 3+ the same way = BUY CALL / BUY PUT (BUY / SELL), held back outside the windows, with options dear
(edge under 0.70). Each one is followed on paper (`track()`: for
Nifty / Sensex out when the index reaches the booking level, goes 0.05% past the level behind, or the option is down
25%; the price for the others, 1:2; an hour at most) in DATA_DIR/flow/signals.jsonl, its record shown on the screen;
kind 'flow' events, shown in the app only while "Flow alerts" is on (`/api/settings?flow_alerts=1`).
The day plan (from 14 December 2026; `dayplan.py`, `plan_update()` / `plan_view()` / `track_plan()`): Nifty / Sensex
trades no longer follow the five votes minute by minute (they are shown as information). At 09:30 the zones are built
once from the 5 sessions before (a volume profile with NIFTYBEES volume, fresh supply / demand, yesterday, the CPR, the
first 15 minutes, the live OI walls) and four scenarios fixed: BREAK UP / DOWN and TRAP UP / DOWN; each closed minute is
fed to them, a paper trade opens when one triggers and closes at its target, its exit level or 15:15, and the
scenarios are renewed only then. After a restart the day is replayed from 09:15 (same result). The record keeps the
index's points, the option's prices and the rupees a lot. The old two-losses-and-done-for-the-day lock is gone.
The move map (from 8 December 2026; `move_map()`, Nifty / Sensex): the 4 levels above and 4 below price - yesterday's
high / low / close, the CPR and pivots R1 / S1 / R2 / S2 (the official daily candle), the first 15 minutes' high / low,
round numbers (Nifty 100s, Sensex 500s), the most call OI above and put OI below; levels within 0.03% count as one -
each with its distance and how often price touched a level that far away within the next hour from any moment
(`REACH`, from research/quant/level_map.py: 0.05% away 76%, 0.1% 55%, 0.15% 39%, 0.2% 28%, 0.3% 14%, 0.4% 7%, 0.6% 2%).
No level type held or turned price better than a random price, so the odds depend on distance only. The plan books at
the first level at least 0.15% away, exits if the first level at least 0.1% behind breaks (by 0.05%), shows how often
price alone touches each of the two within the hour, and if price goes straight through, keeps a small part for the
next level with its exit moved to the booking level (`vd['levels']`, `/api/flow` `map`).

Core calls only (from 3 December 2026; `/api/settings?core_only=1`, the app's Settings switch): each call's alerts (its
entry, book-half, exit, a skipped signal, a second-chance order, its D paper alert) carry the call's setup (`src`,
from `call_src()`); with `core_only` on, `/api/events` leaves out every call but `CORE_SRC` (BREAKOUT, MAGNET) for the
phone's notification service, while the app's own alert list asks with `all=1` and gets every call.

The option sellers' box (from 3 December 2026; the Options screen's Box button and a line over the chain): the put
wall (the most put OI at or below price) and the call wall (the most call OI at or above it, the money +/- 8 strikes),
the next walls, where price is in the box (its middle half: the sellers' theta zone), the OI at the walls (in lakh)
and its 15-minute change, a wall defended (OI +3% in 10 minutes with price at it) or breaking (price 0.08% through,
OI -3%), the PCR and its 30-minute change, the ATM straddle and its 1-hour change (chop: -5% with price in a 0.25%
range), the clock (09:45, the 14:15-14:52 square-off window). Information only, from `seller_box()` with the live
chain and today's recorded one; `research/quant/seller_box.py` tested these rules (WHAT_THE_TESTS_SHOW.md).
`/api/oi_files` lists the recorded chains (`oi_recorder`) and `/api/oi_files?f=<day>-<index>.jsonl` returns one day's,
gzipped, for research (with the key).

The indicator on the option charts (from 21 October 2026): each option chart shows the indicator's own BUY / SELL calls
on that option's candles (`option_trades()`), worked out as TradingView runs the indicator there: an option's price is
under 50,000, so the Nifty settings (yesterday's POC, no volume check, stops at most 55 points), the CPR from the
option's previous daily candle, the 3-day volume lines from its 1-minute candles with NIFTYBEES volume; the original
calls only (CPR Magnet, the 15-minute breakout, the volume lines), as `research/quant/option_flip.py` tested them. A SELL
mark on a put reads "SELL -> CE" (buy the call), on a call "SELL -> PE"; the latest call and its stop are above the chart.

Option alerts (`option_alerts()`, off until the user turns them on): once a minute the program runs the same on each
index's at-the-money and one-strike-out call and put; a new SELL on one -> "BUY CALL" / "BUY PUT" naming the
at-the-money and one-strike-out contract with their prices (a new BUY -> buy that side), and an EXIT alert when that
call's trade ends. One alert at a time for each side of an index. Their kind is `option`: `/api/events` leaves them
out until "Option alerts" is on (`/api/settings?opt_alerts=1|0`, kept in `DATA_DIR/settings.json`, so the phone's
notification service follows it without a new APK); turned on, only alerts from then on arrive. Tested on July - October
2026: they won about 4 in 10, and most of the profit came on a few big trend days (`WHAT_THE_TESTS_SHOW.md`).

## The phone app (Eden Trader)

The same program also serves the **Eden Trader** Android app (repository `CURIOUSMIND123/eden-trader`, which carries a
copy of this file in `engine/`): `/api/state` (today's calls), `/api/events` (the alerts, which the app turns into
notifications), `/api/history` (every call and whether the index went 50 Nifty / 150 Sensex points its way before the
stop; 2026 from `history-2026.json`, later days as they happen). Settings: `CPRB_DATA_DIR`, `CPRB_CHART_KEY_SHA256`.

## On a server instead of the phone (runs every day by itself)

A phone closes apps it isn't showing. On a server (for example Oracle Cloud) the program runs every trading day
without stopping: the plan at 8:45, every alert and the day's result in Telegram, and the live chart at a private
`https://.../?key=...` address you can add to the phone's home screen. It updates itself when this repository
changes. One command sets it up: see [`../deploy/README.md`](../deploy/README.md). (`python cprb_alerts.py --forever`
is the mode it runs in; its settings can come from environment variables, `CPRB_TELEGRAM_TOKEN` and the others.)

## The live chart (free)

While the program runs, open **http://127.0.0.1:8000** in Chrome on the same phone. It's a live candle chart drawn
from the same free Upstox prices: NIFTY / SENSEX buttons, 1 / 3 / 5 / 15-minute candles, the CPR as three pink lines
(orange on a narrow day), the POC (purple, Nifty only), the 3-day volume lines (teal dots), the 15-minute high / low, yesterday's high / low (yellow), the
open trade's stop loss and target, each named in words on the price scale, and every trade as a small letter: B buy, S sell, T target or half booked,
SL stop loss, BE stop at entry, X other exit. Each trade is drawn like TradingView's **long / short position tool**:
green from the entry to T1 (where half is booked), lighter green on to T3, red to the stop loss, with the prices and
points as labels (an open trade's box runs to the right, and the price scale always shows its T1 and stop). A legend
shows the bar's open / high / low / close and change, as on TradingView. Under the chart: today's trades with entry,
stop and result. In market hours the last candle and the price line move with the **live price every second**
(Groww's public data; the status line shows "● LIVE" and the time) until Upstox's 1-minute candle for that minute
arrives; the calls are worked out from the 1-minute candles only, as always (`LIVE_PRICE = False` switches the live
price off). **Fit** brings back the latest candles with the price scale fitted. On a weekend it shows the last session.
The chart library (TradingView's free open-source Lightweight Charts) is downloaded once and kept next to the
program. `CHART = False` at the top switches the chart off.

![The live chart on a phone, replaying 28 September 2026 (Sensex): the 9:30 breakout SELL, half booked, closed at 3:15 for +236 points](chart-phone.png)

## Set up once

1. **Python.** On a laptop: install Python 3 from [python.org](https://www.python.org/downloads/). On Windows,
   tick "Add Python to PATH". On an Android phone: install **Pydroid 3** from the Play Store.
2. **The file.** Save `cprb_alerts.py` in a folder, for example `Documents\cprb`.
3. **Telegram (optional, for alerts on your phone):**
   1. In Telegram, open **@BotFather**, send `/newbot`, and pick a name. It replies with a token like
      `123456789:AAH...`.
   2. Open your new bot and send it any message, for example "hi".
   3. At the top of `cprb_alerts.py`, put the token between the quotes: `TELEGRAM_TOKEN = '123456789:AAH...'`.
   4. Run `python cprb_alerts.py --telegram-chat-id` (on a phone: just press Run). It prints your chat id, a
      number. Put it in `TELEGRAM_CHAT_ID = '...'`.
   5. Run `python cprb_alerts.py --telegram-test`. A test message should arrive on your phone. (On a phone, the
      "alerts started" message when you run it is the test.)
4. **Your lots.** Change `LOTS = 5` at the top if needed. It's used only for the rupee estimates (option moves are
   estimated at half the index move). `LADDER = True` switches on the volume-line ladder.

## On a Samsung phone (no computer needed)

1. From the Play Store install **Pydroid 3** and **Telegram**. That's all: the live prices come from Upstox's free
   public data, which the program fetches by itself (no Upstox app, account or login). TradingView is optional.
2. Open the copy page on the phone, tap **Copy program**. In Pydroid 3: menu, New, paste, Save as `cprb_alerts.py`.
3. Telegram alerts: do step 3 above (BotFather, then the token in the file). In Pydroid 3, open the file and press
   the yellow Run button once: it prints your chat id. Put it in `TELEGRAM_CHAT_ID`, save, and Run again: "CPR
   Breakout alerts started" arrives in Telegram.
4. Stop Android from closing it during the day (Samsung; Android closes apps you switch away from to save battery,
   and the program and the live chart stop with it):
   - Settings > Apps > Pydroid 3 > Battery > **Unrestricted**.
   - Settings > Battery > Background usage limits: turn off **Put unused apps to sleep**, and add Pydroid 3 to
     **Never sleeping apps**. Turn **Power saving** off.
   - Recent apps: tap the Pydroid 3 icon at the top of its card > **Keep open**, and don't swipe it away.
   - Keep Pydroid 3 on screen: **split screen** or a **pop-up window** with Chrome (the chart) or Groww, phone on the
     charger from 9:10 to 3:30.
   - **If it still stops**, open `cprb_log.txt` (next to `cprb_alerts.py`; everything the program printed is saved
     there). If the log ends with an error, that is the reason (after an error such as no internet the program now
     waits 60 seconds and starts again by itself). If it just ends with no error, the phone closed Pydroid 3.
   - Another way that keeps running in the background: **Termux** (from F-Droid, not the Play Store), then
     `pkg install python`, copy `cprb_alerts.py` into it, `termux-wake-lock`, `python cprb_alerts.py`.
5. Optional, the chart: open tradingview.com in Chrome (in DeX, or on the phone with "Desktop site" ticked), Pine Editor,
   paste the indicator, Save, Add to chart. After saving it once it is also in the TradingView app under
   Indicators > My scripts. Free TradingView is 15 minutes late, but the CPR, POC and volume lines come from
   earlier days, so they are right; the live signals come from the alerts.

**Samsung DeX** turns the phone into a desktop on a monitor or TV (cable or wireless) with a keyboard and mouse.
It is not needed, but it helps: Pydroid 3, TradingView and Groww open side by side in their own windows, so the
alerts program stays on screen all day.

## Every trading day

Open a terminal in the folder (on Windows: in the folder's address bar type `cmd` and press Enter). Then run:

    python cprb_alerts.py

On a phone: open the file in Pydroid 3 and press the yellow Run button.

Then open http://127.0.0.1:8000 in Chrome for the live chart.

Start it any time before 9:15 and leave it running until 3:30. On a laptop, plug it in and stop it from sleeping.
On a phone, keep Pydroid open and the screen on. If you start late, it shows what already happened as
"[earlier today]" and alerts only new things.

To see how it works without waiting for the market, replay any past day in a few seconds:

    python cprb_alerts.py --replay 2026-10-08

On a phone, put the date in `REPLAY_DAY = '2026-10-08'` at the top and press Run (empty it again for live).
`python cprb_alerts.py --plan` prints only the next session's plan. `python cprb_alerts.py nifty` runs one index.

## Checked

`research/quant/alerts_check.py` runs it on every 2026 session, minute by minute as it runs live. It took exactly the
backtest's trades: default (original rules; Nifty: yesterday's POC, no volume check; Sensex: the volume check, no
POC filter) Nifty 93 trades, net +2,389 points, Sensex 82 trades, net +9,166; with the 30-day POC on both (all the
figures that follow) and the volume check Nifty 70 trades, +2,214, Sensex 68 trades, +8,001; original rules alone Nifty 101 trades, net +2,274, Sensex 114 trades, net +8,102 (with the
ladder +2,193 / +8,819); with sweeps Nifty 203 trades, +2,993, Sensex 223 trades, +9,279; 1:4 rules Nifty 55 trades, net +1,344, Sensex 53 trades, net +4,419;
small-stop rules Nifty 150 trades, net +842, Sensex 170 trades, net +4,708. Nothing it had already said changed later in the day. The CPR uses the exchange's official daily close
(downloaded each morning), like TradingView; the official close often differs from the last 1-minute candle.

## Limits

- An alert comes when the 1-minute candle in which something happened has closed, plus a few seconds for the data.
  CPR Magnet (9:16) and volume-line trades (at a 5-minute close) are fine with that. For a breakout, use the 9:30
  message to set a price alert in Groww.
- The data is Upstox's public candle feed. It worked without a login when this was written. If Upstox changes it,
  the script will say "data error".
- It only sends alerts. You place the orders yourself in Groww.
- The rules were adjusted on 2026 itself, so live results will very likely be lower than the backtest.
- Trades held for hours (most of them) lose option value every hour (time decay), most on expiry day, so the
  rupee estimates (half the index move) are on the high side.
