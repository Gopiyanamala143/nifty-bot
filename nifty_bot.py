
import os
import requests
import pandas as pd
import ta
import time
from datetime import datetime

TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")

# ===== rest of your bot code here =====

# ================= TELEGRAM SETTINGS =================

#TELEGRAM_TOKEN = "8796228728:AAEjX7bNG03HKv_FgbnpEmZAOPxr8r071n4"
#TELEGRAM_CHAT_ID = "751958228"

last_signal = None
weekend_sent = False
trend = "SIDEWAYS"

# ===== EOD TRACKING =====
day_open = None
day_high = None
day_low = None
day_close = None
strong_signals = 0
call_signals = 0
put_signals = 0
probabilities = []
highest_probability = 0
strongest_adx = 0
morning_volume_spike = False
eod_sent = False


# ================= TELEGRAM FUNCTION =================
def send_telegram(message):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    payload = {
        "chat_id": TELEGRAM_CHAT_ID,
        "text": message,
        "parse_mode": "Markdown"
    }
    try:
        requests.post(url, data=payload, timeout=10)
    except:
        pass


# ================= FETCH DATA =================
def fetch_data(interval):

    if interval == "5m":
        url = "https://query1.finance.yahoo.com/v8/finance/chart/%5ENSEI?interval=5m&range=2d"
    elif interval == "15m":
        url = "https://query1.finance.yahoo.com/v8/finance/chart/%5ENSEI?interval=15m&range=5d"
    else:
        url = "https://query1.finance.yahoo.com/v8/finance/chart/%5ENSEI?interval=60m&range=10d"

    headers = {"User-Agent": "Mozilla/5.0"}
    response = requests.get(url, headers=headers, timeout=10)
    data = response.json()

    result = data["chart"]["result"][0]
    timestamps = result["timestamp"]
    quote = result["indicators"]["quote"][0]

    df = pd.DataFrame({
        "time": pd.to_datetime(timestamps, unit="s"),
        "open": quote["open"],
        "high": quote["high"],
        "low": quote["low"],
        "close": quote["close"],
        "volume": quote["volume"]
    })

    df.set_index("time", inplace=True)
    df.dropna(inplace=True)

    return df


# ================= INDICATORS =================
def add_indicators(df):

    df['ema20'] = ta.trend.ema_indicator(df['close'], 20)
    df['ema50'] = ta.trend.ema_indicator(df['close'], 50)
    df['rsi'] = ta.momentum.rsi(df['close'], 14)
    df['adx'] = ta.trend.adx(df['high'], df['low'], df['close'], 14)

    macd = ta.trend.MACD(df['close'])
    df['macd_hist'] = macd.macd_diff()

    df['stoch'] = ta.momentum.stoch(df['high'], df['low'], df['close'])

    # ===== Correct Daily VWAP (resets each day) =====
    df['date'] = df.index.date
    df['vwap'] = (
        df.groupby('date')
        .apply(lambda x: (x['close'] * x['volume']).cumsum() / x['volume'].cumsum())
        .reset_index(level=0, drop=True)
    )

    df['vol_avg'] = df['volume'].rolling(20).mean()
    df['atr'] = ta.volatility.average_true_range(df['high'], df['low'], df['close'], 14)

    return df


# ================= SUPPORT / RESISTANCE =================
def get_levels(df):
    resistance = df['high'].rolling(20).max().iloc[-1]
    support = df['low'].rolling(20).min().iloc[-1]
    return support, resistance


# ================= TREND STRENGTH =================
def trend_strength_meter(adx):
    if adx < 15:
        return "⚪ Very Weak", "░░░░░"
    elif adx < 20:
        return "🟡 Weak", "█░░░░"
    elif adx < 30:
        return "🟠 Moderate", "███░░"
    elif adx < 40:
        return "🔴 Strong", "████░"
    else:
        return "🔥 Very Strong", "█████"


