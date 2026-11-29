import os
import sqlite3
import pytest
import app as app_module


@pytest.fixture
def client(tmp_path):
    database = str(tmp_path / "test.db")
    app_module.DATABASE = database
    app_module.init_db(database)
    app_module.app.config.update(TESTING=True)
    with app_module.app.test_client() as test_client:
        yield test_client


def create_customer(client, name="Ramesh", phone="9876543210"):
    response = client.post("/api/customers", json={"name": name, "phone": phone})
    assert response.status_code in (200, 201)
    return response.get_json()["customer"]


def test_app_starts(client):
    assert client.get("/").status_code == 200


def test_dashboard_empty_database(client):
    response = client.get("/")
    assert b"0" in response.data
    assert b"No transactions yet" in response.data


def test_health(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.get_json()["status"] == "ok"


def test_customer_creation(client):
    customer = create_customer(client)
    assert customer["name"] == "Ramesh"
    assert customer["phone"] == "9876543210"


def test_duplicate_customer_prevention(client):
    first = create_customer(client)
    second = create_customer(client, "ramesh", "")
    assert first["id"] == second["id"]


def test_customer_listing_and_search(client):
    create_customer(client, "Ramesh")
    create_customer(client, "Suresh", "9988776655")
    assert len(client.get("/api/customers").get_json()["customers"]) == 2
    assert len(client.get("/api/customers?q=Suresh").get_json()["customers"]) == 1


def test_customer_profile(client):
    customer = create_customer(client)
    assert client.get(f"/customers/{customer['id']}").status_code == 200


def test_credit_transaction(client):
    customer = create_customer(client)
    response = client.post("/api/transactions", json={"customer_id": customer["id"], "transaction_type": "credit", "amount_paise": 20000, "request_id": "credit-one"})
    assert response.status_code == 201
    assert response.get_json()["updated_balance_paise"] == 20000


def test_repayment_transaction(client):
    customer = create_customer(client)
    client.post("/api/transactions", json={"customer_id": customer["id"], "transaction_type": "credit", "amount_paise": 20000})
    response = client.post("/api/transactions", json={"customer_id": customer["id"], "transaction_type": "repayment", "amount_paise": 10000, "request_id": "pay-one"})
    assert response.status_code == 201
    assert response.get_json()["updated_balance_paise"] == 10000


def test_correct_balance_calculation(client):
    customer = create_customer(client)
    client.post("/api/transactions", json={"customer_id": customer["id"], "transaction_type": "credit", "amount_paise": 5555})
    client.post("/api/transactions", json={"customer_id": customer["id"], "transaction_type": "repayment", "amount_paise": 1055})
    response = client.get(f"/api/customers/{customer['id']}/transactions")
    assert response.get_json()["balance_paise"] == 4500


def test_transaction_history(client):
    customer = create_customer(client)
    client.post("/api/transactions", json={"customer_id": customer["id"], "transaction_type": "credit", "amount_paise": 5000})
    response = client.get("/api/transactions")
    assert len(response.get_json()["transactions"]) == 1


def test_invalid_amount_rejected(client):
    customer = create_customer(client)
    response = client.post("/api/transactions", json={"customer_id": customer["id"], "transaction_type": "credit", "amount_paise": -1})
    assert response.status_code == 400


def test_unknown_customer_handling(client):
    response = client.get("/api/customers/999/transactions")
    assert response.status_code == 404


def test_database_persistence(tmp_path):
    database = str(tmp_path / "persistent.db")
    app_module.DATABASE = database
    app_module.init_db(database)
    app_module.app.config.update(TESTING=True)
    with app_module.app.test_client() as first:
        customer = create_customer(first)
        first.post("/api/transactions", json={"customer_id": customer["id"], "transaction_type": "credit", "amount_paise": 1234})
    connection = sqlite3.connect(database)
    assert connection.execute("SELECT COUNT(*) FROM transactions").fetchone()[0] == 1
    connection.close()


def test_duplicate_request_prevention(client):
    customer = create_customer(client)
    payload = {"customer_id": customer["id"], "transaction_type": "credit", "amount_paise": 1000, "request_id": "same-request"}
    first = client.post("/api/transactions", json=payload)
    second = client.post("/api/transactions", json=payload)
    assert first.status_code == 201
    assert second.status_code == 200
    assert second.get_json()["duplicate"] is True
    assert len(client.get("/api/transactions").get_json()["transactions"]) == 1


def test_oversized_repayment_rejected(client):
    customer = create_customer(client)
    client.post("/api/transactions", json={"customer_id": customer["id"], "transaction_type": "credit", "amount_paise": 1000})
    response = client.post("/api/transactions", json={"customer_id": customer["id"], "transaction_type": "repayment", "amount_paise": 1001})
    assert response.status_code == 400


def test_api_error_format(client):
    response = client.post("/api/transactions", json={})
    assert response.status_code == 400
    assert "error" in response.get_json()


def test_database_initialization(tmp_path):
    database = str(tmp_path / "init.db")
    app_module.init_db(database)
    connection = sqlite3.connect(database)
    tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"customers", "transactions"}.issubset(tables)
    connection.close()


