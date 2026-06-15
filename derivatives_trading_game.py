import streamlit as st
import pandas as pd
import numpy as np
import plotly.graph_objects as go
import random
import time
from scipy.stats import norm

st.set_page_config(
    page_title="Dalal Street Derivatives — Trading Game",
    page_icon="🎯",
    layout="wide"
)

# ─── BSM Helper ──────────────────────────────────────────
def bsm(S, K, T, r, sigma, opt="call"):
    if T <= 0 or sigma <= 0:
        return max(S-K,0) if opt=="call" else max(K-S,0)
    d1 = (np.log(S/K)+(r+0.5*sigma**2)*T)/(sigma*np.sqrt(T))
    d2 = d1 - sigma*np.sqrt(T)
    if opt == "call":
        return S*norm.cdf(d1) - K*np.exp(-r*T)*norm.cdf(d2)
    else:
        return K*np.exp(-r*T)*norm.cdf(-d2) - S*norm.cdf(-d1)

# ─── Styling ─────────────────────────────────────────────
st.markdown("""
<style>
.trading-hero{
  background:linear-gradient(135deg,#0D1B3E 0%,#174EA6 50%,#02B4AC 100%);
  padding:24px;border-radius:14px;margin-bottom:16px;color:white;text-align:center;
}
.ticker-red{color:#FF4444;font-weight:bold;font-size:18px;}
.ticker-green{color:#00FF88;font-weight:bold;font-size:18px;}
.pnl-card{padding:12px;border-radius:10px;text-align:center;margin:4px;}
.badge-gold{background:#F5A623;color:#0D1B3E;padding:4px 14px;
  border-radius:20px;font-weight:bold;font-size:13px;}
.alert-box{background:#FF4444;color:white;padding:10px;
  border-radius:8px;font-weight:bold;text-align:center;}
</style>
""", unsafe_allow_html=True)

# ─── Session State Init ──────────────────────────────────
def init_game():
    np.random.seed(int(time.time()) % 10000)
    nifty_start = 22000
    # Generate realistic Nifty path for 20 rounds
    returns = np.random.normal(0, 0.012, 20)
    path = [nifty_start]
    for r in returns:
        path.append(round(path[-1] * (1 + r), 2))
    
    return {
        # Game state
        "round": 0,
        "max_rounds": 20,
        "nifty_path": path,
        "revealed_rounds": 0,
        "game_over": False,
        "game_started": False,
        
        # Player state
        "cash": 1_000_000,        # ₹10 Lakh starting cash
        "portfolio": {},           # symbol -> {type, qty, entry_price, strike, expiry_round}
        "trade_history": [],
        "pnl_history": [0],
        "round_pnl": [],
        
        # Leaderboard
        "players": {},
        "current_player": "Player 1",
        
        # Market state
        "vix": 18.0,
        "mibor": 6.80,
        "events": [],
        "event_triggered": False,
        
        # Stats
        "total_trades": 0,
        "winning_trades": 0,
        "round_news": [],
    }

if "tg" not in st.session_state:
    st.session_state.tg = init_game()

g = st.session_state.tg

# ─── Market Events ───────────────────────────────────────
MARKET_EVENTS = [
    {"round": 4,  "headline": "🚨 RBI surprises with 25bps RATE HIKE!", "impact": -0.025, "vix_change": +5},
    {"round": 7,  "headline": "📈 STRONG Q2 GDP DATA — Economy beats estimates!", "impact": +0.020, "vix_change": -3},
    {"round": 10, "headline": "⚠️ US FED turns HAWKISH — Global risk-off!", "impact": -0.035, "vix_change": +8},
    {"round": 13, "headline": "🏆 Nifty companies post STELLAR EARNINGS!", "impact": +0.028, "vix_change": -4},
    {"round": 16, "headline": "💥 GEOPOLITICAL TENSION — Oil spikes 15%!", "impact": -0.022, "vix_change": +6},
    {"round": 18, "headline": "🌟 FOREIGN INFLOWS surge — FPIs buy ₹12,000Cr!", "impact": +0.018, "vix_change": -2},
]

def get_current_event(round_num):
    for ev in MARKET_EVENTS:
        if ev["round"] == round_num:
            return ev
    return None

def current_nifty():
    idx = min(g["round"], len(g["nifty_path"])-1)
    return g["nifty_path"][idx]

def prev_nifty():
    idx = max(min(g["round"]-1, len(g["nifty_path"])-1), 0)
    return g["nifty_path"][idx]

def nifty_change():
    if g["round"] == 0: return 0
    return current_nifty() - prev_nifty()

def portfolio_value():
    nifty = current_nifty()
    total = 0
    for sym, pos in g["portfolio"].items():
        if pos["type"] == "futures_long":
            pnl = (nifty - pos["entry_price"]) * pos["qty"] * 25
            total += pnl
        elif pos["type"] == "futures_short":
            pnl = (pos["entry_price"] - nifty) * pos["qty"] * 25
            total += pnl
        elif pos["type"] == "call_long":
            T_remaining = max((pos["expiry_round"] - g["round"]) / 252, 0.001)
            curr_price = bsm(nifty, pos["strike"], T_remaining, 0.068, g["vix"]/100, "call")
            pnl = (curr_price - pos["entry_price"]) * pos["qty"] * 25
            total += pnl
        elif pos["type"] == "put_long":
            T_remaining = max((pos["expiry_round"] - g["round"]) / 252, 0.001)
            curr_price = bsm(nifty, pos["strike"], T_remaining, 0.068, g["vix"]/100, "put")
            pnl = (curr_price - pos["entry_price"]) * pos["qty"] * 25
            total += pnl
        elif pos["type"] == "call_short":
            T_remaining = max((pos["expiry_round"] - g["round"]) / 252, 0.001)
            curr_price = bsm(nifty, pos["strike"], T_remaining, 0.068, g["vix"]/100, "call")
            pnl = (pos["entry_price"] - curr_price) * pos["qty"] * 25
            total += pnl
        elif pos["type"] == "put_short":
            T_remaining = max((pos["expiry_round"] - g["round"]) / 252, 0.001)
            curr_price = bsm(nifty, pos["strike"], T_remaining, 0.068, g["vix"]/100, "put")
            pnl = (pos["entry_price"] - curr_price) * pos["qty"] * 25
            total += pnl
    return total