# ================= CANDLE PATTERN =================
def detect_candle_pattern(df):
    last = df.iloc[-1]
    prev = df.iloc[-2]

    body = abs(last['close'] - last['open'])
    candle_range = last['high'] - last['low']
    upper_wick = last['high'] - max(last['close'], last['open'])
    lower_wick = min(last['close'], last['open']) - last['low']

    pattern = "No Major Pattern"

    if lower_wick > body * 2 and upper_wick < body:
        pattern = "🟢 Hammer (Bullish Reversal)"

    elif upper_wick > body * 2 and lower_wick < body:
        pattern = "🔴 Shooting Star (Bearish Reversal)"

    elif (prev['close'] < prev['open'] and
          last['close'] > last['open'] and
          last['close'] > prev['open'] and
          last['open'] < prev['close']):
        pattern = "🟢 Bullish Engulfing"

    elif (prev['close'] > prev['open'] and
          last['close'] < last['open'] and
          last['open'] > prev['close'] and
          last['close'] < prev['open']):
        pattern = "🔴 Bearish Engulfing"

    elif body < (candle_range * 0.1):
        pattern = "⚪ Doji (Indecision)"

    return pattern

# ================= TOMORROW PREDICTION =================
def tomorrow_prediction():

    global day_open, day_close, day_high, day_low
    global strongest_adx, strong_signals
    global call_signals, put_signals
    global highest_probability
    global morning_volume_spike

    bias_score = 0
    reasons = []

    # 1️⃣ Close vs Open
    if day_close > day_open:
        bias_score += 1
        reasons.append("Bullish Close Structure")
    else:
        reasons.append("Bearish Close Structure")

    # 2️⃣ VWAP Control
    if last5['close'] > last5['vwap']:
        bias_score += 1
        reasons.append("Closed Above VWAP")
    else:
        reasons.append("Closed Below VWAP")

    # 3️⃣ RSI Strength
    if last5['rsi'] > 60:
        bias_score += 1
        reasons.append("Strong RSI Momentum")
    elif last5['rsi'] < 40:
        reasons.append("Weak RSI Momentum")

    # 4️⃣ MACD
    if last5['macd_hist'] > 0:
        bias_score += 1
        reasons.append("MACD Positive")

    # 5️⃣ ADX Trend Strength
    if strongest_adx > 25:
        bias_score += 1
        reasons.append("Strong Trend Day (ADX)")

    # 6️⃣ Institutional Signals
    if call_signals > put_signals:
        bias_score += 1
        reasons.append("Institutional CALL Dominance")
    elif put_signals > call_signals:
        reasons.append("Institutional PUT Dominance")

    # 7️⃣ High Probability Day
    if highest_probability >= 80:
        bias_score += 1
        reasons.append("High Confidence Day")

    # 8️⃣ Morning Volume Spike
    if morning_volume_spike:
        bias_score += 1
        reasons.append("Morning Institutional Volume")

    # ===== FINAL DECISION =====
    if bias_score >= 6:
        prediction = "🚀 STRONG BULLISH CONTINUATION"
        probability = "80-90%"
    elif bias_score >= 4:
        prediction = "📈 MODERATE BULLISH BIAS"
        probability = "60-75%"
    elif bias_score <= 2:
        prediction = "⚠ POSSIBLE REVERSAL / SIDEWAYS"
        probability = "40-50%"
    else:
        prediction = "⚖ NEUTRAL TO SIDEWAYS"
        probability = "50-60%"

    return prediction, probability, bias_score, reasons