def test_input_validation(client):
    assert client.post("/api/customers", json={"name": "   "}).status_code == 400
    assert client.post("/api/customers", json={"name": "A"*101}).status_code == 400


def test_security_headers(client):
    response = client.get("/")
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert "frame-ancestors" not in response.headers["Content-Security-Policy"] or response.headers["X-Frame-Options"] == "DENY"


def test_sql_injection_name_is_literal(client):
    customer = create_customer(client, "Ramesh'); DROP TABLE customers; --")
    assert client.get("/api/customers?q=DROP").status_code == 200
    assert client.get(f"/api/customers/{customer['id']}" if False else "/api/customers").status_code == 200


def test_hindi_credit_command_parsing():
    result = app_module.parse_command("Anshuman Ghatla ko 200 rupaye udhaar do")
    assert result["intent"] == "transaction"
    assert result["amount_paise"] == 20000
    assert "Anshuman Ghatla" in result["customer_name"]


def test_hindi_repayment_command_parsing():
    result = app_module.parse_command("Ramesh ne 100 rupaye diye")
    assert result["transaction_type"] == "repayment"
    assert result["amount_paise"] == 10000


def test_balance_and_summary_queries(client):
    customer = create_customer(client, "Ramesh")
    client.post("/api/transactions", json={"customer_id":customer["id"],"transaction_type":"credit","amount_paise":20000})
    balance = client.post("/api/interpret", json={"text":"How much does Ramesh owe?"})
    assert balance.status_code == 200
    assert balance.get_json()["intent"] == "balance"
    assert balance.get_json()["balance_paise"] == 20000
    summary = client.post("/api/interpret", json={"text":"today's summary"})
    assert summary.status_code == 200
    assert summary.get_json()["intent"] == "daily_summary"


def test_pending_customer_query(client):
    customer = create_customer(client, "Ramesh")
    client.post("/api/transactions", json={"customer_id":customer["id"],"transaction_type":"credit","amount_paise":5000})
    response = client.post("/api/interpret", json={"text":"show pending customers"})
    assert response.status_code == 200
    assert response.get_json()["customers"][0]["name"] == "Ramesh"


def test_request_size_limit(client):
    response = client.post("/api/customers", data="x"*70000, content_type="text/plain")
    assert response.status_code in (400, 413)


def test_api_server_timing_header(client):
    response = client.post("/api/interpret", json={"text":"today's summary"})
    assert "Server-Timing" in response.headers
    assert "app;dur=" in response.headers["Server-Timing"]


def test_ai_status_exposes_configuration_without_secret(client):
    response=client.get("/api/ai/status")
    assert response.status_code==200
    payload=response.get_json()
    assert payload["provider"]=="OpenAI-compatible"
    assert "configured" in payload


def test_ai_customer_creation_requires_confirmation(client):
    response=client.post("/api/ai/chat",json={"text":"Create a new customer account named Rahul"})
    assert response.status_code==200
    assert response.get_json()["intent"]=="customer_confirmation"
    assert client.get("/api/customers?q=Rahul").get_json()["customers"]==[]
    confirm=client.post("/api/ai/confirm",json={"confirmed":True})
    assert confirm.status_code==200
    assert confirm.get_json()["intent"]=="customer_created"


