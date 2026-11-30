# BoliHisab

BoliHisab is a voice-first udhaar khata for Indian kirana shops. It maintains customers and permanent credit/repayment history in SQLite, calculates balances from transactions, and requires explicit confirmation before saving a transaction.

Project Links

- Live Demo URL:  https://bolihisab.onrender.com/
- Demo Video (YouTube): https://youtu.be/GdAoz3J0MJw⁠

## Features

- Database-backed dashboard
- Customer creation, search, profiles, and balances
- Credit and repayment transactions
- Confirmation showing previous and updated balance
- Transaction history and filters
- Browser Web Speech API support for Hindi and English
- Manual text-command fallback
- Duplicate customer and duplicate submission protection
- Oversized repayment validation
- Responsive desktop and mobile interface
- Docker Compose deployment with persistent SQLite volume

## Technology

- Python Flask
- SQLite
- HTML5, CSS3, JavaScript
- Browser Web Speech API
- Docker and Docker Compose

## Run locally

Requirements: Python 3.11 or newer and pip.

```powershell
python -m pip install -r requirements.txt
python app.py
```

Open http://localhost:3000.

No API key or `.env` file is required. The SQLite database is stored at `instance/bolihisab.db` by default.

## Run with Docker

```powershell
docker compose up --build
```

Open http://localhost:3000. Docker Compose stores SQLite data in the `bolihisab_data` named volume.

## Tests

```powershell
python -m pytest -q
```

The tests use isolated temporary SQLite databases and do not overwrite the working ledger.

## Voice usage

Supported Chrome and Edge browser builds may use the Web Speech API. Allow microphone access and choose English or Hindi. Recognition availability, permission handling, and accuracy vary by browser and device.

Voice Command Demonstration

Try these voice commands in BoliHisab:

1. "Create a customer account named Anshuman Gatla."
2. "Anshuman Gatla ko paanch sau rupaye udhaar do."
3. "How much does Rohit Sharma owe?"
4. "Anshuman Gatla ne do sau rupaye wapas diye."
5. "How much does Anshuman Gatla owe?"
6. "Create a new customer account named Rohit Verma."
7. "Show pending customers."

- `Ramesh ne 100 rupaye diye`

The text command field is always available.

## Two-way voice assistant

On supported Chrome or Edge browsers, BoliHisab shows a conversation history, speaks assistant replies, asks for confirmation, and accepts spoken `Haan` or `Yes` to save and `Nahi` or `No` to cancel. It also supports English and Hindi balance, daily-summary and pending-customer queries.

Browser SpeechRecognition and speechSynthesis are not identical to Siri or a paid AI assistant. Recognition accuracy, language, network availability and microphone support vary. The manual typing fallback performs the same confirmed financial workflow.

## Real conversational AI

BoliHisab can use an OpenAI-compatible chat-completions API for Hindi, English and Hinglish intent understanding. Set `OPENAI_API_KEY` before starting:

```powershell
$env:OPENAI_API_KEY='your-api-key'
$env:OPENAI_MODEL='gpt-4o-mini'
python app.py
```

Optional: set `OPENAI_BASE_URL` for an OpenAI-compatible provider. The browser never receives the API key. No key is hardcoded.

If no key is configured, the app clearly reports `ai_available: false` and uses the existing local command parser as a fallback. AI failures never execute financial changes automatically.

## Data model

- `customers`: id, name, phone, created_at
- `transactions`: id, customer_id, credit/repayment type, integer amount in paise, description, request id, created_at

Balances are calculated from transaction history. The application uses SQLite transactions and unique idempotency keys to reduce duplicate writes. Repayments above an account’s outstanding balance are rejected.

## Project structure

```text
app.py
config.py
database.py
requirements.txt
Dockerfile
docker-compose.yml
templates/
static/css/style.css
static/js/app.js
static/js/voice.js
tests/test_app.py
submission/
```

## Known limitations

- Voice recognition is browser-dependent and may not support every Indian accent or phrase.
- The application does not perform reverse correction entries or export statements yet.
- A single SQLite database is suitable for a local shop or demo, not distributed multi-server deployment.
- Browser speech synthesis availability also varies.


## Screenshots

## Application Screenshots

### 1. Dashboard
![Dashboard](screenshots/dashboard.png)

### 2. Customer Creation
![Customer Creation](screenshots/customer-creation.png)

### 3. Existing Customer Account
![Existing Customer Account](screenshots/existing-customer-account.png)

### 4. Credit Transaction
![Credit Transaction](screenshots/credit-transaction.png)

### 5. Repayment Transaction
![Repayment Transaction](screenshots/repayment-transaction.png)

### 6. Customer List
![Customer List](screenshots/customer-list.png)

### 7. Customer Ledger
![Customer Ledger](screenshots/customer-ledger.png)

### 8. Filtered Customer Ledger
![Filtered Customer Ledger](screenshots/customer-ledger-filtered.png)