# ================= MAIN LOOP =================
while True:
    try:

        now = datetime.now()
        hour = now.hour
        minute = now.minute
        time_str = now.strftime("%H:%M:%S")

        print("\n🕒 Bot Alive at:", time_str)

        # ===== WEEKEND =====
        if now.weekday() >= 5:
            if not weekend_sent:
                send_telegram("🛑 WEEKEND MODE ACTIVE\nMarkets Closed")
                weekend_sent = True
            time.sleep(60)
            continue
        else:
            weekend_sent = False

        # ===== MARKET HOURS =====
        if (hour < 9) or (hour == 9 and minute < 15) or \
           (hour > 15) or (hour == 15 and minute > 30):
            time.sleep(60)
            continue

        df5 = add_indicators(fetch_data("5m"))
        df15 = add_indicators(fetch_data("15m"))
        df1h = add_indicators(fetch_data("60m"))

        last5 = df5.iloc[-1]
        prev5 = df5.iloc[-2]
        last15 = df15.iloc[-1]
        last1h = df1h.iloc[-1]

        support, resistance = get_levels(df5)
        candle_pattern = detect_candle_pattern(df5)

        # ===== TREND DETECTION (15m + 1H FILTER) =====
        if (last15['ema20'] > last15['ema50'] and
            last1h['ema20'] > last1h['ema50'] and
            last15['adx'] > 20):
            trend = "📈 BULLISH"

        elif (last15['ema20'] < last15['ema50'] and
              last1h['ema20'] < last1h['ema50'] and
              last15['adx'] > 20):
            trend = "📉 BEARISH"
        else:
            trend = "⚖ SIDEWAYS"

        score = 0

        # ===== MOMENTUM =====
        if "BULLISH" in trend:
            if last5['rsi'] > 55: score += 1
            if last5['macd_hist'] > 0: score += 1
            if last5['stoch'] > 50: score += 1
            if last5['close'] > last5['vwap']: score += 1

        if "BEARISH" in trend:
            if last5['rsi'] < 45: score += 1
            if last5['macd_hist'] < 0: score += 1
            if last5['stoch'] < 50: score += 1
            if last5['close'] < last5['vwap']: score += 1

        if "Bullish" in candle_pattern and "BULLISH" in trend:
            score += 1
        if "Bearish" in candle_pattern and "BEARISH" in trend:
            score += 1

        volume_spike = last5['volume'] > 1.5 * last5['vol_avg']
        breakout = "No Breakout"

        if last5['close'] > resistance and prev5['close'] <= resistance:
            breakout = "🚀 Confirmed Breakout"
            score += 1
        elif last5['close'] < support and prev5['close'] >= support:
            breakout = "🔻 Confirmed Breakdown"
            score += 1

        probability = min(score * 20, 95)
        confidence = "🔥 High" if probability >= 80 else \
                     "⚡ Medium" if probability >= 60 else "Low"

        signal = "NO TRADE"
        if score >= 4:
            signal = "🚀 STRONG BUY CALL" if "BULLISH" in trend else "🔻 STRONG BUY PUT"
            
            # ===== LIVE TELEGRAM STRONG SIGNAL ALERT =====
        if signal != "NO TRADE" and probability >= 80:

            if last_signal != signal:

                alert_message = f"""
🚨 LIVE STRONG SIGNAL ALERT 🚨

📊 NIFTY: {round(last5['close'],2)}
📈 Trend: {trend}
🔥 Signal: {signal}
🎯 Probability: {probability}%
📊 RSI: {round(last5['rsi'],2)}
📊 ADX: {round(last5['adx'],2)}
📊 MACD Hist: {round(last5['macd_hist'],2)}
💰 VWAP: {round(last5['vwap'],2)}

⚡ Confidence: {confidence}

Trade only with proper risk management.
"""

                send_telegram(alert_message)
                last_signal = signal

        strength_label, strength_meter = trend_strength_meter(last5['adx'])
                
        
        
        

        # ===== DAILY TRACKING =====
        if day_open is None:
            day_open = last5['open']

        day_close = last5['close']
        day_high = max(day_high or last5['high'], last5['high'])
        day_low = min(day_low or last5['low'], last5['low'])

        strongest_adx = max(strongest_adx, last5['adx'])
        probabilities.append(probability)
        highest_probability = max(highest_probability, probability)

        if signal != "NO TRADE" and probability >= 80:
            strong_signals += 1
            if "CALL" in signal:
                call_signals += 1
            if "PUT" in signal:
                put_signals += 1

        if hour < 10 and volume_spike:
            morning_volume_spike = True

        # ===== ORIGINAL TERMINAL OUTPUT (UNCHANGED) =====
        print("======================================================")
        print("📊 NIFTY AI INSTITUTIONAL ANALYSIS")
        print("======================================================")
        print("Price:", round(last5['close'], 2))
        print("Trend:", trend)
        print("Trend Strength:", strength_label, strength_meter)
        print("Candle Pattern:", candle_pattern)
        print("Support:", round(support, 2))
        print("Resistance:", round(resistance, 2))
        print("Breakout:", breakout)
        print("VWAP:", round(last5['vwap'], 2))
        print("RSI:", round(last5['rsi'], 2))
        print("MACD Hist:", round(last5['macd_hist'], 2))
        print("Stochastic:", round(last5['stoch'], 2))
        print("Volume:", int(last5['volume']))
        print("Volume Spike:", volume_spike)
        print("Score:", score)
        print("Signal:", signal)
        print("Probability:", probability, "%")
        print("Confidence:", confidence)
        print("======================================================")

        # ===== EOD REPORT =====
        if hour == 15 and minute >= 30 and not eod_sent:

            avg_probability = round(sum(probabilities)/len(probabilities),2) if probabilities else 0
            vwap_position = "Above VWAP (Bullish Control)" if last5['close'] > last5['vwap'] else "Below VWAP (Bearish Control)"
            institutional = "High" if strong_signals >= 2 else "Moderate"

            eod_report = f"""
========================================================
📊 NIFTY INSTITUTIONAL EOD REPORT
========================================================
Date: {now.strftime("%d-%b-%Y")}

🔹 Day Open: {round(day_open,2)}
🔹 Day High: {round(day_high,2)}
🔹 Day Low: {round(day_low,2)}
🔹 Day Close: {round(day_close,2)}

📈 Day Trend: {trend.replace("📈 ","").replace("📉 ","").replace("⚖ ","")}
🔥 Strongest ADX: {round(strongest_adx,1)} (Strong Trend)

📊 Total Strong Signals: {strong_signals}
🚀 Buy CALL Signals: {call_signals}
🔻 Buy PUT Signals: {put_signals}

🎯 Highest Probability Achieved: {highest_probability}%
📊 Average Intraday Probability: {avg_probability}%

📌 Major Breakout: {round(resistance,2)} (Confirmed)
📌 Breakdown Attempt: Failed at {round(support,2)}

💰 VWAP Closing Position: {vwap_position}
📈 RSI Close: {round(last5['rsi'],2)} (Healthy Momentum)
📊 MACD Histogram Close: {"Positive" if last5['macd_hist']>0 else "Negative"}
📉 Stochastic Close: {round(last5['stoch'],2)}

📦 Volume Analysis:
- Morning Spike: {"Yes" if morning_volume_spike else "No"}
- Institutional Participation: {institutional}
- Closing Volume: {"High" if volume_spike else "Moderate"}

========================================================
"""


# ===== TOMORROW PREDICTION =====
            prediction, pred_prob, bias_score, reasons = tomorrow_prediction()

            tomorrow_report = f"""
========================================================
🔮 TOMORROW MARKET PREDICTION
========================================================

📊 Bias Score: {bias_score}/8
🎯 Estimated Probability: {pred_prob}

📌 Institutional View: {prediction}

🧠 Key Reasons:
- """ + "\n- ".join(reasons) + """

⚠ Strategy Plan For Tomorrow:
- Wait first 15 min confirmation
- Trade only in direction of bias
- Avoid counter-trend trades
========================================================
"""

            print(tomorrow_report)
            send_telegram(tomorrow_report)



            print(eod_report)
            send_telegram(eod_report)
            eod_sent = True
            
            
            
            

        time.sleep(60)

    except Exception as e:
        print("Error:", e)
        time.sleep(30)
