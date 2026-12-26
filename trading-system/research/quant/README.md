# Quant tests behind WHAT_THE_TESTS_SHOW.md

Run from this folder. Data lives in `../.cache/` (not committed):

1. `python ../fair_price_backtest.py` downloads `nifty_1m.json` and `sensex_1m.json` (Upstox public candles).
2. `python fetch_poi.py` downloads NSE participant-wise open interest for every trading day into `poi.json`.

| Script | Test |
|---|---|
| `build.py nifty` (and `sensex`) | One row per 5-minute decision point, 9:30 to 14:55: TCI levels, sweeps, distance from the 9:15 open, momentum, time of day, gap, and the next 15 / 30 / 60 minutes |
| `wf.py nifty` | Walk-forward machine learning (gradient boosting and logistic regression, retrained monthly on earlier months only), traded at three confidence levels |
| `sentiment.py ml` | FII / Client / Pro positioning against the next day's gap and open-to-close move, day trades that follow FII or fade retail, and the model with positioning added |
| `combo.py` | TCI liquidity sweeps combined with JJ's fair price, 144 variations, tuned on Jan 2023 to Jun 2025 and checked afterwards |
| `alt.py` | Opening-range breakout, Supertrend and EMA crossovers |

Costs: 4 Nifty points or 12 Sensex points per trade. `pip install pandas scikit-learn` first.
| `liquidity_trap_test.py` | Reference for `tradingview/liquidity_trap.pine` (5-minute, TradingView fill rules); prints its results by period |
| `high_win_search.py` | 1,820 five-minute setups: which win 80%+ in the last 90 days, and how they did before that |
| `breakout_retest_test.py` | Reference for `tradingview/breakout_retest.pine`; prints its results by period and a random-direction check |
| `breakout_search.py` | 960 breakout / pullback / reversal-candle / ride versions on Nifty and Sensex, last 90 days vs before |
| `levels15_build.py` | Rolling 15-day levels for every day: daily highs / lows, time-at-price profile peaks, consolidation boxes, merged |
| `levels15_test.py` | Reference for `tradingview/levels_15d.pine` (`--default`) and the 1,296-version search of rejection and breakout signals at those levels |
| `combine_test.py` | All four strategies together on Nifty, their correlation, and trading only without (or with) a second strategy's agreement |
| `combo4_mirror.py` | Line-by-line Python copy of `tradingview/combo4.pine`; reproduces `combine_test.py` (+7,403 points) |
| `breakout_probability_test.py` | Rebuild of "Breakout Probability (Expo)" on any candle size (e.g. `nifty 65 3`); scores its strong calls over the last 30 days |
| `breakout_probability_scalp.py` | Trades the same calls as 1:2 scalps (stop X, target 2X, whichever comes first) on any candle size (e.g. `nifty 3`); last 30 days and the 12 months before |
| `breakout_probability_peak.py` | Its highest readings on every candle since 2023 (e.g. `nifty 5`): did it ever show 90%, and did its top readings pay? Also a 50-candle-memory version that does reach 90% |
| `cpr_study.py` | CPR width and where the day opens vs the CPR: what the day did next (e.g. `nifty`); last 60 sessions, the 30 before, all since 2023 |
| `cpr_backtest.py` | 576 CPR + pivot rule versions (fade to the CPR, opening-range breakout, CPR break, R1 / S1 rejection, all-day bias), picked on the last 60 sessions |
| `cpr_walkforward.py` | Picks the best versions on Feb 2023 - Jun 2025 only and shows what they did afterwards (run `cpr_backtest.py` for both indices first) |
| `cpr_magnet_check.py` | The CPR Magnet rule in detail: narrow vs other days, random-direction baseline, drawdown, every trade in the last 90 sessions |
| `cpr_magnet_lastn.py` | CPR Magnet day by day over the last N sessions (e.g. `nifty 30`): why each day did or didn't trade, how each trade ended, points won and lost |
| `cpr_orb.py` | Open vs the CPR, the first 15-minute candle's high / low break, the 15-day point of control and value area, EMA 50: how often each idea held, then 3,888 combined breakout versions at 1:3, ride or trail (e.g. `nifty`) |
| `cpr_orb_pick.py` | Which `cpr_orb.py` versions made money on both indices, every year, and in a walk-forward split (run `cpr_orb.py` for both first) |
| `cpr_orb_lastn.py` | The chosen CPR Breakout version trade by trade over the last N sessions (e.g. `nifty 90`) |
| `cpr_orb_winrate.py` | How high the CPR Breakout's win rate can go while it still makes money: targets 0.1R-3R, trail, half booked early, seven trend filters |
| `cpr_winrate_pick.py` | Reads the `cpr_orb_winrate.py` results for both indices: versions with 70 / 80 / 90%+ wins, and which of them made money |
| `cpr_scalp_lastn.py` | The highest-win-rate version that made money on both indices, trade by trade over the last N sessions |
| `cpr_scalp.py` | Pure scalps at the CPR, pivot and 15-minute levels: 10-30 point targets, 10-40 point stops, time limits, up to 5 trades a day |
| `pa_ml.py` | Price action + levels + machine learning: about 55 candle-shape, momentum, level, CPR and volatility measurements at every 5-minute close; learns which led to +25 before -15 (or ATR-sized); scored on 2026 only (e.g. `nifty`) |
| `pa_ml_importance.py` | Which measurement groups the `pa_ml.py` model relied on in 2026 |
| `y2026.py` | 2026 only: CPR Magnet and CPR Breakout trade by trade, what the losing trades had in common (real-volume zones from NIFTYBEES, 30-day Fibonacci, trend, volatility, time), and which adjustments helped in both halves of 2026; `breakout_live()` is the adjusted indicator rule |
| `y2026_levels.py` | 2026 only: scalps taken at the volume zones and Fibonacci levels themselves |
| `y2026_daily.py` | 2026 only: the daily plan (CPR Breakout on narrow days; CPR Magnet or the breakout on other days), with and without half booking, by half-year and month |
| `y2026_losses.py` | 2026 only: every losing trade of the daily plan, and which CPR Magnet changes (stop size, time stop, gap size, open inside yesterday's range, confirmation, POC side, volatility) cut losses |
| `y2026_rupees.py` | 2026 only: the daily plan in rupees for Rs 30,000 with 2 at-the-money option lots (delta 0.5, lots 65 / 20), by month, with drawdowns |
| `btc_load.py` | Turns Binance's public 1-minute BTCUSDT futures archives (data.binance.vision) into `../.cache/btc_1m.json` (run with `python -I`) |
| `btc_2026.py` | 2026 only: the daily-plan indicator on Bitcoin (UTC day as the session, Bitcoin's own volume), and Rs 30,000 at 1x to 150x leverage |
| `btc_all.py` | 2026 only: every strategy built so far run on Bitcoin (as `btcist`: its candles in IST market hours, Binance costs), and Rs 30,000 at 1x-150x leverage |
| `btc_h1_load.py` | Binance public archives -> hourly BTCUSDT candles and funding rates, Jan 2023 - Oct 2026 (run with `python -I`) |
| `btc_trend.py` | Bitcoin strategies built for Bitcoin (Donchian breakout, EMA trend, daily volatility breakout, dip buying; 60 versions), designed on 2023-2025 and tested on 2026, with fees, funding and leverage |
| `btc_trend_basket.py` | The 4-hour trend-following versions from `btc_trend.py` traded together, 2026 and 2023-2025, 1x-150x |
| `btc_vol_lines.py` | Bitcoin volume lines (3 / 7 / 15-day POC and high-volume peaks): break a line, target the next one; designed on 2023-2025, tested on 2026 |
| `y2026_vol_lines.py` | 2026 only: the same volume-line breakouts on Nifty / Sensex with NIFTYBEES volume (e.g. `nifty`) |
| `y2026_combo.py` | 2026 only: the CPR daily plan plus 3-day volume-line trades, side by side or one trade at a time, with rupees at 2 lots (e.g. `nifty`) |
| `y2026_trades.py` | 2026 only: every trade of the indicator one by one: calls vs puts, how far winners kept going after we booked, whether losers were in profit first |
| `y2026_improve.py` | 2026 only: exit changes from that review (magnet rest to the far edge / trail / hold, breakout trail 1.5R / 2R / hold, volume-line breakeven stop and line-to-line ladder), alone and in all 64 combinations |
| `alerts_check.py` | Checks that `alerts/cprb_alerts.py` (live alerts) takes exactly the backtest's 2026 trades (original rules with the volume check, with and without sweeps and the ladder, 1:4, small-stop rules), also minute by minute as it runs live |
| `y2026_pivots.py` | 2026 only: why the indicator skipped big days (its filters switched off one by one) and 864 versions of pivot-level trades (S3-R3, BC / P / TC, with or without the volume lines), alone and added to the indicator |
| `fetch_daily.py` | Downloads the official daily high / low / close (November 2025 on) that `cpr_backtest.py` uses for the CPR and pivots; `CPR_CLOSE=last1m` uses the last 1-minute candle instead |
| `fetch_pcr.py` | Daily put-call ratio and the strikes with the most call / put open interest, from the NSE and BSE F&O bhavcopy files (Nifty and Sensex; `--all`: every day with 1-minute candles, NSE's older format before 2024) |
| `y2026_tci_pcr.py` | 2026 only: the TCI zone breakout (`tci/rules.py`) alone and added to the indicator, and the put-call ratio as a direction (does it call the next day, as a filter, as the breakout direction, as its own trade) |
| `y2026_money.py` | 2026 only: what Rs 30,000 becomes with the indicator on both indices at 2 lots, 5 lots, or 2 growing to 5, with a random-order risk check |
| `y2026_short.py` | 2026 only: the indicator with stops capped at 100 / 150 Sensex (30 / 45 Nifty) points, no trailing, out within 15 / 30 / 60 minutes, plain targets, and taking the breakout again after a stop |
| `y2026_reversal.py` | 2026 only: reversals at key levels (7-day opens / closes, highs / lows, 7-day volume profile, CPR and pivots) and entering on the pullback after the 9:30 breakout, with stops of 100-150 Sensex / 30-45 Nifty and 30-60 minute holds |
| `y2026_short_combo.py` | 2026 only: pullback entry + CPR Magnet + volume lines with small stops and 30 / 60 minute holds, together |
| `y2026_rr.py` | 2026 only: trades only when the reward is at least 3x the risk: stops 0.07-0.21% of price, targets at the first key level (if 3x away) or 3x / 4x, for the pullback, Magnet, volume lines, rejections at key levels and closes through key levels |
| `y2026_rr_combo.py` | 2026 only: the 1:3 / 1:4 setups that held up, put together, with 60 / 120 minute limits or to 3:15 |
| `y2026_smc.py` | 2026 only: liquidity sweeps, the squeeze, Smart Money Concepts (break of structure, change of character, order blocks, fair value gaps) and the low-volume areas of the last 2 days' volume profile, on their own and added to the indicator's best version |
| `y2026_sweep.py` | 2026 only: the sweep of yesterday's high / low added to the indicator: where the profit comes from, small changes to the rule, with the ladder |
| `y2026_volume.py` | 2026 only: the volume check (Dr David Paul: price and volume together = accumulation, apart = distribution) on every signal of the original rules, 18 versions |
| `y2026_pattern.py` | 2026 only: a reversal candle (shooting star, hammer, doji, engulfing) at the end of a move + break of structure + retest with the stop at the candle, alone and added to the indicator |
| `y2026_sdzones.py` | 2026 only: reversal patterns (morning / evening star, engulfing, piercing, harami, tweezer, hammer, shooting star) at 15 / 60-minute supply and demand zones, with break of structure and retest, alone and added to the indicator |
| `y2026_stopcap.py` | 2026 only: the default with every stop held to 20 / 30 / 45 Nifty (60 / 100 / 150 Sensex) points, moved in or skipped |
| `y2026_retest.py` | 2026 only: every trade of the default replayed as if we had waited for a retest of the broken level or a small pullback; trade by trade in `research/RETEST_TRADES.md` |
| `y2026_exits.py` | 2026 only: booking the profit instead of the stop at entry / trailing stop (whole trade at a target, the rest at 1-3R, to 3:15), or reversing / entering again from the stop; the whole indicator re-run with each exit |
| `fetch_options.py` | Daily Nifty / Sensex option prices (open, high, low, close, volume) from the exchanges' F&O bhavcopy, two nearest expiries, for every 2026 session |
| `y2026_options.py` | 2026 only: the indicator's trades priced as real options (Black-Scholes with the day's implied volatility from the bhavcopy, time decay, costs): at / in / out of the money, nearest or next expiry, three exits |
| `y2026_sniper.py` | 2026 only: sharper entries (stronger volume agreement, time of day, expiry day, 15-minute range width, setups) measured as options |
| `fetch_fx.py` | 1-minute gold (XAUUSD), WTI crude, EUR/USD, GBP/USD, USD/JPY candles from Dukascopy's free data feed, 15 May - 9 October 2026 |
| `y2026_markets.py` | The last 3 months: the default strategy on gold, crude and currency pairs (6 h 15 min sessions from 9:00 India / 8:00 London / 8:00 New York) vs Nifty / Sensex, in % of the price |
| `y2026_reentry.py` | 2026: small stops with one re-entry (or a flip), and reversals from our T2 / T3 levels with a very small stop |
| `lower_buy.py` | 2023-2026: the order 30 (Nifty) / 100 (Sensex) points lower than the call, same stop price: which calls fill, and what it makes |
| `user_rule.py` | 2023-2026: every losing family's entries and the daily CPR breakouts, as they are and reversed, with the user's 60 / 35 (Nifty) and 200 / 100 (Sensex) target / stop |
| `reentry.py` | 2023-2026: a second trade after a stopped call (same price, trend confirmation, pullback to the CPR edge, a zone) |
| `pivot_breaks.py` | 2023-2026: 5-minute closes through the pivot levels (S3-R3, BC / P / TC) as calls, the 2026 pick and 31 neighbours (stops, targets, filters) |
| `stop_autopsy.py` | 2023-2026, every call: what price did after a full stop (stop hunt / back to the entry / real reversal, how far beyond the stop), wider stops, averaging in, and the signs at the entry by group (with the day's and yesterday's range against usual, after the BTC test) |
| `rebuild_cache.py` | Downloads again the 1-minute Nifty / Sensex / NIFTYBEES candles and the daily candles into ../.cache (not kept in git) |
| `btc_confluence.py` | Jul-Oct 2026 (or 2024-2026 with `../.cache/btc_long`), BTCUSDT perpetual: reversals at pivots / CPR / volume levels with RSI, WaveTrend (TCI) and MACD confirmations, and breakouts with all three; stops 150-300, targets 150-600 |
| `btc_scalp.py` | Jul-Oct 2026 (or 2024-2026 with `../.cache/btc_long`), BTCUSDT perpetual: trap / liquidity-sweep / volume / order-flow / opening-range patterns with a 400-500 target and a 150 stop (`python -I btc_scalp.py ../.cache/btc_raw`, the Binance archives from data.binance.vision) |
| `btc_data.py` | BTCUSDT perpetual January 2024 - October 2026 for the BTC tests below: 1-minute candles with taker buys, open interest and trader ratios (5-minute), funding; `python -I btc_data.py --download` fetches what is missing; points scaled to a $70,000 price |
| `btc_signs.py` | 2024-2026, every 15 minutes: does anything (time, moves, ranges, volume, aggressive buying, RSI, open interest, funding, top traders) foretell a 450-point move up or down, or a 1% move either way within 4 hours? Each sign alone, all together in a model trained on 2024-2025 and tried on 2026, and orders on both sides when a big move is likely |
| `fetch_strikes.py` | The exchanges' end-of-day option OI strike by strike (Nifty NSE, Sensex BSE; the two nearest expiries) into ../.cache/strikes_<index>.json, from 20 August 2026 or `--from` a day; also fills pcr_<index>.json for those days |
| `seller_box.py` | The option-seller box (2 December 2026): sweeps of the put / call OI walls and the 30-minute low / high from 09:45, targets at the far wall, out by 14:52; the no-trade middle of the box; with the live chain the server recorded (OI / PCR checks, chop kill-switch, wall defended / breaking, the ATM option's real price); the 14:15 short-covering clock; index vs Smallcap 100 breadth; the app's own calls by these rules; a replay of the last recorded day (`python seller_box.py sensex [day]`) |
| `real_money.py` | 2023-2026: today's volume profile (does price hold at the POC / high-volume nodes?), estimated cumulative delta divergence (NIFTYBEES), the top-5 heavyweights moving together on rising turnover, the speed of a swept low's reclaim; and the calls split by each. Heavyweight 1-minute candles in ../.cache/heavy_<name>_1m.json |
| `checklist.py` | 2023-2026: the 4-signal entry checklist (sweep + reclaim within 10 minutes, order flow on the reclaim, heavyweights / Midcap / Smallcap, 150+ points of room), each step and all together, one attempt per level, Rs 7,000 fixed risk; a replay of 3 December 2026 (../.cache/today_2026-12-03.json) |
| `gex_test.py` | 21 Oct - 8 Dec 2026 (the recorded option chains): dealer gamma (GEX) and the zero-gamma flip as the Flow screen works them out, every 15 minutes, against the next hour's range, distance and continuation |
| `level_map.py` | 2023 - 8 Dec 2026 (Nifty, Sensex): the first touch of every level type the app draws (CPR, pivots, yesterday's high / low / close, volume lines, the first 15 minutes, round numbers, last week, OI walls) from 09:30 - rejected 0.15% or broken 0.15% first - against 5 random prices a day; after a break, how far it ran and how often it reached the next level, by distance |
| `deep_model.py` | 2023 - 2 Dec 2026, every minute 09:30-14:30: about 150 measurements (the index, the other index, midcap / smallcap, five heavyweights with volume, NiftyBees, the evening OI walls and PCR, levels, expiry, time, the previous days); gradient-boosted trees (setting chosen on 2024), extra trees and a neural network, relearned every month from earlier months only; +0.20% or -0.20% first within the hour, and how far price travels in the hour; scored on unseen months 2024-2026 |
| `deep_calls.py` | The app's recorded calls split by the `deep_model.py` readings at the call's minute (its lean, the travel it expected) |
| `expiry_pin.py` | Expiry days January 2025 - 2 Dec 2026 (the evening-before OI): does price move toward max pain / the most-OI strike from 11:00-14:00 to the close, against the day before and random strikes |
| `option_value.py` | The recorded chains (21 Oct - 7 Dec 2026): implied against real volatility, the at-the-money straddle and the 0.65-delta options 15 / 30 / 60 minutes later at their recorded prices |
| `seller_test.py` | Expiries January 2025 - 2 Dec 2026: the short straddle and iron flies sold at the close one / two evenings before expiry (end-of-day bhavcopy prices), settled at expiry |
| `brain_test.py`, `brain_detail.py` | January 2022 - 22 December 2026: one held bias (price beyond its normal distance from the open; kept until the day's average, the open or the turn), 90 versions, chosen on 2022-2024 and checked on 2025-2026; then by year and side, dearer costs, a coin for the side |
| `brain_check.py` | The live code (`alerts/brain.py`) on history: Nifty / Sensex 2022-2026, Bitcoin 2018-2026, crude and gold from December 2024 |
| `brain_fakeouts.py` | Every call of the live brain split by 16 things visible at the entry (volume of the five big stocks, the opening minute, gap, VIX, FII and retail positions ...): what separates fakeouts from real pushes |
| `brain_trades.py` | Every trade of the live rule since 1 October 2026, for the Flow screen's trade list (writes `alerts/flow-tested.json`) |
| `after_tp.py` | What to do once the TP is reached, on all five markets: SL at the entry, keep a share of the best profit, follow behind the price, leave when the data turns, book |
| `one_trade_index.py` | Nifty / Sensex 2022-2026: one trade at a time with an SL and a TP at 1-3 times its distance; at the TP keep riding, SL to the entry, trail or book |
| `one_trade.py` | The same for Bitcoin 2018-2026, crude and gold from December 2024, on 1-, 2- and 4-hour candles: range breaks and averages |
| `brain_swing.py` | Held calls round the clock for Bitcoin, crude and gold: range breaks and averages on 1-hour, 4-hour and daily candles, and three averages voting |
| `big_moves.py` | What comes before the biggest tenth of days: Sensex from 1997, Nifty from 2007, crude and gold from 2000, Bitcoin from 2014, and FII / retail positions from 2021 |
| `overnight.py` | Overnight against the day session, by the kind of day before; what the recorded options did overnight |
| `big_moves_data.py` | Downloads the long histories these read (../.cache/long) |
| `zone_reversals.py` | 8 Jan 2025 - 2 Dec 2026: the day-plan zones' first touches - reversed or broke, how far price went after - against the same zones moved to random prices |
| `dayplan_test.py` | 8 Jan 2025 - 2 Dec 2026: the day plan (`dayplan.py`: zones from 5 days of volume, supply / demand, levels and OI walls; break and trap scenarios fixed at 09:30) minute by minute, the 0.65-delta option after costs |
| `flow_replay.py` | The Flow screen's signals replayed minute by minute through one day (Upstox intraday candles: today only; the recorded option chains for the strike and its price), sized for a Rs 50,000 account; the futures' order book is not recorded, so 3 of the other 4 votes must agree |
| `btc_stop_autopsy.py` | 2024-2026: the London / New York breakouts and the sweeps of yesterday's high / low and the Asia range, against random entries: what price did after the stop, wider stops, averaging, a pullback entry, stop and reverse, the same trade again, the signs at the entry |
| `liquidity_zones.py` | After 12:00, a break of the morning high / low that runs to the next liquidity zone (yesterday's high / low, earlier highs / lows, pivots, CPR, volume lines, POC, round numbers): how often it reverses there, by kind of zone, and the trades |
| `noon_range.py` | The 9:15-12:00 high / low and the afternoon: how often price pokes beyond it, comes back, reaches the middle / the other side, how many points; the sweep-fade trade (2026, and 2023-2025 as a check) |
| `crude_2026.py` | 2026: the indicator on MCX crude oil (rebuilt from Dukascopy WTI 1-minute candles x USD/INR): as TradingView runs it, with crude's own volume, and on the US-hours session |
| `delta_test.py` | 29 Jul - 22 Oct 2026: the near Nifty future's estimated order-flow delta (from 1-minute candles): delta signals on their own, and the calls split by the delta before them |
| `oi_test.py` | 2023-2026: option OI from the evening before (PCR, call / put OI walls): as a filter on the calls, room to the wall, wall breaks and wall fades as calls (the Sensex fade is the OI WALL call), PCR and the day's direction |
| `extras_check.py` | the alert program's OPEN HIGH LOW / GAP FILL / SECOND CHANCE / OI WALL calls, minute by minute, against their tests |
| `classic_setups.py` | 2023-2026: Camarilla reversals / breakouts, gap fill, open = high / low, RSI-2, Bollinger reversals, VWAP pullbacks (37 versions) |
| `missed_moves.py` | 2023-2026: the big days (0.8%+ open to close), what the calls did on them, and add-ons to catch them (late / conflict-day breakouts, entering when the day turns falling / rising) |
| `option_flip.py` | Jul-Oct 2026: the indicator on the call and the put charts; a SELL on one -> buy the other (real 1-minute option candles of contracts still trading, and the nearest weekly rebuilt from the index: `python option_flip.py nifty synthetic`) |
| `reversal_odds.py` | 2023-2026: on a falling / rising day (below / above both the open and the CPR), how often price reversed 60 / 200 points before 35 / 100 more, by sign and time; the calls with / against the trend |
| `cpr_plus.py` | 2023-2026: the CPR breakout filters that made money every year, together as the CPR BREAK calls (alerts and indicator); entry at the touch / the candle's close; with the current calls; the alert program's own CPR BREAK calls checked against it |
| `cpr_confluence.py` | 2023-2026: daily CPR breakouts with 14 other indicators (alone and in pairs), the user's 60 / 35 and 200 / 100 rule |
| `reverse_losers.py` | 2023-2026: every losing version (354 per index) taken the other way, costs paid again |
| `weekly_cpr.py` | 2023-2026: the weekly CPR as a filter on the calls, reversals at weekly levels (and with daily confluence) after 10:00, weekly CPR breaks |
| `mae_study.py` | 2023-2026: how far price came back against each call before T1 (by setup, time, range width, year); a capped stop; entering on the pullback |
| `t2_full.py` | 2023-2026: the same calls booked in full at T2 with the stop at half of T2, no half booking, no trailing |
| `btc_10x_week.py` | Bitcoin, Rs 5,000 at 50x, all in: how often it reached Rs 50,000 within a week (Oct 2025 - Oct 2026) |
| `pullback.py` | 2023-2026: entering the calls on the pullback (retest, sweep and reclaim, fair value gap) instead of at the breakout; reversals at key levels with a rejection candle and volume |
| `tighter_stop.py` | 2023-2026: the same calls with the first stop at 0.75 / 0.6 / 0.5 of the setup's distance |
| `highwin.py` / `highwin2.py` | 2023-2026: looking for 70%+ won with small fixed targets and limited stops (1,140 versions; then ~4,300 combinations of simple conditions), chosen on 2023-2025 |
| `aplus_setup.py` | 2023-2026: the 'A+ entry setup' (liquidity sweep -> change of character -> fair value gap retrace), both directions, 192 versions, alone and with our calls |
| `levels_style.py` | 2023-2026: the calls year by year; small stops (last 2-3 one- / five-minute candles) with every exit; reversals at key levels with a very small stop (144 versions, chosen on 2023-2025); how often price goes P <-> R1 / S1 |
| `target_probs.py` | 2023-2026: how often the calls reached T1 (book half) / T2 / T3; writes `alerts/target-probs.json` (the chances the app shows) |
| `y2026_t123.py` | 2026: the same calls with T1 / T2 / T3 at the next price levels (a third at each) and smaller or sweep-safe stops, against book half / entry / trail |
| `y2026_apphistory.py` | The Eden Trader app's history: every 2026 call with its result and whether the index went 50 Nifty / 150 Sensex points its way before the stop (`alerts/history-2026.json`) |
| `y2026_r1s1.py` | Gap up to R1 -> SELL, gap down to S1 -> BUY: at the touch or after a 5-minute rejection, 24 versions; `years` checks 2023-2026 year by year |
| `y2026_doji15.py` | The last 90 sessions: gap up above the pivot (and gap down below it) with a doji / green / red first 15-minute candle: which side broke first, how far it ran, the day, the next pivot level, trading the break |
| `y2026_cpropen.py` | The last 60 sessions (and the 60 before): opens above / below the CPR, the first 1- / 5-minute candle, the day, the next pivot (R1 / S1...) or the CPR first, and simple opening scalps |
| `y2026_scalp.py` | 2026: pure scalping, several trades a day: VWAP / EMA pullbacks, break and retest of key levels, momentum bursts, with stop-order entries, small stops, quick exits; 9,216 versions per index |
| `y2026_expiry.py` | 2026: only expiry days and the day before (and every day), 1 strike in the money / at the money / 1 / 2 strikes out of the money, nearest expiry or next week's on expiry day, as many lots as Rs 30,000 buys; last 30 days and the year; biggest win / loss |
| `y2026_capital.py` | 2026: one account for both indices (Rs 30,000, all of it in each trade): the trades missed while the other index's trade is open, and the cost; Sensex first / Nifty first on same-minute signals |
| `y2026_pocdays.py` | 2026: the volume POC filter from the last 30 / 15 / 7 / 3 / 2 / 1 sessions or none, with and without the volume check, Jan-Jun vs Jul-Oct |
| `y2026_report.py` | 2026 only: the full report of what the indicator / alerts trade now (default, original without sweeps, 1:4, small stops): trades, points, setups, exits, months, rupees, and what Rs 30,000 becomes |