def total_equity():
    return g["cash"] + portfolio_value()

# ─── Header ──────────────────────────────────────────────
nifty = current_nifty()
chg = nifty_change()
chg_pct = chg/prev_nifty()*100 if g["round"]>0 else 0
equity = total_equity()
pnl_total = equity - 1_000_000

st.markdown(f"""
<div class="trading-hero">
  <h1>🎯 Dalal Street Derivatives Trading Game</h1>
  <p style="font-size:15px;">MBA Finance — Introduction to Financial Derivatives</p>
  <span class="badge-gold">Round {g['round']}/{g['max_rounds']} | 
  Player: {g['current_player']} | 
  Equity: ₹{equity/1e5:.2f}L | 
  P&L: {'▲' if pnl_total>=0 else '▼'} ₹{abs(pnl_total)/1e5:.2f}L</span>
</div>
""", unsafe_allow_html=True)

# ─── Live Ticker ─────────────────────────────────────────
col1, col2, col3, col4, col5, col6 = st.columns(6)
col1.metric("Nifty 50", f"{nifty:,.2f}", f"{chg:+.2f} ({chg_pct:+.2f}%)")
col2.metric("India VIX", f"{g['vix']:.1f}", delta="Fear Index")
col3.metric("MIBOR", f"{g['mibor']:.2f}%")
col4.metric("Cash Balance", f"₹{g['cash']/1e5:.2f}L")
col5.metric("Portfolio P&L", f"₹{portfolio_value()/1e5:.2f}L",
            delta="unrealised")
col6.metric("Total Equity", f"₹{equity/1e5:.2f}L",
            delta=f"{'▲' if pnl_total>=0 else '▼'} ₹{abs(pnl_total)/1e5:.2f}L")

# ─── Sidebar ─────────────────────────────────────────────
st.sidebar.title("🎮 Game Controls")
g["current_player"] = st.sidebar.text_input("Your Name / Team", value=g["current_player"])

if not g["game_started"]:
    if st.sidebar.button("🚀 START TRADING!", use_container_width=True):
        g["game_started"] = True
        g["round"] = 1
        st.rerun()

if g["game_started"] and not g["game_over"]:
    if st.sidebar.button("⏩ NEXT ROUND", use_container_width=True, type="primary"):
        g["round"] = min(g["round"]+1, g["max_rounds"])
        ev = get_current_event(g["round"])
        if ev:
            g["event_triggered"] = True
            # Apply event impact
            impact = ev["impact"]
            g["nifty_path"][g["round"]:] = [
                round(g["nifty_path"][max(g["round"]-1,0)] * (1+impact) * (1+r), 2)
                for r in np.random.normal(0, 0.010, len(g["nifty_path"])-g["round"])
            ] if g["round"] < len(g["nifty_path"]) else []
            g["vix"] = max(min(g["vix"] + ev["vix_change"], 45), 8)
            g["round_news"].append(f"Round {g['round']}: {ev['headline']}")
        else:
            g["event_triggered"] = False
        # Track equity
        g["pnl_history"].append(portfolio_value())
        if g["round"] >= g["max_rounds"]:
            g["game_over"] = True
        st.rerun()

if st.sidebar.button("🔄 New Game", use_container_width=True):
    for k in list(st.session_state.keys()):
        del st.session_state[k]
    st.rerun()

st.sidebar.divider()
st.sidebar.markdown("**📰 News Feed**")
if g["round_news"]:
    for news in g["round_news"][-5:]:
        st.sidebar.warning(news)
else:
    st.sidebar.info("No major events yet...")

st.sidebar.divider()
st.sidebar.markdown("**📘 Quick Reference**")
st.sidebar.info("""
**Nifty Lot = 25 units**

**Futures:**
Long = profit if Nifty ↑
Short = profit if Nifty ↓

**Call Option:**
Profit if Nifty > Strike + Premium

**Put Option:**
Profit if Nifty < Strike - Premium

**VIX > 20** = High fear
Higher VIX = Higher premiums
""")

