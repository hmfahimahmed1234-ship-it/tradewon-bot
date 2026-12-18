from flask import Flask, jsonify, request, Response
from flask_cors import CORS
import requests

app = Flask(__name__)
CORS(app)

# ১-মিনিটের ক্যান্ডেল ডেটা আনার ফাংশন (Binance ও Yahoo Finance)
def get_candles(pair):
    try:
        # ক্রিপ্টো পেয়ার (Binance)
        if pair in ["BTCUSDT", "ETHUSDT", "ZECUSDT", "ATOMUSDT"]:
            url = f"https://api.binance.com/api/v3/klines?symbol={pair}&interval=1m&limit=15"
            res = requests.get(url, timeout=8).json()
            candles = []
            # শেষেরটা চলমান ক্যান্ডেল, তাই তার আগের ক্লোজড ক্যান্ডেলগুলো নেব
            for c in res[:-1]:
                candles.append({
                    "o": float(c[1]),
                    "h": float(c[2]),
                    "l": float(c[3]),
                    "c": float(c[4])
                })
            return candles
        
        # ফরেক্স পেয়ার (Yahoo Finance)
        yahoo_map = {
            "EURUSD": "EURUSD=X",
            "AUDUSD": "AUDUSD=X",
            "GBPJPY": "GBPJPY=X",
            "EURJPY": "EURJPY=X"
        }
        symbol = yahoo_map.get(pair, "EURUSD=X")
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?interval=1m&range=1d"
        headers = {"User-Agent": "Mozilla/5.0"}
        res = requests.get(url, headers=headers, timeout=8).json()
        quote = res["chart"]["result"][0]["indicators"]["quote"][0]
        
        candles = []
        length = len(quote["open"])
        for i in range(max(0, length - 15), length - 1):
            if quote["open"][i] is not None and quote["close"][i] is not None:
                candles.append({
                    "o": float(quote["open"][i]),
                    "h": float(quote["high"][i]),
                    "l": float(quote["low"][i]),
                    "c": float(quote["close"][i])
                })
        return candles
    except Exception:
        return []

# আমাদের মূল গাণিতিক সূত্র (v1.0)
def analyze_candle(c):
    total = c["h"] - c["l"]
    if total == 0:
        return {"color": "DOJI", "buyer": 50, "seller": 50, "size": 0, "u_wick": 0, "l_wick": 0}
    
    if c["c"] >= c["o"]: # সবুজ ক্যান্ডেল
        body = c["c"] - c["o"]
        u_wick = c["h"] - c["c"]
        l_wick = c["o"] - c["l"]
        buyer_pct = ((body + l_wick) / total) * 100
        seller_pct = (u_wick / total) * 100
        color = "GREEN"
    else: # লাল ক্যান্ডেল
        body = c["o"] - c["c"]
        u_wick = c["h"] - c["o"]
        l_wick = c["c"] - c["l"]
        seller_pct = ((body + u_wick) / total) * 100
        buyer_pct = (l_wick / total) * 100
        color = "RED"
        
    return {
        "color": color,
        "buyer": round(buyer_pct, 1),
        "seller": round(seller_pct, 1),
        "size": total,
        "u_wick_pct": (u_wick / total) * 100,
        "l_wick_pct": (l_wick / total) * 100
    }

