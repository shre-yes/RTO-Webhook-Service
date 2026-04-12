# RTO Webhook → Telegram Notifier

Receives carrier delivery-failure webhook events and sends structured RTO alerts to a Telegram channel.

## Table of Contents
- [About the Project](#about-the-project)
- [Features](#features)
- [Tech Stack](#tech-stack)
- [Installation](#installation)
- [Usage](#usage)
- [Video Demo](#video-demo)
- [Project Structure](#project-structure)
- [Approach & Challenges](#approach--challenges)
- [Testing](#testing)
- [Future Improvements](#future-improvements)
- [License](license)


## About the Project
Receives carrier delivery-failure webhook events and sends structured RTO alerts to a Telegram channel. Built with FastAPI + Pydantic + httpx.

**Problem Statement:**
Delivery failures and Return-to-Origin (RTO) events are a massive challenge for e-commerce brands, often leading to significant logistical costs. Currently, carrier updates are buried in dashboards or delayed. This project aims to bridge that gap by instantly routing webhook events to a dedicated Telegram channel, enabling support teams to quickly action RTO alerts (e.g., calling the customer) before the package is returned.

## Features
- **Async Webhook Processing**: Fast and reliable webhook ingestion.
- **Telegram Integration**: Instant, structured formatting of alerts sent to a designated Chat or Group.
- **Security Validations**: Supports webhook HMAC signature validation (`X-Webhook-Signature`).
- **Data Validation**: Strict Pydantic models to ensure payload integrity.
- **Local Tunnelling Support**: Configured to work seamlessly with `ngrok` for real-time webhooks during development.

## Tech Stack
| Component | Technology |
| :--- | :--- |
| **Language** | Python 3.10+ |
| **Framework** | FastAPI |
| **Data Validation** | Pydantic v2 |
| **Async HTTP** | `httpx` |
| **Env Management** | `python-dotenv` |
| **Logging** | Native `logging` library |
| **Exposure** | `ngrok` |

## Installation

### 1. Clone the project
```bash
git clone https://github.com/shre-yes/RTO-Webhook-Service
cd rto-webhook-service
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Create a Telegram Bot
1. Open Telegram and search for **@BotFather**.
2. Send `/newbot` and follow the prompts to name your bot.
3. Copy the **API token** (looks like `7123456789:AAG...`).

### 3. Get your Chat ID
1. Create a new Telegram group (e.g. "RTO Alerts") and add your bot as admin, **or** start a private DM with the bot.
2. Send any message to the chat.
3. Visit `https://api.telegram.org/bot<YOUR_TOKEN>/getUpdates` in a browser.
4. Find `"chat": {"id": -100xxxxxxxxxx}` — that's your Chat ID.
   - Group/channel IDs are negative and start with `-100`.
   - Your personal DM ID is a positive integer.

### 4. Configure environment
```bash
cp .env.example .env
# Edit .env and fill in TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID
```

## Usage

### 1. Start the Server
```bash
uvicorn main:app --reload --port 8000
```
The service will listen at `http://localhost:8000`.

### 2. Expose to the internet with ngrok (for real carrier webhooks)
```bash
# Install ngrok: https://ngrok.com/download
ngrok http 8000
```
ngrok prints a public URL something like `https://abc123.ngrok-free.app`.
Register this URL + `/webhook` as your carrier's webhook endpoint:
```
https://abc123.ngrok-free.app/webhook
```

### 3. Telegram Alert Format Examples
```
📦 RTO Initiated — AWB FX2948201 (BoAt | ₹3,200)
   Reason: Customer unavailable (Attempt 2/3)
   📋 Action needed: Schedule re-attempt or return to shelf.
```
On final attempt:
```
📦 RTO Initiated — AWB DL9001234 (Noise | ₹8,751)
   Reason: Wrong address (Attempt 3/3)
   📍 City: Delhi
   🚨 Final attempt reached — initiate RTO return-to-shelf now.
```

### 4. Payload Schema Reference
| Field          | Type    | Required | Notes                                    |
|----------------|---------|----------|------------------------------------------|
| `awb`          | string  | ✅        | Tracking number, normalised to uppercase |
| `reason`       | enum    | ✅        | See valid reason codes below             |
| `attempt`      | int     | ✅        | 1–5                                      |
| `client`       | string  | ✅        | Brand / merchant name                    |
| `value`        | float   | ✅        | Order value in INR, must be > 0          |
| `city`         | string  | ❌        | Last-mile city (shown in alert if set)   |
| `pincode`      | string  | ❌        | Delivery pincode                         |
| `max_attempts` | int     | ❌        | Default: 3. Final-attempt logic uses it. |

**Valid reason codes:** `customer_unavailable` · `wrong_address` · `refused_delivery` · `access_issue` · `damaged_in_transit` · `weather_disruption` · `other`

### 5. HTTP Status Codes
| Code | Meaning                                                    |
|------|------------------------------------------------------------|
| 200  | Alert delivered to Telegram                               |
| 401  | Invalid / missing `X-Webhook-Signature` header            |
| 405  | Wrong HTTP method (only POST is accepted)                  |
| 422  | Payload validation error — response includes field paths  |
| 500  | Telegram delivery failed after all retries                |

### 6. Security (Production Hardening)
Set `WEBHOOK_SECRET` in your `.env`. The service will then require carriers to send:
```
X-Webhook-Signature: sha256=<hmac_hex>
```
where the HMAC is computed over the raw request body using your shared secret.

## Project Structure
```text
rto-webhook-service/
├── main.py                # FastAPI app, routes, middleware
├── models.py              # Pydantic payload models
├── telegram_notifier.py   # Telegram Bot API client with retry
├── config.py              # Settings from environment variables
├── test_webhook.py        # Unit + integration tests (pytest)
├── smoke_test.py          # Manual end-to-end test runner
├── requirements.txt
├── .env.example
└── README.md
```

## Video Demo

[Watch Demo](https://github.com/shre-yes/RTO-Webhook-Service/releases/download/v.1.0/RTO.webhook-notifier.mp4)


## Approach & Challenges
**Approach:** We chose FastAPI for its built-in Pydantic validation and fast async capabilities. Telegram was chosen over Slack or email for cost-efficiency and instant delivery push notifications on mobile devices, ensuring support agents address issues faster.  
**Challenges:** Handling webhook latency gracefully without backing up the carrier API was solved using background tasks or async concurrent HTTP requests. Ensuring secure secret management and signature validation to avoid fake webhook invocations was another primary focus.

## Testing

### Run the test-bench (requires running server + real Telegram token)
```bash
# Local
python test-bench.py

# Against ngrok URL
python test-bench.py --url https://abc123.ngrok-free.app
```

### 🌐 Manual testing with ReqBin (Browser-based)

If you prefer a UI-based testing tool without installing anything, use [ReqBin](https://reqbin.com/):

1. **Method**: Set to `POST`.
2. **URL**: 
   - `https://your-ngrok-id.ngrok-free.app/webhook`
3. **Headers**:
   - `Content-Type: application/json`
   - `X-Webhook-Signature`: `sha256=<your-hmac-hex>` (Required *only* if `WEBHOOK_SECRET` is enabled in `.env`, skip this for testing purpose)
4. **Body (JSON)**:
   ```json
   {
     "awb": "FX2948201",
     "reason": "customer_unavailable",
     "attempt": 2,
     "client": "BoAt",
     "value": 3200,
     "city": "Bengaluru", 
     "pincode": "5600xx", 
     "max_attempts": 5
   }
   ```
5. **Send**: Click **Send** and check your Telegram for the alert!


Expected response:
```json
{
  "status": "success",
  "message": "RTO alert delivered to Telegram.",
  "awb": "FX2948201"
}
```

## Future Improvements
- Build an internal dashboard showing analytics for RTO reasons and specific carriers.
- Expand platform support to Slack or WhatsApp Business API.

## 📝 License
Distributed under the MIT License. See `LICENSE` for more information.