# ─── Main Area ───────────────────────────────────────────
if not g["game_started"]:
    # Welcome Screen
    st.markdown("---")
    col1, col2 = st.columns([3, 2])
    with col1:
        st.markdown("""
## 🎯 Welcome to Dalal Street Derivatives!

### What is this game?
You are a **derivatives trader** on India's NSE. You start with **₹10 Lakh capital**.
Trade **Nifty 50 Futures and Options** over **20 rounds** (each round = 1 trading day).

### What you can trade:
| Instrument | How to Profit | Risk |
|---|---|---|
| **Long Nifty Futures** | Nifty goes UP | Unlimited loss if falls |
| **Short Nifty Futures** | Nifty goes DOWN | Unlimited loss if rises |
| **Buy Call Option** | Nifty rises above strike | Max loss = premium paid |
| **Buy Put Option** | Nifty falls below strike | Max loss = premium paid |
| **Sell Call Option** | Nifty stays below strike | Unlimited loss! |
| **Sell Put Option** | Nifty stays above strike | Large loss if crashes |

### How to Win:
- **Highest equity at end of Round 20 = WINNER** 🏆
- Use news events to your advantage
- Manage risk — don't blow up your account!

### Learning Objectives:
After this game, you will FEEL why derivatives are powerful and risky — before learning the theory.
        """)
    with col2:
        st.markdown("### 🎓 Game Parameters")
        st.info(f"""
**Starting Capital:** ₹10,00,000

**Nifty Spot:** {nifty:,.0f}

**Lot Size:** 25 units

**Total Rounds:** 20

**India VIX:** {g['vix']:.1f}%

**MIBOR:** {g['mibor']:.2f}%

**6 Major News Events** will hit the market — are you positioned right?
""")
        st.markdown("### 🏆 Prize for Winner")
        st.success("""
**Highest Equity Wins!**

In a class setting:
- 🥇 Gold — Highest P&L
- 🥈 Silver — Best Risk-Adjusted
- 🎖️ Best Hedge — Biggest loss avoided using options
- 🎖️ Best Call — Single best trade
""")

elif g["game_over"]:
    # Game Over Screen
    st.balloons()
    st.markdown("---")
    final_pnl = equity - 1_000_000
    pnl_pct = final_pnl/1_000_000*100

    if pnl_pct > 20:
        grade, msg = "🏆 MASTER TRADER", "Exceptional returns! You understood derivatives perfectly."
    elif pnl_pct > 5:
        grade, msg = "🥇 EXPERT TRADER", "Strong performance. Good use of market signals."
    elif pnl_pct > -5:
        grade, msg = "🥈 COMPETENT TRADER", "Managed risk well. Small gains or breakeven."
    elif pnl_pct > -20:
        grade, msg = "🥉 LEARNING TRADER", "Some losses but survived. Good learning experience."
    else:
        grade, msg = "💀 BLOWN UP!", "Major losses — classic derivatives mistake. Time to learn why!"

    st.markdown(f"""
<div style="background:linear-gradient(135deg,#0D1B3E,#02B4AC);
padding:30px;border-radius:16px;text-align:center;color:white;">
<h1>{grade}</h1>
<h2>{g['current_player']}</h2>
<h1 style="color:#F5A623;font-size:56px;">₹{equity/1e5:.2f}L</h1>
<p style="font-size:18px;">Final Equity | P&L: {'▲' if final_pnl>=0 else '▼'} ₹{abs(final_pnl)/1e5:.2f}L ({pnl_pct:+.1f}%)</p>
<p style="color:#B5FFFF;">{msg}</p>
</div>
""", unsafe_allow_html=True)

    st.markdown("---")
    st.subheader("📈 Your P&L Journey")
    if len(g["pnl_history"]) > 1:
        fig = go.Figure()
        fig.add_trace(go.Scatter(
            x=list(range(len(g["pnl_history"]))),
            y=[p/1e5 for p in g["pnl_history"]],
            fill='tozeroy',
            mode='lines+markers',
            line=dict(color='#02B4AC', width=2),
            fillcolor='rgba(2,180,172,0.2)'
        ))
        fig.add_hline(y=0, line_color='white', line_dash='dash')
        for ev in MARKET_EVENTS:
            if ev["round"] <= g["max_rounds"]:
                fig.add_vline(x=ev["round"], line_dash='dot', line_color='orange',
                              annotation_text="📰", annotation_position="top")
        fig.update_layout(
            title="Portfolio P&L Over 20 Rounds (₹ Lakhs)",
            xaxis_title="Round", yaxis_title="P&L (₹L)",
            paper_bgcolor='rgba(0,0,0,0)', plot_bgcolor='rgba(0,0,0,0)',
            font=dict(color='white')
        )
        st.plotly_chart(fig, use_container_width=True)

    # Trade history
    if g["trade_history"]:
        st.subheader("📋 Your Trade History")
        df_trades = pd.DataFrame(g["trade_history"])
        st.dataframe(df_trades, use_container_width=True)

    # Debrief
    st.subheader("🎓 Debrief — What Did You Learn?")
    col1, col2 = st.columns(2)
    with col1:
        st.info("""
**Key Lessons from the Game:**

1. **Futures = Linear risk** — Unlimited gain AND loss
2. **Options = Asymmetric** — Limited loss, unlimited gain (for buyer)
3. **VIX = Fear** — High VIX = expensive premiums; sell options when VIX is high
4. **News moves markets** — Being positioned BEFORE a news event is the key edge
5. **Risk management > Return chasing** — Blowing up eliminates you from the game
6. **Options as insurance** — Buying puts protects against crash (protective put!)
""")
    with col2:
        st.success(f"""
**Your Statistics:**
- Total Rounds Played: {g['round']}
- Total Trades Made: {g['total_trades']}
- Winning Trades: {g['winning_trades']}
- Win Rate: {g['winning_trades']/max(g['total_trades'],1)*100:.1f}%
- News Events Survived: {min(g['round']//4, 6)}
- Starting Capital: ₹10.00L
- Ending Equity: ₹{equity/1e5:.2f}L
- Return: {pnl_pct:+.1f}%
""")