# শুধুমাত্র আমাদের ৪টি নিয়ম চেক করার ইঞ্জিন
def check_our_rules(candles):
    if len(candles) < 6:
        return "NO TRADE", "পর্যাপ্ত ডেটা নেই"

    analyzed = [analyze_candle(c) for c in candles]
    last = analyzed[-1]
    prev1 = analyzed[-2]
    prev2 = analyzed[-3]
    
    # আগের ৫টি ক্যান্ডেলের গড় সাইজ
    avg_size = sum(x["size"] for x in analyzed[-6:-1]) / 5

    # নিয়ম ৪: দুদিকেই লম্বা সুতা (নো-ট্রেড জোন)
    if last["u_wick_pct"] >= 30 and last["l_wick_pct"] >= 30:
        return "NO TRADE", "নিয়ম ৪: দুদিকেই লম্বা সুতা (উইকের যুদ্ধ)"

    # নিয়ম ১: হঠাৎ বিশাল ক্যান্ডেল (২.২ গুণ বড় + ৯০%+ শক্তি) -> উল্টো ট্রেড
    if avg_size > 0 and last["size"] >= (avg_size * 2.2):
        if last["color"] == "GREEN" and last["buyer"] >= 90:
            return "DOWN", "নিয়ম ১: বিশাল সবুজ ক্যান্ডেল (রাবার ব্যান্ড)"
        if last["color"] == "RED" and last["seller"] >= 90:
            return "UP", "নিয়ম ১: বিশাল লাল ক্যান্ডেল (রাবার ব্যান্ড)"

    # নিয়ম ২: টানা ৩টা একই রঙের ক্যান্ডেলে শক্তি কমে ৭০%-এর নিচে নামলে -> উল্টো ট্রেড
    if prev2["color"] == "GREEN" and prev1["color"] == "GREEN" and last["color"] == "GREEN":
        if prev2["buyer"] > prev1["buyer"] and last["buyer"] < 70:
            return "DOWN", "নিয়ম ২: বায়ার দুর্বল (<৭০%), ওপরে লম্বা সুতা"
    if prev2["color"] == "RED" and prev1["color"] == "RED" and last["color"] == "RED":
        if prev2["seller"] > prev1["seller"] and last["seller"] < 70:
            return "UP", "নিয়ম ২: সেলার দুর্বল (<৭০%), নিচে লম্বা সুতা"

    # নিয়ম ৩: ট্রেন্ডের মাঝে উল্টো ক্যান্ডেলে ৪০%+ লুকানো শক্তি -> ট্রেন্ডের দিকেই ট্রেড
    if prev2["color"] == "GREEN" and prev1["color"] == "GREEN" and prev1["buyer"] >= 80:
        if last["color"] == "RED" and last["buyer"] >= 40:
            return "UP", "নিয়ম ৩: লাল ক্যান্ডেলে লুকানো বায়ার (নিচে লম্বা সুতা)"
    if prev2["color"] == "RED" and prev1["color"] == "RED" and prev1["seller"] >= 80:
        if last["color"] == "GREEN" and last["seller"] >= 40:
            return "DOWN", "নিয়ম ৩: সবুজ ক্যান্ডেলে লুকানো সেলার (ওপরে লম্বা সুতা)"

    return "NO TRADE", "কোনো নিয়ম মেলেনি — অপেক্ষা করো"

@app.route("/")
def home():
    return """
    <!DOCTYPE html>
    <html>
    <head>
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Candle Research Bot</title>
        <style>
            body { background:#0f172a; color:#fff; font-family:sans-serif; display:flex; justify-content:center; align-items:center; height:100vh; margin:0; }
            .card { background:#1e293b; padding:20px; border-radius:14px; width:280px; text-align:center; box-shadow:0 4px 20px rgba(0,0,0,0.5); border:1px solid #334155; }
            h2 { margin:0 0 15px; color:#60a5fa; font-size:18px; }
            select { width:100%; padding:10px; background:#0f172a; color:#fff; border:1px solid #475569; border-radius:8px; font-size:15px; margin-bottom:15px; }
            #sig { font-size:28px; font-weight:bold; padding:18px; border-radius:10px; background:#334155; margin-bottom:12px; }
            #reason { font-size:13px; color:#cbd5e1; min-height:36px; }
        </style>
    </head>
    <body>
        <div class="card">
            <h2>ক্যান্ডেল রিসার্চ বট v1</h2>
            <select id="pair" onchange="fetchSignal()">
                <option value="EURUSD">EUR/USD</option>
                <option value="AUDUSD">AUD/USD</option>
                <option value="GBPJPY">GBP/JPY</option>
                <option value="EURJPY">EUR/JPY</option>
                <option value="BTCUSDT">BTC/USDT</option>
                <option value="ZECUSDT">ZEC/USDT</option>
            </select>
            <div id="sig">LOADING...</div>
            <div id="reason">ডেটা আনা হচ্ছে...</div>
        </div>
        <script>
            async function fetchSignal() {
                const pair = document.getElementById('pair').value;
                try {
                    const res = await fetch('/signal?pair=' + pair);
                    const data = await res.json();
                    const sigEl = document.getElementById('sig');
                    sigEl.innerText = data.signal;
                    document.getElementById('reason').innerText = data.reason;
                    if (data.signal === 'UP') sigEl.style.background = '#16a34a';
                    else if (data.signal === 'DOWN') sigEl.style.background = '#dc2626';
                    else sigEl.style.background = '#334155';
                } catch (e) {
                    document.getElementById('reason').innerText = 'কানেকশন এরর...';
                }
            }
            fetchSignal();
            setInterval(fetchSignal, 5000);
        </script>
    </body>
    </html>
    """

