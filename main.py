import os
import json
from pybit.unified_trading import HTTP
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, filters, CallbackQueryHandler
from fastapi import FastAPI, Request
import uvicorn
from dotenv import load_dotenv

load_dotenv()

# === BYBIT ===
session = HTTP(
    testnet=True,
    api_key=os.getenv("API_KEY"),
    api_secret=os.getenv("API_SECRET")
)

app = FastAPI()
telegram_app = None

# === ФУНКЦИИ ===
def get_balance():
    try:
        resp = session.get_wallet_balance(accountType="UNIFIED", coin="USDT")
        return float(resp['result']['list'][0]['coin'][0]['walletBalance'])
    except:
        return 0.0

def place_market_order(symbol, side, qty):
    try:
        return session.place_order(
            category="linear",
            symbol=symbol,
            side=side,
            orderType="Market",
            qty=str(qty),
            timeInForce="GTC"
        )
    except Exception as e:
        return {"error": str(e)}

def place_limit_order(symbol, side, qty, price):
    try:
        return session.place_order(
            category="linear",
            symbol=symbol,
            side=side,
            orderType="Limit",
            qty=str(qty),
            price=str(price),
            timeInForce="GTC"
        )
    except Exception as e:
        return {"error": str(e)}

def get_open_positions():
    try:
        resp = session.get_positions(category="linear")
        return resp['result']['list']
    except:
        return []

def close_position(symbol):
    try:
        pos = get_open_positions()
        for p in pos:
            if p['symbol'] == symbol and float(p['size']) != 0:
                side = "Sell" if p['side'] == "Buy" else "Buy"
                return place_market_order(symbol, side, p['size'])
        return {"info": "Позиция не найдена"}
    except Exception as e:
        return {"error": str(e)}

# === TELEGRAM ===
async def start(update: Update, context):
    url = f"https://{os.getenv('RAILWAY_STATIC_URL')}/miniapp"
    keyboard = [[InlineKeyboardButton("📊 Открыть торговлю", web_app={"url": url})]]
    await update.message.reply_text(
        "🤖 **Bybit Bot**\nКоманды: /balance, /positions, /close SYMBOL",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="Markdown"
    )

async def balance(update: Update, context):
    bal = get_balance()
    await update.message.reply_text(f"💰 Баланс: {bal:.2f} USDT")

async def positions(update: Update, context):
    pos = get_open_positions()
    if not pos:
        await update.message.reply_text("📭 Нет позиций")
        return
    text = "📊 **Позиции:**\n"
    for p in pos:
        if float(p['size']) != 0:
            text += f"• {p['symbol']} {p['side']} {p['size']}\n"
    await update.message.reply_text(text, parse_mode="Markdown")

async def close(update: Update, context):
    if not context.args:
        await update.message.reply_text("❌ /close BTCUSDT")
        return
    symbol = context.args[0].upper()
    result = close_position(symbol)
    await update.message.reply_text(f"✅ Закрыто: {result}")

async def webapp_handler(update: Update, context):
    data = json.loads(update.message.web_app_data.data)
    symbol = data['symbol']
    side = data['side']
    qty = float(data['qty'])
    order_type = data.get('type', 'Market')
    
    if order_type == 'Market':
        res = place_market_order(symbol, side, qty)
    else:
        res = place_limit_order(symbol, side, qty, float(data['price']))
    
    if 'error' in res:
        await update.message.reply_text(f"❌ {res['error']}")
    else:
        await update.message.reply_text(f"✅ Ордер {side} {qty} {symbol}")

# === FASTAPI ===
@app.post("/webhook")
async def webhook(request: Request):
    data = await request.json()
    update = Update.de_json(data, telegram_app.bot)
    await telegram_app.process_update(update)
    return {"ok": True}

@app.get("/")
async def root():
    return {"status": "ok"}

@app.get("/miniapp")
async def miniapp():
    return """
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="utf-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <script src="https://telegram.org/js/telegram-web-app.js"></script>
        <style>
            body { background: #0d0d0d; color: #fff; font-family: sans-serif; padding: 20px; }
            select, input, button { width: 100%; padding: 14px; margin: 6px 0; border-radius: 12px; border: none; font-size: 16px; background: #1a1a1a; color: #fff; box-sizing: border-box; }
            button { background: #f0b90b; color: #000; font-weight: bold; cursor: pointer; }
            .label { color: #888; font-size: 13px; margin-top: 10px; }
        </style>
    </head>
    <body>
        <h2>📊 Торговля</h2>
        <div class="label">Символ</div>
        <select id="symbol"><option>BTCUSDT</option><option>ETHUSDT</option><option>SOLUSDT</option></select>
        <div class="label">Направление</div>
        <select id="side"><option>Buy</option><option>Sell</option></select>
        <div class="label">Кол-во</div>
        <input id="qty" type="number" step="0.001" value="0.01">
        <button onclick="send()">🚀 Отправить</button>
        <script>
            const tg = window.Telegram.WebApp;
            tg.ready();
            function send() {
                tg.sendData(JSON.stringify({
                    symbol: document.getElementById('symbol').value,
                    side: document.getElementById('side').value,
                    qty: document.getElementById('qty').value,
                    type: 'Market'
                }));
                tg.close();
            }
        </script>
    </body>
    </html>
    """

# === ЗАПУСК ===
if __name__ == "__main__":
    telegram_app = Application.builder().token(os.getenv("BOT_TOKEN")).build()
    telegram_app.add_handler(CommandHandler("start", start))
    telegram_app.add_handler(CommandHandler("balance", balance))
    telegram_app.add_handler(CommandHandler("positions", positions))
    telegram_app.add_handler(CommandHandler("close", close))
    telegram_app.add_handler(MessageHandler(filters.StatusUpdate.WEB_APP_DATA, webapp_handler))
    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("PORT", 8000)))