else:
    # ─── ACTIVE TRADING ──────────────────────────────────
    
    # Event alert
    ev = get_current_event(g["round"])
    if ev and g["event_triggered"]:
        impact_color = "#FF4444" if ev["impact"] < 0 else "#00CC66"
        st.markdown(f"""
<div style="background:{impact_color};color:white;padding:14px;border-radius:10px;
text-align:center;font-size:18px;font-weight:bold;margin-bottom:12px;">
📰 MARKET NEWS — Round {g['round']}: {ev['headline']}
</div>
""", unsafe_allow_html=True)

    # Nifty Chart
    tab1, tab2, tab3, tab4 = st.tabs(["📈 Market & Trade", "📊 Option Chain", "💼 Portfolio", "📚 Learn As You Play"])

    with tab1:
        col1, col2 = st.columns([3, 2])
        with col1:
            # Price chart
            rounds_so_far = list(range(g["round"]+1))
            prices_so_far = g["nifty_path"][:g["round"]+1]
            colors_bar = ['#00CC66' if prices_so_far[i] >= prices_so_far[i-1] else '#FF4444'
                          for i in range(1, len(prices_so_far))]
            colors_bar = ['#174EA6'] + colors_bar

            fig = go.Figure()
            fig.add_trace(go.Scatter(
                x=rounds_so_far, y=prices_so_far,
                mode='lines+markers',
                line=dict(color='#02B4AC', width=2),
                marker=dict(size=5, color=colors_bar),
                name='Nifty 50'
            ))
            # Add position entry lines
            for sym, pos in g["portfolio"].items():
                if "entry_round" in pos:
                    col_p = '#00FF88' if 'long' in pos["type"] else '#FF4444'
                    fig.add_hline(y=pos.get("entry_price",0), line_dash='dot',
                                  line_color=col_p, opacity=0.5,
                                  annotation_text=f"{sym}: {pos['type']}")

            fig.add_vline(x=g["round"], line_dash='dash', line_color='gold', opacity=0.5)
            fig.update_layout(
                title=f"Nifty 50 — Round {g['round']}/{g['max_rounds']}",
                xaxis_title="Round", yaxis_title="Nifty Level",
                height=320, margin=dict(t=40,b=30)
            )
            st.plotly_chart(fig, use_container_width=True)

        with col2:
            st.markdown("### 🛒 Place a Trade")
            instrument = st.selectbox("Instrument", [
                "Nifty Futures — Long (Bullish)",
                "Nifty Futures — Short (Bearish)",
                "Buy Call Option (Limited Risk, Bullish)",
                "Buy Put Option (Limited Risk, Bearish)",
                "Sell Call Option (Collect Premium, Neutral/Bearish)",
                "Sell Put Option (Collect Premium, Neutral/Bullish)",
            ])

            qty = st.number_input("Lots (1 lot = 25 units)", min_value=1, max_value=20, value=1)

            if "Option" in instrument:
                T_remaining = max((g["max_rounds"] - g["round"]) / 252, 0.01)
                atm_call = bsm(nifty, nifty, T_remaining, 0.068, g["vix"]/100, "call")
                atm_put = bsm(nifty, nifty, T_remaining, 0.068, g["vix"]/100, "put")

                strike_options = [round(nifty/100)*100 + i*100 for i in range(-3, 4)]
                strike = st.select_slider("Strike Price", options=strike_options,
                                           value=round(nifty/100)*100)

                T_r = max((g["max_rounds"] - g["round"]) / 252, 0.01)
                if "Call" in instrument:
                    option_premium = bsm(nifty, strike, T_r, 0.068, g["vix"]/100, "call")
                else:
                    option_premium = bsm(nifty, strike, T_r, 0.068, g["vix"]/100, "put")

                total_premium = option_premium * qty * 25
                st.info(f"**Premium: ₹{option_premium:.2f}/unit | Total: ₹{total_premium:,.0f}**")
                moneyness = "ATM" if abs(strike-nifty)<100 else ("ITM" if (strike<nifty and "Call" in instrument) or (strike>nifty and "Put" in instrument) else "OTM")
                st.caption(f"Moneyness: {moneyness} | T: {T_r:.3f}yr | σ: {g['vix']:.1f}%")
            else:
                margin_req = nifty * qty * 25 * 0.09
                st.info(f"**Margin Required: ₹{margin_req:,.0f}**")

            if st.button("✅ EXECUTE TRADE", use_container_width=True, type="primary"):
                trade_id = f"T{g['total_trades']+1}"

                if "Futures — Long" in instrument:
                    cost = nifty * qty * 25 * 0.09  # margin
                    if g["cash"] >= cost:
                        g["portfolio"][trade_id] = {
                            "type": "futures_long", "qty": qty,
                            "entry_price": nifty, "entry_round": g["round"],
                            "cost": cost
                        }
                        g["cash"] -= cost
                        g["total_trades"] += 1
                        g["trade_history"].append({
                            "Trade": trade_id, "Round": g["round"],
                            "Type": "Long Futures", "Strike/Entry": nifty,
                            "Qty": qty, "Cost": round(cost,0)
                        })
                        st.success(f"✅ Long {qty} lot(s) Nifty Futures @ {nifty:.2f}")
                    else:
                        st.error("❌ Insufficient cash for margin!")

                elif "Futures — Short" in instrument:
                    cost = nifty * qty * 25 * 0.09
                    if g["cash"] >= cost:
                        g["portfolio"][trade_id] = {
                            "type": "futures_short", "qty": qty,
                            "entry_price": nifty, "entry_round": g["round"],
                            "cost": cost
                        }
                        g["cash"] -= cost
                        g["total_trades"] += 1
                        g["trade_history"].append({
                            "Trade": trade_id, "Round": g["round"],
                            "Type": "Short Futures", "Strike/Entry": nifty,
                            "Qty": qty, "Cost": round(cost,0)
                        })
                        st.success(f"✅ Short {qty} lot(s) Nifty Futures @ {nifty:.2f}")
                    else:
                        st.error("❌ Insufficient cash for margin!")

                elif "Buy Call" in instrument:
                    cost = option_premium * qty * 25
                    if g["cash"] >= cost:
                        g["portfolio"][trade_id] = {
                            "type": "call_long", "qty": qty, "strike": strike,
                            "entry_price": option_premium,
                            "entry_round": g["round"],
                            "expiry_round": g["max_rounds"],
                            "cost": cost
                        }
                        g["cash"] -= cost
                        g["total_trades"] += 1
                        g["trade_history"].append({
                            "Trade": trade_id, "Round": g["round"],
                            "Type": f"Long Call K={strike}", "Strike/Entry": option_premium,
                            "Qty": qty, "Cost": round(cost,0)
                        })
                        st.success(f"✅ Bought {qty} lot(s) {strike}CE @ ₹{option_premium:.2f}")
                    else:
                        st.error("❌ Insufficient cash!")

                elif "Buy Put" in instrument:
                    cost = option_premium * qty * 25
                    if g["cash"] >= cost:
                        g["portfolio"][trade_id] = {
                            "type": "put_long", "qty": qty, "strike": strike,
                            "entry_price": option_premium,
                            "entry_round": g["round"],
                            "expiry_round": g["max_rounds"],
                            "cost": cost
                        }
                        g["cash"] -= cost
                        g["total_trades"] += 1
                        g["trade_history"].append({
                            "Trade": trade_id, "Round": g["round"],
                            "Type": f"Long Put K={strike}", "Strike/Entry": option_premium,
                            "Qty": qty, "Cost": round(cost,0)
                        })
                        st.success(f"✅ Bought {qty} lot(s) {strike}PE @ ₹{option_premium:.2f}")
                    else:
                        st.error("❌ Insufficient cash!")

                elif "Sell Call" in instrument:
                    premium_recv = option_premium * qty * 25
                    margin_c = nifty * qty * 25 * 0.09
                    if g["cash"] >= margin_c:
                        g["portfolio"][trade_id] = {
                            "type": "call_short", "qty": qty, "strike": strike,
                            "entry_price": option_premium,
                            "entry_round": g["round"],
                            "expiry_round": g["max_rounds"],
                            "cost": -premium_recv
                        }
                        g["cash"] += premium_recv - margin_c
                        g["total_trades"] += 1
                        g["trade_history"].append({
                            "Trade": trade_id, "Round": g["round"],
                            "Type": f"Short Call K={strike}", "Strike/Entry": option_premium,
                            "Qty": qty, "Cost": round(-premium_recv,0)
                        })
                        st.success(f"✅ Sold {qty} lot(s) {strike}CE @ ₹{option_premium:.2f} | Received ₹{premium_recv:,.0f}")
                        st.warning("⚠️ Unlimited loss risk! Monitor carefully.")
                    else:
                        st.error("❌ Insufficient cash for margin!")

                elif "Sell Put" in instrument:
                    premium_recv = option_premium * qty * 25
                    margin_p = nifty * qty * 25 * 0.09
                    if g["cash"] >= margin_p:
                        g["portfolio"][trade_id] = {
                            "type": "put_short", "qty": qty, "strike": strike,
                            "entry_price": option_premium,
                            "entry_round": g["round"],
                            "expiry_round": g["max_rounds"],
                            "cost": -premium_recv
                        }
                        g["cash"] += premium_recv - margin_p
                        g["total_trades"] += 1
                        g["trade_history"].append({
                            "Trade": trade_id, "Round": g["round"],
                            "Type": f"Short Put K={strike}", "Strike/Entry": option_premium,
                            "Qty": qty, "Cost": round(-premium_recv,0)
                        })
                        st.success(f"✅ Sold {qty} lot(s) {strike}PE @ ₹{option_premium:.2f} | Received ₹{premium_recv:,.0f}")
                    else:
                        st.error("❌ Insufficient cash for margin!")

                st.rerun()

            # Close positions
            if g["portfolio"]:
                st.markdown("### 🔴 Close a Position")
                pos_to_close = st.selectbox("Select position to close",
                                             ["--"] + list(g["portfolio"].keys()))
                if pos_to_close != "--" and st.button("Close Position", use_container_width=True):
                    pos = g["portfolio"][pos_to_close]
                    nifty_now = current_nifty()
                    if pos["type"] == "futures_long":
                        pnl = (nifty_now - pos["entry_price"]) * pos["qty"] * 25
                        g["cash"] += pos["cost"] + pnl
                    elif pos["type"] == "futures_short":
                        pnl = (pos["entry_price"] - nifty_now) * pos["qty"] * 25
                        g["cash"] += pos["cost"] + pnl
                    elif pos["type"] in ["call_long","put_long"]:
                        T_r = max((pos["expiry_round"]-g["round"])/252, 0.001)
                        opt_t = "call" if "call" in pos["type"] else "put"
                        curr_p = bsm(nifty_now, pos["strike"], T_r, 0.068, g["vix"]/100, opt_t)
                        pnl = (curr_p - pos["entry_price"]) * pos["qty"] * 25
                        g["cash"] += pos["cost"] + pnl + pos["cost"]*(-1) + curr_p*pos["qty"]*25
                    else:
                        T_r = max((pos["expiry_round"]-g["round"])/252, 0.001)
                        opt_t = "call" if "call" in pos["type"] else "put"
                        curr_p = bsm(nifty_now, pos["strike"], T_r, 0.068, g["vix"]/100, opt_t)
                        pnl = (pos["entry_price"] - curr_p) * pos["qty"] * 25
                        g["cash"] += pnl + nifty_now*pos["qty"]*25*0.09

                    if pnl > 0: g["winning_trades"] += 1
                    del g["portfolio"][pos_to_close]
                    st.success(f"Position closed. P&L: ₹{pnl:+,.0f}")
                    st.rerun()

    with tab2:
        st.subheader(f"📊 Nifty Option Chain — Spot: {nifty:,.2f} | VIX: {g['vix']:.1f}%")
        T_oc = max((g["max_rounds"] - g["round"]) / 252, 0.01)
        strikes_oc = [round(nifty/100)*100 + i*100 for i in range(-5, 6)]
        oc_data = []
        for k in strikes_oc:
            call_p = bsm(nifty, k, T_oc, 0.068, g["vix"]/100, "call")
            put_p = bsm(nifty, k, T_oc, 0.068, g["vix"]/100, "put")
            d1 = (np.log(nifty/k)+(0.068+0.5*(g["vix"]/100)**2)*T_oc)/((g["vix"]/100)*np.sqrt(T_oc))
            d2 = d1 - (g["vix"]/100)*np.sqrt(T_oc)
            call_delta = norm.cdf(d1)
            put_delta = norm.cdf(d1)-1
            gamma = norm.pdf(d1)/(nifty*(g["vix"]/100)*np.sqrt(T_oc))
            moneyness = "⭐ATM" if abs(k-nifty)<100 else ("ITM" if k<nifty else "OTM")
            oc_data.append({
                "Call Price": round(call_p,2),
                "Call Δ": round(call_delta,3),
                "Strike K": k,
                "Moneyness": moneyness,
                "Put Δ": round(put_delta,3),
                "Put Price": round(put_p,2),
            })
        df_oc = pd.DataFrame(oc_data)

        def highlight_atm(row):
            if "ATM" in str(row.get("Moneyness","")):
                return ['background-color: #FFF3CD'] * len(row)
            return [''] * len(row)

        st.dataframe(df_oc.style.apply(highlight_atm, axis=1), use_container_width=True)

        col1, col2 = st.columns(2)
        with col1:
            st.info(f"""
**ATM Call ≈ ₹{bsm(nifty, round(nifty/100)*100, T_oc, 0.068, g['vix']/100, 'call'):.2f}**
**ATM Put  ≈ ₹{bsm(nifty, round(nifty/100)*100, T_oc, 0.068, g['vix']/100, 'put'):.2f}**
**Straddle Cost ≈ ₹{bsm(nifty, round(nifty/100)*100, T_oc, 0.068, g['vix']/100, 'call')+bsm(nifty, round(nifty/100)*100, T_oc, 0.068, g['vix']/100, 'put'):.2f}**
""")
        with col2:
            st.warning(f"""
**Time to Expiry:** {T_oc:.3f} years ({g['max_rounds']-g['round']} rounds left)
**Implied Volatility:** {g['vix']:.1f}%
**Higher VIX → Higher Premiums!**
""")

    with tab3:
        st.subheader("💼 Your Open Positions")
        if not g["portfolio"]:
            st.info("No open positions. Go to Market & Trade tab to place a trade!")
        else:
            pos_data = []
            for sym, pos in g["portfolio"].items():
                nifty_now = current_nifty()
                if pos["type"] == "futures_long":
                    curr_pnl = (nifty_now - pos["entry_price"]) * pos["qty"] * 25
                    curr_price_show = nifty_now
                elif pos["type"] == "futures_short":
                    curr_pnl = (pos["entry_price"] - nifty_now) * pos["qty"] * 25
                    curr_price_show = nifty_now
                else:
                    T_r = max((pos["expiry_round"]-g["round"])/252, 0.001)
                    opt_t = "call" if "call" in pos["type"] else "put"
                    curr_price_show = bsm(nifty_now, pos["strike"], T_r, 0.068, g["vix"]/100, opt_t)
                    if "long" in pos["type"]:
                        curr_pnl = (curr_price_show - pos["entry_price"]) * pos["qty"] * 25
                    else:
                        curr_pnl = (pos["entry_price"] - curr_price_show) * pos["qty"] * 25

                pos_data.append({
                    "ID": sym,
                    "Type": pos["type"],
                    "Entry Round": pos.get("entry_round","—"),
                    "Entry Price": round(pos.get("entry_price",0),2),
                    "Strike": pos.get("strike","—"),
                    "Qty (lots)": pos["qty"],
                    "Current Price": round(curr_price_show,2),
                    "Unrealised P&L": round(curr_pnl,0)
                })

            df_pos = pd.DataFrame(pos_data)
            st.dataframe(df_pos, use_container_width=True)

            total_unrealised = sum(r["Unrealised P&L"] for r in pos_data)
            if total_unrealised >= 0:
                st.success(f"Total Unrealised P&L: ₹{total_unrealised:+,.0f}")
            else:
                st.error(f"Total Unrealised P&L: ₹{total_unrealised:+,.0f}")

        # P&L chart
        if len(g["pnl_history"]) > 1:
            st.subheader("📈 P&L Journey So Far")
            fig2 = go.Figure()
            fig2.add_trace(go.Scatter(
                x=list(range(len(g["pnl_history"]))),
                y=[p/1e5 for p in g["pnl_history"]],
                fill='tozeroy', mode='lines+markers',
                line=dict(color='#02B4AC', width=2),
                fillcolor='rgba(2,180,172,0.15)'
            ))
            fig2.add_hline(y=0, line_color='red', line_dash='dash')
            fig2.update_layout(title="P&L History (₹ Lakhs)", height=280)
            st.plotly_chart(fig2, use_container_width=True)

    with tab4:
        st.subheader("📚 Learn As You Play — Concepts Behind What You're Doing")

        concept = st.selectbox("What do you want to understand right now?", [
            "Why did my futures position lose so much?",
            "Why is the option premium so high when VIX is up?",
            "What is the difference between buying a call vs long futures?",
            "Why do I lose money even though I predicted the direction right?",
            "What is Delta and why does it matter?",
            "How does time decay (Theta) hurt my long options?",
            "Why is selling options risky even if I collect premium?",
            "What is a straddle and when should I use it?",
            "How do I hedge my portfolio against a crash?",
            "What just happened when the news hit — why did prices jump?",
        ])

        explanations = {
            "Why did my futures position lose so much?": {
                "theory": "Futures have LINEAR, SYMMETRIC payoffs. Every ₹1 move in Nifty = ₹25 gain/loss per lot. There is NO cap on losses. This is leverage — powerful both ways!",
                "formula": "Net P&L = (Exit Price − Entry Price) × Qty × Lot Size\n= (22100 − 22300) × 2 × 25 = −₹10,000",
                "game_tip": "Use futures for DIRECTIONAL bets with tight stop losses. Options give you limited downside.",
                "real_world": "In 2020, Nifty fell 38% in 6 weeks. A leveraged long futures trader with 10x leverage would lose 380% of capital — account wiped many times over!"
            },
            "Why is the option premium so high when VIX is up?": {
                "theory": "India VIX = market's expectation of 30-day volatility. Higher VIX = wider expected range = options more valuable (both calls and puts). BSM formula: higher σ → higher price.",
                "formula": "Call = S·N(d₁) − K·e⁻ʳᵀ·N(d₂)\nHigher σ → Higher d₁ → Higher N(d₁) → Higher Call Price",
                "game_tip": "When VIX > 25, SELL options (premiums are rich, decay fast). When VIX < 15, BUY options (cheap insurance).",
                "real_world": "India VIX hit 85 in March 2020 (COVID). ATM Nifty options became 10x their normal price. Smart traders who sold options at VIX=85 made enormous profits."
            },
            "What is the difference between buying a call vs long futures?": {
                "theory": "LONG FUTURES: Unlimited profit, unlimited loss. Pay margin, no premium. LONG CALL: Unlimited profit, MAX LOSS = premium paid. Pay premium, no ongoing margin. Call is SAFER for the buyer!",
                "formula": "Futures P&L = (ST − F) × N × Lot\nCall P&L = max(ST−K, 0) − Premium (× N × Lot)",
                "game_tip": "If you're unsure about timing, buy a call. Maximum you lose = premium. Futures can blow up your account.",
                "real_world": "Infosys earnings: Buying a ₹50 call costs ₹50 × 25 = ₹1,250. If result is great and stock jumps ₹200, profit = (200−50)×25 = ₹3,750. Risk = only ₹1,250 premium."
            },
            "Why do I lose money even though I predicted the direction right?": {
                "theory": "TIME DECAY (Theta)! Options lose value every day even if the underlying doesn't move. ATM options lose most time value. The market moved UP but not ENOUGH to overcome the premium paid.",
                "formula": "Theta = rate of daily time decay (₹/day)\nOption value = Intrinsic Value + Time Value\nTime value → 0 as expiry approaches",
                "game_tip": "When buying options, you need a BIG ENOUGH move to overcome theta. Near expiry, only buy if you expect a large move VERY SOON.",
                "real_world": "70% of options expire worthless. Retail traders buy OTM options and watch them decay. Market makers (sellers) consistently earn theta premium."
            },
            "What is Delta and why does it matter?": {
                "theory": "Delta = how much the option price moves for every ₹1 move in Nifty. Call delta = 0 to +1. Put delta = -1 to 0. ATM options have delta ≈ 0.5 — they move 50 paise for every ₹1 move.",
                "formula": "Δ_call = N(d₁) | Δ_put = N(d₁) − 1\nOption P&L ≈ Δ × Change in Underlying × Lot Size",
                "game_tip": "Deep ITM options have delta ≈ 1 (like futures). Deep OTM have delta ≈ 0 (barely move). ATM is the sweet spot for most strategies.",
                "real_world": "To hedge a portfolio of ₹10Cr with beta 1.2: Need to sell Nifty futures/options with total delta = portfolio delta. Delta hedging is how banks manage risk."
            },
            "How does time decay (Theta) hurt my long options?": {
                "theory": "Every day, the time value of your option reduces — this is Theta. ATM options have the HIGHEST time decay in ₹ terms. Near expiry, decay ACCELERATES exponentially.",
                "formula": "Theta ≈ −(S×σ×N'(d₁)) / (2√T)\nFor a 30-day ATM option at Nifty 22000, σ=18%:\nTheta ≈ −₹150/day per lot",
                "game_tip": "Each round in this game = 1 day. Your long options are losing ₹100-200/lot per round in time value even if Nifty doesn't move!",
                "real_world": "A long ATM straddle bought 7 days before Nifty expiry loses roughly 15-20% of its value per day if Nifty doesn't move. Volatile events must happen FAST."
            },
            "Why is selling options risky even if I collect premium?": {
                "theory": "Option sellers have LIMITED profit (premium received) but UNLIMITED loss. A single big adverse move can wipe out 10 months of premium. The risk-reward is asymmetric AGAINST the seller.",
                "formula": "Short Call P&L = Premium − max(ST−K, 0) × N × Lot\nIf Nifty rises 10%: Loss = 2200×25×lots − premium received",
                "game_tip": "Never sell naked (uncovered) options without a hedge. Sell a call, buy a cheaper call to cap your risk (Bull Call Spread).",
                "real_world": "In 2021, a famous Indian options seller lost ₹1.3Cr in a single day when Nifty gapped up 3% on an RBI announcement. He had sold calls with 'unlimited' risk."
            },
            "What is a straddle and when should I use it?": {
                "theory": "LONG STRADDLE = Buy ATM Call + Buy ATM Put at SAME strike. Profit when Nifty moves SIGNIFICANTLY in EITHER direction. Use before earnings, budget, RBI policy — when big move expected but direction unknown.",
                "formula": "Net Cost = ATM Call + ATM Put\nUpper BEP = Strike + Net Cost\nLower BEP = Strike − Net Cost\nProfit if |move| > Net Cost",
                "game_tip": "In this game, straddle BEFORE a news event (round 4, 7, 10...) can be very profitable if you know one is coming!",
                "real_world": "Before Union Budget, Nifty straddle (30-day) costs ~₹600-800. If Nifty moves ±400 points or more, the straddle is profitable. In 2023 budget, Nifty moved 1.5% intraday."
            },
            "How do I hedge my portfolio against a crash?": {
                "theory": "PROTECTIVE PUT = Own stock/futures + Buy put options. Puts rise in value when market crashes, offsetting the portfolio loss. Like portfolio insurance — you pay a premium.",
                "formula": "Buy ATM put:\nIf Nifty falls 10%: Put gain = ~10% × Notional\nPortfolio loss = β × 10% × Portfolio Value\nNet = approximately zero",
                "game_tip": "If you have long futures and fear a crash, buy a put. The put caps your downside. Net max loss = put premium paid.",
                "real_world": "Nifty 50 ETF holder (₹10L). Buy Nifty 22000 Put for ₹200 (₹5,000 for 1 lot). If market crashes 15%, ETF loses ₹1.5L but put gains ~₹1.4L. Net loss only ₹5,000 premium!"
            },
            "What just happened when the news hit — why did prices jump?": {
                "theory": "Markets price in EXPECTATIONS. When actual news SURPRISES the market (better or worse than expected), prices gap. Higher uncertainty ALSO raises VIX, making all options expensive instantly.",
                "formula": "Price Reaction ≈ (Actual − Expected) × Market Sensitivity\nGood surprise → Price jumps up, VIX falls\nBad surprise → Price gaps down, VIX spikes",
                "game_tip": "In the game, 6 news events will hit. Each causes a price gap. Being positioned correctly BEFORE the news = massive profit. Being wrong = painful.",
                "real_world": "When RBI surprised with a 40bps off-cycle hike in May 2022, Nifty fell 2.3% in minutes. Nifty puts that cost ₹150 became worth ₹600+ instantly — 4x return in hours!"
            }
        }

        exp = explanations.get(concept, {})
        if exp:
            col1, col2 = st.columns(2)
            with col1:
                st.info(f"**📖 The Theory:**\n\n{exp.get('theory','')}")
                st.success(f"**🎮 Game Tip:**\n\n{exp.get('game_tip','')}")
            with col2:
                st.warning(f"**🔢 The Formula:**\n\n{exp.get('formula','')}")
                st.error(f"**🌍 Real World Example:**\n\n{exp.get('real_world','')}")