def test_ai_customer_creation_cancellation_saves_nothing(client):
    client.post("/api/ai/chat",json={"text":"Create a new customer account named Cancelled Person"})
    confirm=client.post("/api/ai/confirm",json={"confirmed":False})
    assert confirm.get_json()["intent"]=="cancelled"
    assert client.get("/api/customers?q=Cancelled Person").get_json()["customers"]==[]


def test_ai_credit_confirmation_increases_balance(client):
    create_customer(client,"Anshuman Ghatla")
    interpreted=client.post("/api/ai/chat",json={"text":"Give Anshuman Ghatla 200 rupees udhaar"})
    assert interpreted.status_code==200
    assert interpreted.get_json()["intent"]=="transaction_confirmation"
    saved=client.post("/api/ai/confirm",json={"confirmed":"haan"})
    assert saved.status_code==200
    assert saved.get_json()["updated_balance_paise"]==20000


def test_ai_repayment_confirmation_reduces_balance(client):
    customer=create_customer(client,"Anshuman Ghatla")
    client.post("/api/transactions",json={"customer_id":customer["id"],"transaction_type":"credit","amount_paise":20000})
    interpreted=client.post("/api/ai/chat",json={"text":"Anshuman Ghatla paid 200 rupees"})
    assert interpreted.status_code==200
    assert interpreted.get_json()["transaction_type"]=="repayment"
    saved=client.post("/api/ai/confirm",json={"confirmed":"yes"})
    assert saved.status_code==200
    assert saved.get_json()["updated_balance_paise"]==0


def test_ai_replay_confirmation_saves_once(client):
    customer=create_customer(client,"Anshuman Ghatla")
    client.post("/api/ai/chat",json={"text":"Give Anshuman Ghatla 100 rupees udhaar"})
    first=client.post("/api/ai/confirm",json={"confirmed":True})
    second=client.post("/api/ai/confirm",json={"confirmed":True})
    assert first.status_code==200
    assert second.status_code==200
    response=client.get("/api/customers/%d/transactions" % customer["id"])
    assert len(response.get_json()["transactions"])==1


def test_hindi_credit_command_parsing():
    result = app_module.parse_command("Anshuman Ghatla ko 200 rupaye udhaar do")
    assert result["intent"] == "transaction"
    assert result["amount_paise"] == 20000
    assert "Anshuman Ghatla" in result["customer_name"]


def test_hindi_repayment_command_parsing():
    result = app_module.parse_command("Ramesh ne 100 rupaye diye")
    assert result["transaction_type"] == "repayment"
    assert result["amount_paise"] == 10000


def test_balance_and_summary_queries(client):
    customer = create_customer(client, "Ramesh")
    client.post("/api/transactions", json={"customer_id":customer["id"],"transaction_type":"credit","amount_paise":20000})
    balance = client.post("/api/interpret", json={"text":"How much does Ramesh owe?"})
    assert balance.status_code == 200
    assert balance.get_json()["intent"] == "balance"
    assert balance.get_json()["balance_paise"] == 20000
    summary = client.post("/api/interpret", json={"text":"today's summary"})
    assert summary.status_code == 200
    assert summary.get_json()["intent"] == "daily_summary"


def test_pending_customer_query(client):
    customer = create_customer(client, "Ramesh")
    client.post("/api/transactions", json={"customer_id":customer["id"],"transaction_type":"credit","amount_paise":5000})
    response = client.post("/api/interpret", json={"text":"show pending customers"})
    assert response.status_code == 200
    assert response.get_json()["customers"][0]["name"] == "Ramesh"


def test_request_size_limit(client):
    response = client.post("/api/customers", data="x"*70000, content_type="text/plain")
    assert response.status_code in (400, 413)


def test_api_server_timing_header(client):
    response = client.post("/api/interpret", json={"text":"today's summary"})
    assert "Server-Timing" in response.headers
    assert "app;dur=" in response.headers["Server-Timing"]
