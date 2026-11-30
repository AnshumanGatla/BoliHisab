import json
import re
import time
import uuid
import urllib.error
import urllib.request
from decimal import Decimal, ROUND_HALF_UP

from flask import Flask, abort, jsonify, render_template, request, session

from config import (DATABASE, OPENAI_API_KEY, OPENAI_BASE_URL, OPENAI_MODEL,
                    SECRET_KEY)
from database import db_session, init_db

app = Flask(__name__)
app.config["SECRET_KEY"] = SECRET_KEY
app.config["MAX_CONTENT_LENGTH"] = 64 * 1024
init_db(DATABASE)


def api_json():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def error(message, status=400):
    return jsonify({"error": message}), status


def paise_from_text(text):
    match = re.search(r"(?:₹|rs\.?)?\s*(\d+(?:\.\d{1,2})?)", str(text), re.I)
    if not match:
        return None
    rupees = Decimal(match.group(1))
    if rupees <= 0:
        return None
    return int((rupees * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def get_balance(db, customer_id):
    row = db.execute("""
        SELECT COALESCE(SUM(CASE WHEN transaction_type='credit'
                              THEN amount_paise ELSE -amount_paise END), 0) AS balance
        FROM transactions WHERE customer_id=?
    """, (customer_id,)).fetchone()
    return row["balance"]


def find_customer(name):
    clean = re.sub(r"[^\w\s]", "", str(name), flags=re.UNICODE).strip().casefold()
    if not clean:
        return None
    with db_session(DATABASE) as db:
        rows = db.execute("SELECT * FROM customers ORDER BY name").fetchall()
    for row in rows:
        candidate = re.sub(r"[^\w\s]", "", row["name"], flags=re.UNICODE).strip().casefold()
        if candidate == clean:
            return dict(row)
    for row in rows:
        candidate = re.sub(r"[^\w\s]", "", row["name"], flags=re.UNICODE).strip().casefold()
        if clean in candidate or candidate in clean:
            return dict(row)
    return None


def parse_command(text):
    text = re.sub(r"\s+", " ", str(text).strip())
    lowered = text.lower()
    if not text:
        return {"error": "Please enter or speak a command."}

    if any(w in lowered for w in ("daily summary", "today's summary", "todays summary", "aaj ka", "aaj ki")):
        return {"intent": "daily_summary"}
    if any(w in lowered for w in ("pending customers", "baaki wale", "baki wale", "outstanding customers")):
        return {"intent": "pending_customers"}

    balance_check = any(w in lowered for w in ("how much", "kitna", "baaki", "baki", "owe", "pending"))
    if balance_check:
        possible = re.sub(r"(?i)\b(how much|does|do|owe|is|his|her|their|kitna|udhaar|hai|baaki|baki|rupaye|rupees|rs|\₹)\b", " ", text)
        name = re.sub(r"\d+(?:\.\d{1,2})?", "", possible)
        name = re.sub(r"\s+", " ", name).strip(" ,.-")
        if not name:
            return {"error": "I could not identify a customer name."}
        return {"intent": "balance", "customer_name": name}

    amount = paise_from_text(text)
    if amount is None:
        return {"error": "No valid positive amount was found."}

    repayment = any(w in lowered for w in ("paid", "payment", "gave", "diye", "diya", "jama", "repay", "chukaya", "chukaye"))
    words = (r"\b(add|give|giving|to|for|rupees?|rupaye|rupae|rs|paid|payment|gave|"
             r"diye|diya|jama|repay|credit|udhaar|likho|ne|ko|kaan|naam|ke)\b")
    possible = re.sub(words, " ", text, flags=re.I)
    name = re.sub(r"\d+(?:\.\d{1,2})?", "", possible)
    name = re.sub(r"\s+", " ", name).strip(" ,.-")
    if not name:
        return {"error": "I could not identify a customer name."}
    return {"intent": "transaction", "customer_name": name,
            "amount_paise": amount,
            "transaction_type": "repayment" if repayment else "credit"}


@app.before_request
def start_request_timer():
    request._started_at = time.perf_counter()


@app.after_request
def security_headers(response):
    started = getattr(request, "_started_at", time.perf_counter())
    response.headers["Server-Timing"] = "app;dur=" + str(round((time.perf_counter() - started) * 1000, 2))
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Content-Security-Policy"] = "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; media-src 'self'"
    return response


@app.template_filter("rupees")
def format_rupees(paise):
    paise = int(paise or 0)
    sign = "-" if paise < 0 else ""
    rupees, fraction = divmod(abs(paise), 100)
    return sign + "₹{:,.2f}".format(rupees + fraction / 100)


@app.route("/")
def dashboard():
    with db_session(DATABASE) as db:
        customer_count = db.execute("SELECT COUNT(*) FROM customers").fetchone()[0]
        transaction_count = db.execute("SELECT COUNT(*) FROM transactions").fetchone()[0]
        total = db.execute("""
            SELECT COALESCE(SUM(CASE WHEN transaction_type='credit'
                                     THEN amount_paise ELSE -amount_paise END), 0)
            FROM transactions
        """).fetchone()[0]
        today = db.execute("SELECT COUNT(*) FROM transactions WHERE date(created_at)=date('now','localtime')").fetchone()[0]
        recent = db.execute("""
            SELECT t.*, c.name FROM transactions t
            JOIN customers c ON c.id=t.customer_id
            ORDER BY t.created_at DESC, t.id DESC LIMIT 8
        """).fetchall()
        outstanding = db.execute("""
            SELECT c.id,c.name,c.phone,
            COALESCE(SUM(CASE WHEN t.transaction_type='credit'
                               THEN t.amount_paise ELSE -t.amount_paise END),0) AS balance
            FROM customers c LEFT JOIN transactions t ON t.customer_id=c.id
            GROUP BY c.id HAVING balance>0 ORDER BY balance DESC LIMIT 8
        """).fetchall()
    return render_template("dashboard.html", total=total, customers=customer_count,
                           transactions=transaction_count, today=today,
                           recent=recent, outstanding=outstanding)


@app.route("/customers")
def customers_page():
    query = request.args.get("q", "").strip()
    with db_session(DATABASE) as db:
        if query:
            rows = db.execute("""
                SELECT c.*, COALESCE(SUM(CASE WHEN t.transaction_type='credit'
                    THEN t.amount_paise ELSE -t.amount_paise END),0) AS balance
                FROM customers c LEFT JOIN transactions t ON t.customer_id=c.id
                WHERE c.name LIKE ? OR c.phone LIKE ?
                GROUP BY c.id ORDER BY c.name
            """, (f"%{query}%", f"%{query}%")).fetchall()
        else:
            rows = db.execute("""
                SELECT c.*, COALESCE(SUM(CASE WHEN t.transaction_type='credit'
                    THEN t.amount_paise ELSE -t.amount_paise END),0) AS balance
                FROM customers c LEFT JOIN transactions t ON t.customer_id=c.id
                GROUP BY c.id ORDER BY c.name
            """).fetchall()
    return render_template("customers.html", customers=rows, query=query)


@app.route("/customers/<int:customer_id>")
def customer_detail(customer_id):
    with db_session(DATABASE) as db:
        customer = db.execute("SELECT * FROM customers WHERE id=?", (customer_id,)).fetchone()
        if not customer:
            abort(404)
        history = db.execute("SELECT * FROM transactions WHERE customer_id=? ORDER BY created_at DESC,id DESC", (customer_id,)).fetchall()
        credit = db.execute("SELECT COALESCE(SUM(amount_paise),0) FROM transactions WHERE customer_id=? AND transaction_type='credit'", (customer_id,)).fetchone()[0]
        repayment = db.execute("SELECT COALESCE(SUM(amount_paise),0) FROM transactions WHERE customer_id=? AND transaction_type='repayment'", (customer_id,)).fetchone()[0]
        balance = credit - repayment
    return render_template("customer_detail.html", customer=customer, history=history,
                           credit=credit, repayment=repayment, balance=balance)


@app.route("/transactions")
def transactions_page():
    customer_id = request.args.get("customer", "").strip()
    transaction_type = request.args.get("type", "").strip()
    date_filter = request.args.get("date", "").strip()
    clauses, params = [], []
    if customer_id.isdigit():
        clauses.append("t.customer_id=?")
        params.append(int(customer_id))
    if transaction_type in ("credit", "repayment"):
        clauses.append("t.transaction_type=?")
        params.append(transaction_type)
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", date_filter):
        clauses.append("date(t.created_at)=?")
        params.append(date_filter)
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    with db_session(DATABASE) as db:
        rows = db.execute("SELECT t.*,c.name FROM transactions t JOIN customers c ON c.id=t.customer_id" + where + " ORDER BY t.created_at DESC,t.id DESC", params).fetchall()
        customers = db.execute("SELECT id,name FROM customers ORDER BY name").fetchall()
    return render_template("transactions.html", transactions=rows, customers=customers,
                           selected_customer=customer_id, selected_type=transaction_type,
                           selected_date=date_filter)


@app.route("/api/health")
def health():
    try:
        with db_session(DATABASE) as db:
            db.execute("SELECT 1")
        return jsonify({"status":"ok","database":"connected"})
    except Exception:
        return jsonify({"status":"error","database":"unavailable"}), 503


@app.route("/api/customers", methods=["POST"])
def create_customer_api():
    data = api_json()
    name = re.sub(r"\s+", " ", str(data.get("name", "")).strip())
    phone = str(data.get("phone", "") or "")
    if not name or len(name) > 100:
        return error("Enter a valid customer name (maximum 100 characters).")
    if phone and not re.fullmatch(r"[6-9][0-9]{9}", phone):
        return error("Phone number must contain exactly 10 digits and start with 6, 7, 8, or 9.")
    with db_session(DATABASE) as db:
        existing = db.execute("SELECT * FROM customers WHERE lower(trim(name))=?", (name.casefold(),)).fetchone()
        if existing:
            return jsonify({"customer":dict(existing),"duplicate":True})
        cursor = db.execute("INSERT INTO customers(name,phone) VALUES (?,?)", (name, phone))
        customer = db.execute("SELECT * FROM customers WHERE id=?", (cursor.lastrowid,)).fetchone()
    return jsonify({"customer":dict(customer),"duplicate":False}), 201


@app.route("/api/customers")
def list_customers_api():
    query = request.args.get("q", "").strip()
    with db_session(DATABASE) as db:
        if query:
            rows = db.execute("SELECT * FROM customers WHERE name LIKE ? OR phone LIKE ? ORDER BY name", (f"%{query}%", f"%{query}%")).fetchall()
        else:
            rows = db.execute("SELECT * FROM customers ORDER BY name").fetchall()
    return jsonify({"customers":[dict(row) for row in rows]})


@app.route("/api/interpret", methods=["POST"])
def interpret():
    parsed = parse_command(api_json().get("text", ""))
    if "error" in parsed:
        return error(parsed["error"])

    intent = parsed["intent"]
    if intent == "daily_summary":
        with db_session(DATABASE) as db:
            row = db.execute("""
                SELECT COUNT(*) AS count,
                COALESCE(SUM(CASE WHEN transaction_type='credit' THEN amount_paise ELSE 0 END),0) AS credit,
                COALESCE(SUM(CASE WHEN transaction_type='repayment' THEN amount_paise ELSE 0 END),0) AS repayment
                FROM transactions WHERE date(created_at)=date('now','localtime')
            """).fetchone()
        return jsonify({"intent":"daily_summary","count":row["count"],"credit_paise":row["credit"],"repayment_paise":row["repayment"]})

    if intent == "pending_customers":
        with db_session(DATABASE) as db:
            rows = db.execute("""
                SELECT c.id,c.name,
                COALESCE(SUM(CASE WHEN t.transaction_type='credit' THEN t.amount_paise ELSE -t.amount_paise END),0) AS balance
                FROM customers c JOIN transactions t ON t.customer_id=c.id
                GROUP BY c.id HAVING balance>0 ORDER BY balance DESC LIMIT 10
            """).fetchall()
        return jsonify({"intent":"pending_customers","customers":[dict(row) for row in rows]})

    customer = find_customer(parsed["customer_name"])
    if not customer:
        return error("Unknown customer. Please create the customer or enter the exact name.", 404)
    with db_session(DATABASE) as db:
        previous = get_balance(db, customer["id"])
    if intent == "balance":
        return jsonify({"intent":"balance","customer":customer,"balance_paise":previous})

    updated = previous + parsed["amount_paise"] if parsed["transaction_type"] == "credit" else previous - parsed["amount_paise"]
    if parsed["transaction_type"] == "repayment" and parsed["amount_paise"] > previous:
        return error("Repayment is greater than the outstanding balance.")
    return jsonify({"intent":"transaction","customer":customer,"customer_name":customer["name"],
                    "transaction_type":parsed["transaction_type"],"amount_paise":parsed["amount_paise"],
                    "previous_balance_paise":previous,"updated_balance_paise":updated,
                    "confirmation_id":uuid.uuid4().hex})


@app.route("/api/transactions", methods=["POST"])
def add_transaction():
    data = api_json()
    customer_id = data.get("customer_id")
    transaction_type = data.get("transaction_type")
    amount_paise = data.get("amount_paise")
    request_id = str(data.get("request_id", "")).strip()
    if not isinstance(customer_id, int) or customer_id <= 0:
        return error("A valid customer is required.")
    if transaction_type not in ("credit", "repayment"):
        return error("Transaction type must be credit or repayment.")
    if not isinstance(amount_paise, int) or amount_paise <= 0 or amount_paise > 100000000:
        return error("Amount must be a positive amount in paise and within limits.")
    if len(request_id) > 128:
        return error("Invalid request identifier.")

    with db_session(DATABASE) as db:
        customer = db.execute("SELECT * FROM customers WHERE id=?", (customer_id,)).fetchone()
        if not customer:
            return error("Unknown customer.", 404)
        if request_id:
            duplicate = db.execute("SELECT * FROM transactions WHERE request_id=?", (request_id,)).fetchone()
            if duplicate:
                updated = get_balance(db, customer_id)
                previous = updated - (duplicate["amount_paise"] if duplicate["transaction_type"] == "credit" else -duplicate["amount_paise"])
                return jsonify({"duplicate":True,"transaction":dict(duplicate),"customer_name":customer["name"],"previous_balance_paise":previous,"updated_balance_paise":updated})
        previous = get_balance(db, customer_id)
        if transaction_type == "repayment" and amount_paise > previous:
            return error("Repayment is greater than the outstanding balance.")
        cursor = db.execute("INSERT INTO transactions(customer_id,transaction_type,amount_paise,description,request_id) VALUES (?,?,?,?,?)",
                            (customer_id, transaction_type, amount_paise,
                             "Credit recorded by shopkeeper" if transaction_type == "credit" else "Repayment received",
                             request_id or None))
        transaction = db.execute("SELECT * FROM transactions WHERE id=?", (cursor.lastrowid,)).fetchone()
        updated = get_balance(db, customer_id)
    return jsonify({"duplicate":False,"transaction":dict(transaction),"customer_name":customer["name"],
                    "previous_balance_paise":previous,"updated_balance_paise":updated}), 201


@app.route("/api/customers/<int:customer_id>/transactions")
def customer_transactions(customer_id):
    with db_session(DATABASE) as db:
        customer = db.execute("SELECT * FROM customers WHERE id=?", (customer_id,)).fetchone()
        if not customer:
            return error("Unknown customer.", 404)
        rows = db.execute("SELECT * FROM transactions WHERE customer_id=? ORDER BY created_at DESC,id DESC", (customer_id,)).fetchall()
        balance = get_balance(db, customer_id)
    return jsonify({"customer":dict(customer),"balance_paise":balance,"transactions":[dict(row) for row in rows]})


@app.route("/api/transactions")
def list_transactions_api():
    with db_session(DATABASE) as db:
        rows = db.execute("SELECT t.*,c.name FROM transactions t JOIN customers c ON c.id=t.customer_id ORDER BY t.created_at DESC,t.id DESC").fetchall()
    return jsonify({"transactions":[dict(row) for row in rows]})


@app.route("/api/ai/status")
def ai_status():
    return jsonify({"provider":"OpenAI-compatible","configured":bool(OPENAI_API_KEY),
                    "model":OPENAI_MODEL if OPENAI_API_KEY else None,"voice":"browser-native"})


def call_conversation_ai(text):
    if not OPENAI_API_KEY:
        return None, False
    with db_session(DATABASE) as db:
        names = [row["name"] for row in db.execute("SELECT name FROM customers ORDER BY name")]
    history = session.get("ai_history", [])[-8:]
    system = (
        "You are BoliHisab's Hindi/English/Hinglish ledger assistant. "
        "Return only JSON: intent, customer_name, amount_paise, transaction_type, response. "
        "intent must be create_customer, credit, repayment, balance, daily_summary, pending_customers, ask, cancel, greeting. "
        "Amounts are integer paise. Paid/payment/jama/diye means repayment; udhaar/credit/add means credit. "
        "Known customer names: " + json.dumps(names, ensure_ascii=False)
    )
    messages = [{"role":"system","content":system}] + history + [{"role":"user","content":text}]
    payload = {"model":OPENAI_MODEL,"temperature":0,"response_format":{"type":"json_object"},
               "messages":messages,"max_tokens":350}
    req = urllib.request.Request(OPENAI_BASE_URL + "/chat/completions",
                                 data=json.dumps(payload).encode(),
                                 headers={"Authorization":"Bearer "+OPENAI_API_KEY,
                                          "Content-Type":"application/json"},method="POST")
    try:
        with urllib.request.urlopen(req, timeout=12) as response:
            body = json.loads(response.read().decode())
        content = body["choices"][0]["message"]["content"]
        parsed = json.loads(content)
        session["ai_history"] = (history + [{"role":"user","content":text},{"role":"assistant","content":content}])[-8:]
        return parsed, True
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, KeyError, json.JSONDecodeError):
        return None, False


def fallback_ai(text):
    lowered = text.lower()
    if any(word in lowered for word in ("create", "naya customer", "naya grahak", "new customer", "account named")):
        name = re.sub(r"(?i)\b(create|a|new|customer|account|named|name|naya|grahak|khata|banao)\b", " ", text)
        name = re.sub(r"\s+", " ", name).strip(" ,.-")
        if name:
            return {"intent":"create_customer","customer_name":name,"response":"Should I create this customer?"}
        return {"intent":"ask","response":"Which customer's account should I create?"}

    parsed = parse_command(text)
    if "error" in parsed:
        return {"intent":"ask","response":parsed["error"]}
    if parsed["intent"] == "daily_summary":
        return {"intent":"daily_summary","response":"Here is today's summary."}
    if parsed["intent"] == "pending_customers":
        return {"intent":"pending_customers","response":"Here are the pending customers."}
    if parsed["intent"] == "balance":
        return {"intent":"balance","customer_name":parsed["customer_name"],"response":"I will check this balance."}
    return {"intent":parsed["transaction_type"],"customer_name":parsed["customer_name"],
            "amount_paise":parsed["amount_paise"],"transaction_type":parsed["transaction_type"],
            "response":"Should I confirm this transaction?"}


def confirm_pending(confirmed):
    pending = session.get("financial_pending")
    if not pending:
        return jsonify({"intent":"cancelled","message":"There is no pending action to confirm."})
    if not confirmed:
        session.pop("financial_pending", None)
        return jsonify({"intent":"cancelled","message":"Cancelled. Nothing was saved."})

    if pending["type"] == "create_customer":
        name = pending["name"]
        with db_session(DATABASE) as db:
            existing = db.execute("SELECT * FROM customers WHERE lower(trim(name))=?", (name.casefold(),)).fetchone()
            if existing:
                session.pop("financial_pending", None)
                return jsonify({"intent":"customer_created","duplicate":True,"customer":dict(existing),
                                "message":existing["name"]+" already has an account."})
            cursor = db.execute("INSERT INTO customers(name,phone) VALUES (?,?)", (name, ""))
            customer = db.execute("SELECT * FROM customers WHERE id=?", (cursor.lastrowid,)).fetchone()
        session.pop("financial_pending", None)
        return jsonify({"intent":"customer_created","duplicate":False,"customer":dict(customer),
                        "message":customer["name"]+"'s customer account has been created."})

    with db_session(DATABASE) as db:
        duplicate = db.execute("SELECT * FROM transactions WHERE request_id=?", (pending["request_id"],)).fetchone()
        if duplicate:
            updated = get_balance(db, pending["customer_id"])
            session.pop("financial_pending", None)
            return jsonify({"intent":"transaction_saved","duplicate":True,
                            "updated_balance_paise":updated,
                            "message":"This transaction was already saved. No duplicate entry was added."})
        customer = db.execute("SELECT * FROM customers WHERE id=?", (pending["customer_id"],)).fetchone()
        if not customer:
            session.pop("financial_pending", None)
            return error("Customer no longer exists. Nothing was saved.", 404)
        previous = get_balance(db, customer["id"])
        if pending["transaction_type"] == "repayment" and pending["amount_paise"] > previous:
            session.pop("financial_pending", None)
            return jsonify({"intent":"error","message":"Repayment is greater than the outstanding balance. Nothing was saved."})
        cursor = db.execute("INSERT INTO transactions(customer_id,transaction_type,amount_paise,description,request_id) VALUES (?,?,?,?,?)",
                            (customer["id"],pending["transaction_type"],pending["amount_paise"],
                             "Credit recorded by voice assistant" if pending["transaction_type"]=="credit" else "Repayment received by voice assistant",
                             pending["request_id"]))
        transaction = db.execute("SELECT * FROM transactions WHERE id=?", (cursor.lastrowid,)).fetchone()
        updated = get_balance(db, customer["id"])
    session.pop("financial_pending", None)
    return jsonify({"intent":"transaction_saved","duplicate":False,"transaction":dict(transaction),
                    "customer_name":customer["name"],"transaction_type":pending["transaction_type"],
                    "amount_paise":pending["amount_paise"],"previous_balance_paise":previous,
                    "updated_balance_paise":updated,
                    "message":"{} rupees successfully saved. Updated outstanding balance is ₹{:,.2f}.".format(pending["amount_paise"]/100,updated/100)})


@app.route("/api/ai/chat", methods=["POST"])
def ai_chat():
    text = str(api_json().get("text", "")).strip()[:500]
    if not text:
        return error("Please say or type a request.")

    lowered = text.lower()
    pending = session.get("financial_pending")
    if pending:
        if re.search(r"^(haan|ha|yes|ok|okay|confirm|save|theek hai|do it|kar do)$", lowered) or re.search(r"\b(haan|yes|confirm|save)\b", lowered):
            return confirm_pending(True)
        if re.search(r"^(nahi|na|no|cancel|rukho|mat karo|don't save|dont save)$", lowered) or re.search(r"\b(cancel|nahi|no)\b", lowered):
            return confirm_pending(False)

    ai, ai_available = call_conversation_ai(text)
    if not ai:
        ai = fallback_ai(text)
    intent = ai.get("intent", "ask")
    message = str(ai.get("response", "")).strip()

    if intent == "cancel":
        session.pop("financial_pending", None)
        return jsonify({"intent":"cancelled","message":"Cancelled. Nothing was saved.","ai_available":ai_available})

    if intent == "create_customer":
        name = re.sub(r"\s+", " ", str(ai.get("customer_name", "")).strip())[:100]
        if not name:
            return jsonify({"intent":"ask","message":"Which customer's account should I create?","ai_available":ai_available})
        with db_session(DATABASE) as db:
            existing = db.execute("SELECT * FROM customers WHERE lower(trim(name))=?", (name.casefold(),)).fetchone()
        if existing:
            return jsonify({"intent":"customer_exists","customer":dict(existing),
                            "message":existing["name"]+" already has an account.","ai_available":ai_available})
        session["financial_pending"]={"type":"create_customer","name":name,"request_id":uuid.uuid4().hex}
        return jsonify({"intent":"customer_confirmation","customer_name":name,
                        "message":"Should I create a customer account for {}?".format(name),"ai_available":ai_available})

    if intent == "balance":
        name = str(ai.get("customer_name", "")).strip()
        customer = find_customer(name)
        if not customer:
            return jsonify({"intent":"unknown_customer","message":"I could not find that customer. Please create the customer or say the exact name.","ai_available":ai_available})
        with db_session(DATABASE) as db:
            balance = get_balance(db, customer["id"])
        return jsonify({"intent":"balance","customer":customer,"balance_paise":balance,
                        "message":"{} ka outstanding balance ₹{:,.2f} hai.".format(customer["name"], balance/100),"ai_available":ai_available})

    if intent == "daily_summary":
        with db_session(DATABASE) as db:
            row = db.execute("SELECT COUNT(*) AS count,COALESCE(SUM(CASE WHEN transaction_type='credit' THEN amount_paise ELSE 0 END),0) AS credit,COALESCE(SUM(CASE WHEN transaction_type='repayment' THEN amount_paise ELSE 0 END),0) AS repayment FROM transactions WHERE date(created_at)=date('now','localtime')").fetchone()
        return jsonify({"intent":"daily_summary","count":row["count"],"credit_paise":row["credit"],"repayment_paise":row["repayment"],
                        "message":"Aaj {} transactions hain. Credit ₹{:,.2f} aur repayment ₹{:,.2f}.".format(row["count"],row["credit"]/100,row["repayment"]/100),"ai_available":ai_available})

    if intent == "pending_customers":
        with db_session(DATABASE) as db:
            rows = db.execute("SELECT c.id,c.name,COALESCE(SUM(CASE WHEN t.transaction_type='credit' THEN t.amount_paise ELSE -t.amount_paise END),0) AS balance FROM customers c JOIN transactions t ON t.customer_id=c.id GROUP BY c.id HAVING balance>0 ORDER BY balance DESC LIMIT 10").fetchall()
        customers = [dict(row) for row in rows]
        names = ". ".join("{} ₹{:,.2f}".format(row["name"],row["balance"]/100) for row in customers) if customers else "No pending customer"
        return jsonify({"intent":"pending_customers","customers":customers,"message":"Pending customers: "+names,"ai_available":ai_available})

    if intent in ("credit","repayment"):
        name = str(ai.get("customer_name", "")).strip()
        amount = ai.get("amount_paise")
        customer = find_customer(name) if name else None
        if not customer:
            return jsonify({"intent":"ask","message":"Please say the customer's exact name, or create the customer first.","ai_available":ai_available})
        if not isinstance(amount, int) or amount <= 0 or amount > 100000000:
            return jsonify({"intent":"ask","message":"How much should I record? Please say an amount in rupees.","ai_available":ai_available})
        with db_session(DATABASE) as db:
            previous = get_balance(db, customer["id"])
        if intent == "repayment" and amount > previous:
            return jsonify({"intent":"invalid_repayment","message":"This repayment is greater than the outstanding balance. Nothing was saved.","ai_available":ai_available})
        updated = previous + amount if intent == "credit" else previous - amount
        session["financial_pending"]={"type":"transaction","customer_id":customer["id"],"customer_name":customer["name"],
                                     "transaction_type":intent,"amount_paise":amount,
                                     "previous_balance_paise":previous,"updated_balance_paise":updated,
                                     "request_id":uuid.uuid4().hex}
        question = "Should I add ₹{:,.2f} credit to {}?".format(amount/100,customer["name"])
        if intent == "repayment":
            question = "Should I record ₹{:,.2f} repayment for {}?".format(amount/100,customer["name"])
        return jsonify({"intent":"transaction_confirmation","customer":customer,"customer_name":customer["name"],
                        "transaction_type":intent,"amount_paise":amount,"previous_balance_paise":previous,
                        "updated_balance_paise":updated,"message":question,"ai_available":ai_available})

    return jsonify({"intent":"ask","message":message or "How can I help with your khata?","ai_available":ai_available})


@app.route("/api/ai/confirm", methods=["POST"])
def ai_confirm():
    value = str(api_json().get("confirmed", "")).lower()
    confirmed = value in ("true","yes","haan","ha","confirm","save","ok","okay") or value is True
    return confirm_pending(confirmed)


@app.errorhandler(404)
def not_found(_error):
    return render_template("404.html"), 404


@app.errorhandler(413)
def too_large(_error):
    return error("Request is too large.", 413)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=3000)