# ─── Upcoming Events Preview ─────────────────────────────
if g["game_started"] and not g["game_over"]:
    st.markdown("---")
    st.subheader("🔮 Upcoming Potential Market Events (HINTS)")
    upcoming = [ev for ev in MARKET_EVENTS if ev["round"] > g["round"]][:3]
    if upcoming:
        cols = st.columns(len(upcoming))
        hints = [
            "📊 A major CENTRAL BANK decision is approaching...",
            "📈 Economic data release expected soon...",
            "🌍 Global macro event on the horizon...",
            "💹 Corporate results season near...",
            "⚡ Watch commodity prices carefully...",
            "🏦 Watch for institutional flows...",
        ]
        for i, (col, ev) in enumerate(zip(cols, upcoming)):
            rounds_away = ev["round"] - g["round"]
            hint = hints[i % len(hints)]
            col.warning(f"**In ~{rounds_away} round(s):**\n{hint}")
    else:
        st.success("🎯 No major events remaining. Final stretch — manage your positions!")

# ─── Footer formula reference ────────────────────────────
if g["game_started"] and not g["game_over"]:
    with st.expander("📘 Quick Formula Reference Card"):
        col1, col2, col3 = st.columns(3)
        with col1:
            st.markdown("""
**Futures P&L:**
- Long: (Current − Entry) × Qty × 25
- Short: (Entry − Current) × Qty × 25
- Margin ≈ 9% of notional

**Option Payoffs:**
- Long Call: max(ST−K, 0) − Premium
- Long Put: max(K−ST, 0) − Premium
- BEP Call: K + Premium
- BEP Put: K − Premium
""")
        with col2:
            st.markdown("""
**Key Greeks:**
- Delta (Δ): price change per ₹1 move
  - ATM Call ≈ 0.5
  - ATM Put ≈ −0.5
- Theta (Θ): daily time decay
  - Long option: loses value daily
- Vega (ν): change per 1% VIX move

**BSM Inputs:**
S, K, T, r, σ → Option Price
""")
        with col3:
            st.markdown("""
**Strategy Guide:**
- Bullish + Low risk → Buy Call
- Bearish + Low risk → Buy Put
- Bullish + Cheap → Long Futures
- Volatile event → Long Straddle
- Range-bound → Short Straddle
- Portfolio crash hedge → Buy Puts

**VIX Guide:**
- VIX > 25 → Sell options
- VIX < 15 → Buy options
- VIX rising → Go defensive
""")
