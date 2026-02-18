# MacTrades

An AI-powered cryptocurrency trading bot that monitors **Telegram channels** for trade signals, uses **GPT-4 Vision** to extract trade parameters from signal images and captions, and automatically executes **USDT-Futures** orders on **Bitget** exchange with multi-target take-profit and stop-loss management. Includes a web dashboard for multi-user configuration.

---

## Table of Contents

- [Architecture](#architecture)
- [File-by-File Walkthrough](#file-by-file-walkthrough)
- [Dependencies](#dependencies)
- [Setup](#setup)
- [Usage](#usage)
- [Dashboard](#dashboard)

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                    Telegram Channel                              │
│              (trade signal posts with images)                    │
└──────────────────────┬──────────────────────────────────────────┘
                       │ channel_post event
                       ▼
┌─────────────────────────────────────────────────────────────────┐
│                 GptAnalyzer.py                                   │
│                                                                  │
│  1. Receives channel post via python-telegram-bot                │
│  2. Downloads signal image                                       │
│  3. Sends image + caption to GPT-4 Vision                        │
│  4. Extracts: Symbol, Side, Entry, TPs, SL                      │
│  5. Validates and normalizes parameters                          │
│  6. Spawns trade execution process                               │
└──────────────────────┬──────────────────────────────────────────┘
                       │ multiprocessing.Process / threading.Thread
                       ▼
┌─────────────────────────────────────────────────────────────────┐
│                 bitget_trader.py                                  │
│                                                                  │
│  1. Checks for duplicate positions                               │
│  2. Fetches mark price, balance, coin config                     │
│  3. Calculates position size based on risk %                     │
│  4. Places LIMIT entry order with preset SL                      │
│  5. Waits for fill, then places TP orders                        │
│  6. Monitors TP1 hit → moves SL to breakeven                    │
└──────────────────────┬──────────────────────────────────────────┘
                       │
                       ▼
┌─────────────────────────────────────────────────────────────────┐
│           Bitget API (v2 USDT-Futures)                           │
│     bitget/ SDK — HMAC-SHA256 signed REST requests               │
└─────────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────────┐
│                    app.py (Flask)                                 │
│                                                                  │
│   /              → Login / Dashboard UI                          │
│   /check_login   → Authenticate (admin + sub-users)              │
│   /get_bot_stat  → Load user config                              │
│   /set_bot_stat  → Save user config                              │
└─────────────────────────────────────────────────────────────────┘

┌──────────────────┐
│  Telegram Bot API │  (trade notifications)
└──────────────────┘
```

**Key design points:**

- **GPT-4 Vision** analyzes both the signal image and caption to extract structured trade data (symbol, entry, TP levels, SL, side). Retries up to 3 times if extraction fails.
- **Multi-user support**: Admin can create sub-users, each with their own Bitget API keys, risk settings, and Telegram channel ID. Each user's config is stored in a separate JSON file.
- **Risk-based position sizing**: Trade quantity is calculated as `(balance * risk%) * leverage / price`.
- **Smart TP/SL management**: After TP1 is hit, the stop-loss is automatically moved to the entry price (breakeven).
- **Blacklist filtering**: Posts containing blacklisted keywords are skipped.

---

## File-by-File Walkthrough

### `GptAnalyzer.py`

The Telegram bot listener and GPT-4 Vision integration. Entry point for the signal processing pipeline.

| Component | Description |
|---|---|
| **`main()`** (line 404) | Starts the Telegram bot using `python-telegram-bot`. Listens for text and photo messages across all update types. |
| **`echo()`** (line 69) | Main message handler. On a channel post: loads all user configs matching the channel ID, checks bot status and blacklist, downloads the signal image, sends it to GPT-4 Vision, extracts trade parameters, and spawns a trade execution process. |
| **`get_gpt_opinion()`** (line 371) | Sends the image + caption to GPT-4 Vision with a prompt to extract `{Symbol, Order Side, Entry Price, Take Profit Levels, Stop Loss Price}`. |
| **`get_gpt_entry_opinion()`** (line 344) | Fallback: sends just the image to GPT-4 Vision to find the entry price from the chart. |
| **`check_n_trade()`** (line 248) | Validates the extracted dict, normalizes symbol format (→ `XXXUSDT`), extracts entry/TP/SL values, determines side (buy/sell), and spawns `open_new_trade` via `multiprocessing.Process`. |
| **`extract_entry_price()`** (line 153) | Handles entry price extraction from various formats: dict, list, string (with range support like `"0.5-0.6"`), float, or int. |
| **`extract_sl_price()`** (line 215) | Extracts stop-loss price; falls back to user-configured default SL percentage if not found in the signal. |
| **`get_dict()`** (line 57) | Extracts a JSON dict from GPT's response text by finding the first `{...}` block. |
| **`check_for_digit()`** (line 51) | Strips non-numeric characters from a string, returning just the number. |

---

### `bitget_trader.py`

Core trade execution engine for Bitget USDT-Futures.

| Function | Description |
|---|---|
| **`open_new_trade()`** (line 72) | Main entry point. Validates no duplicate position exists, fetches mark price and balance, calculates quantity, sets leverage, places a LIMIT entry order with preset SL, waits for fill, then places TP orders and starts TP1 monitoring. |
| **`watch_for_tp1()`** (line 203) | Monitors pending plan orders every 50–130s. When TP1 disappears (filled), calls `modify_plan_order` to move the SL to entry price (breakeven). |
| **`modify_plan_order()`** (line 236) | Modifies an existing TP/SL plan order's trigger price via the Bitget API. |
| **`get_quantity()`** (line 68) | Calculates position size: `(balance * risk% * leverage) / price`, rounded to the coin's size precision. |
| **`cal_sl()` / `cal_tp()`** (lines 54–65) | Calculate stop-loss and take-profit prices as percentage offsets from entry. Handles both long (buy) and short (sell) sides. |
| **`match_decimal_places()`** (line 45) | Formats a price to match the decimal precision of the reference mark price. |
| **`get_all_positions()`** (line 247) | Fetches all open USDT-Futures positions. |
| **`change_leverage()`** (line 256) | Sets leverage for a symbol before placing an order. |
| **`get_plan_order()`** (line 265) | Fetches pending TP/SL plan orders. Can return just the SL order IDs or all pending orders. |
| **`get_order_stat()`** (line 289) | Polls order status (filled/canceled) by order ID. |
| **`get_balance()`** (line 301) | Returns available USDT balance for futures trading. |
| **`get_coin_config()`** (line 310) | Fetches the `sizeMultiplier` (minimum order increment) for a symbol. |
| **`get_mark_price()`** (line 319) | Fetches the current mark price for a symbol. |
| **`send_telegram_msg()`** (line 37) | Sends trade notifications to a Telegram group. |

---

### `app.py`

Flask web application serving the admin/user dashboard.

| Route | Method | Description |
|---|---|---|
| `/` | GET | Renders the login/dashboard page (`home.htm`). |
| `/check_login` | POST | Validates credentials against `config.json`. Supports admin login (returns `is_main: true`) and sub-user login. |
| `/get_bot_stat` | POST | Loads and returns a user's configuration JSON (by user ID). |
| `/set_bot_stat` | POST | Updates a user's configuration. For admin, also manages the sub-user list (creates new user JSON files as needed). |

---

### `bitget/` — Bitget API SDK

A custom Python SDK for the Bitget exchange REST API with HMAC-SHA256 (and optional RSA) request signing.

| File | Description |
|---|---|
| **`client.py`** | Base HTTP client. Handles request signing (timestamp + method + path + body → HMAC-SHA256), header construction, and response parsing with error handling. |
| **`bitget_api.py`** | High-level API class extending `Client` with simple `get()` and `post()` methods. |
| **`consts.py`** | API constants: base URL (`https://api.bitget.com`), WebSocket URL, HTTP header keys, method constants, sign type configuration. |
| **`utils.py`** | Cryptographic utilities: HMAC-SHA256 signing, RSA signing, timestamp generation, query string building, header construction. |
| **`exceptions.py`** | Custom exceptions: `BitgetAPIException` (API errors with code/message), `BitgetRequestException` (invalid responses), `BitgetParamsException` (parameter validation). |
| **`v2/mix/order_api.py`** | Futures order API: place/cancel orders, batch operations, order history, plan orders (TP/SL), copy trading endpoints. |
| **`v2/mix/market_api.py`** | Futures market data API (empty — uses base API directly). |
| **`v2/mix/account_api.py`** | Futures account API (empty — uses base API directly). |
| **`v2/spot/`** | Spot trading API modules (account, market, order, wallet). |
| **`v1/`** | Legacy v1 API modules for mix (futures) and spot trading. |
| **`ws/bitget_ws_client.py`** | WebSocket client for real-time data streaming. |

---

### Frontend Files

#### `templates/home.htm`
Single-page app with login form and dashboard. Dashboard includes fields for: Bitget API credentials, Telegram channel ID, stop-loss %, TP mode, TP levels (4 targets), TP quantity distribution, risk %, leverage, margin mode, bot status, min balance, order mode, blacklist keywords, and a multi-user management list (admin only).

#### `static/home.js`
jQuery-based frontend logic: login flow, loading/saving bot configuration via AJAX, admin user list management (add/delete sub-users), toggle between login and dashboard views.

#### `static/home.css`
Dark-themed UI styling with animated fade-in, styled form inputs, user list with delete buttons, and responsive container layout.

---

### Configuration Files

| File | Description |
|---|---|
| `.env` | Environment variables: `GPT_API_KEY` (OpenAI), `TOKEN` (Telegram bot token). |
| `config.json` | Admin configuration (created at runtime): API keys, trading parameters, user list, bot status. |
| `{userId}.json` | Per-user configuration files (auto-created when admin adds sub-users). |

---

## Dependencies

| Package | Purpose |
|---|---|
| `flask` | Web framework for the dashboard |
| `python-telegram-bot` | Telegram bot API for receiving channel signals |
| `openai` | GPT-4 Vision API for signal image analysis |
| `requests` | HTTP client for Telegram notifications & Bitget SDK |
| `python-dotenv` | Environment variable loading from `.env` |
| `pycryptodome` | HMAC-SHA256 and RSA signing for Bitget API authentication |

**Python version:** 3.10+

---

## Setup

1. **Clone the repository:**
   ```bash
   git clone https://github.com/<your-username>/mactrades.git
   cd mactrades
   ```

2. **Create and activate a virtual environment:**
   ```bash
   python -m venv venv
   source venv/bin/activate        # Linux/macOS
   venv\Scripts\activate           # Windows
   ```

3. **Install dependencies:**
   ```bash
   pip install flask python-telegram-bot openai requests python-dotenv pycryptodome
   ```

4. **Configure environment variables:**

   Create a `.env` file:
   ```
   GPT_API_KEY=your_openai_api_key
   TOKEN=your_telegram_bot_token
   ```

5. **Create the admin config file** (`config.json`):
   ```json
   {
     "my_usr_id": "admin",
     "my_pwd": "your_password",
     "api_key": "your_bitget_api_key",
     "api_sec": "your_bitget_api_secret",
     "api_passphrase": "your_bitget_passphrase",
     "stop_loss": "2",
     "risk": "5%",
     "tp_mode": "even",
     "tp_per": ["2", "4", "6", "8"],
     "tp_qty_per": ["25", "25", "25", "25"],
     "margin_mode": "crossed",
     "lev": "10",
     "min_bal": "50",
     "order_mode": "limit",
     "tg_id": "-100xxxxxxxxxx",
     "blacklist_keywords": "",
     "bot_stat": "off",
     "users": []
   }
   ```

6. **Set up the Telegram bot:**
   - Create a bot via [@BotFather](https://t.me/BotFather)
   - Add the bot as an admin to the signal channel
   - Use the bot token in your `.env` file

---

## Usage

**1. Start the Telegram signal listener (main bot):**
```bash
python GptAnalyzer.py
```
Monitors configured Telegram channels. When a signal with an image is posted, GPT-4 Vision extracts trade parameters and automatically opens positions on Bitget.

**2. Start the web dashboard:**
```bash
python app.py
```
Runs on `http://0.0.0.0:8000`. Log in as admin to configure bot settings, API keys, and manage sub-users.

---

## Dashboard

The web dashboard provides:

- **API Configuration**: Bitget API key, secret, and passphrase
- **Telegram Channel ID**: Which channel to monitor for signals
- **Trading Parameters**: Stop-loss %, risk %, leverage, margin mode (crossed/isolated)
- **Take-Profit Settings**: TP mode (even/custom), up to 4 TP levels with quantity distribution
- **Bot Control**: Enable/disable the bot, set minimum balance threshold
- **Blacklist Keywords**: Comma-separated words to filter out unwanted signals
- **Multi-User Management** (admin only): Add/remove sub-users with independent configurations