@app.route("/signal")
def signal():
    pair = request.args.get("pair", "EURUSD").upper()
    candles = get_candles(pair)
    if not candles:
        return jsonify({"signal": "NO TRADE", "reason": "ডেটা পাওয়া যায়নি"})
    sig, reason = check_our_rules(candles)
    return jsonify({"pair": pair, "signal": sig, "reason": reason})

# Quotex-এর ওপরে ভাসমান বক্স (Bookmarklet Script)
@app.route("/widget.js")
def widget_js():
    base_url = request.host_url.rstrip("/")
    js = f"""
    (function() {{
        if (document.getElementById('qx-research-bot')) return;
        const box = document.createElement('div');
        box.id = 'qx-research-bot';
        box.style.cssText = 'position:fixed;top:60px;right:15px;z-index:999999;background:#111827;color:#fff;padding:12px;border-radius:10px;border:2px solid #374151;width:210px;font-family:sans-serif;box-shadow:0 4px 15px rgba(0,0,0,0.6);font-size:13px;';
        box.innerHTML = `
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
                <b style="color:#60a5fa;">রিসার্চ বট v1</b>
                <span id="qx-close" style="cursor:pointer;color:#ef4444;font-weight:bold;">✕</span>
            </div>
            <select id="qx-pair" style="width:100%;padding:5px;background:#1f2937;color:#fff;border:1px solid #4b5563;border-radius:5px;margin-bottom:8px;">
                <option value="EURUSD">EUR/USD</option>
                <option value="AUDUSD">AUD/USD</option>
                <option value="GBPJPY">GBP/JPY</option>
                <option value="EURJPY">EUR/JPY</option>
                <option value="BTCUSDT">BTC/USDT</option>
                <option value="ZECUSDT">ZEC/USDT</option>
            </select>
            <div id="qx-sig" style="text-align:center;font-size:20px;font-weight:bold;padding:8px;border-radius:6px;background:#374151;margin-bottom:6px;">LOADING...</div>
            <div id="qx-reason" style="font-size:11px;color:#d1d5db;text-align:center;">অপেক্ষা করো...</div>
        `;
        document.body.appendChild(box);
        document.getElementById('qx-close').onclick = () => box.remove();

        async function fetchSignal() {{
            const pair = document.getElementById('qx-pair').value;
            try {{
                const res = await fetch('{base_url}/signal?pair=' + pair);
                const data = await res.json();
                const sigEl = document.getElementById('qx-sig');
                sigEl.innerText = data.signal;
                document.getElementById('qx-reason').innerText = data.reason;
                if (data.signal === 'UP') sigEl.style.background = '#16a34a';
                else if (data.signal === 'DOWN') sigEl.style.background = '#dc2626';
                else sigEl.style.background = '#374151';
            }} catch (e) {{
                document.getElementById('qx-reason').innerText = 'সার্ভার কানেক্ট হচ্ছে...';
            }}
        }}
        document.getElementById('qx-pair').onchange = fetchSignal;
        fetchSignal();
        setInterval(fetchSignal, 5000);
    }})();
    """
    return Response(js, mimetype="application/javascript")

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=10000)
