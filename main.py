
import os
import sys
import time
import json
import uuid
import jwt
import requests
import webbrowser

from pathlib import Path
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse, parse_qs
from dotenv import load_dotenv

load_dotenv()

BASE_URL = "https://api.enablebanking.com"
APP_ID = os.environ["APP_ID"]
REDIRECT_URL = os.environ["REDIRECT_URL"]
PRIVATE_KEY = Path(os.environ["PRIVATE_KEY"]).read_bytes()

SESSIONS_FILE = Path("sessions.json")


# AUTHENTICATION

def generate_token():
    now = int(time.time())

    return jwt.encode(
        {
            "iss": "enablebanking.com",
            "aud": "api.enablebanking.com",
            "iat": now,
            "exp": now + 300
        },
        PRIVATE_KEY,
        algorithm="RS256",
        headers={"kid": APP_ID}
    )


def api(method, endpoint, **kwargs):
    response = requests.request(
        method,
        BASE_URL + endpoint,
        headers={
            "Authorization": f"Bearer {generate_token()}",
            "Accept": "application/json"
        },
        timeout=60,
        **kwargs
    )

    if not response.ok:
        raise RuntimeError(
            f"API error: {response.status_code}\n"
            f"Response: {response.text}"
        )

    if response.content:
        return response.json()

    return None


# LOCAL STORAGE

def load_sessions():
    if SESSIONS_FILE.exists():
        return json.loads(SESSIONS_FILE.read_text())

    return {}


def save_json(filename, data):
    fd = os.open(
        filename,
        os.O_WRONLY | os.O_CREAT | os.O_TRUNC,
        0o600
    )

    with os.fdopen(fd, "w") as file:
        json.dump(data, file, indent=4, ensure_ascii=False)

    os.chmod(filename, 0o600)


# BANKS

def get_banks():
    response = api(
        "GET",
        "/aspsps",
        params={"country": "ES"}
    )

    return response["aspsps"]


def list_banks():
    for bank in get_banks():
        print(bank["name"])


# CONNECT BANK

def connect_bank(name):
    matches = [
        bank for bank in get_banks()
        if name.lower() in bank["name"].lower()
    ]

    if not matches:
        print("Bank not found")
        return

    for i, bank in enumerate(matches):
        print(f"{i}: {bank['name']}")

    index = int(input("Select bank: "))
    bank = matches[index]

    state = str(uuid.uuid4())

    authorization = api(
        "POST",
        "/auth",
        json={
            "access": {
                "valid_until": (
                    datetime.now(timezone.utc)
                    + timedelta(days=7)
                ).isoformat()
            },
            "aspsp": {
                "name": bank["name"],
                "country": "ES"
            },
            "state": state,
            "redirect_url": REDIRECT_URL,
            "psu_type": "personal"
        }
    )

    print("Opening bank authentication...")
    webbrowser.open(authorization["url"])

    callback = input(
        "Paste the complete callback URL: "
    ).strip()

    expected = urlparse(REDIRECT_URL)
    received = urlparse(callback)

    if (
        received.scheme,
        received.netloc,
        received.path
    ) != (
        expected.scheme,
        expected.netloc,
        expected.path
    ):
        raise ValueError("Invalid callback URL")

    params = parse_qs(received.query)

    if params.get("state", [None])[0] != state:
        raise ValueError("Invalid authorization state")

    if "code" not in params:
        raise ValueError("Authorization failed")

    session = api(
        "POST",
        "/sessions",
        json={"code": params["code"][0]}
    )

    sessions = load_sessions()
    sessions[bank["name"]] = session["session_id"]

    save_json(SESSIONS_FILE, sessions)

    print(f"{bank['name']} connected successfully!")


# ACCOUNT INFORMATION

def get_accounts(session_id):
    response = api("GET", f"/sessions/{session_id}")

    if response["status"] != "AUTHORIZED":
        raise RuntimeError(
            f"Session status: {response['status']}"
        )

    return response["accounts"]


def get_details(account_id):
    return api(
        "GET",
        f"/accounts/{account_id}/details"
    )


def get_balances(account_id):
    return api(
        "GET",
        f"/accounts/{account_id}/balances"
    )["balances"]


def get_transactions(account_id, days=90):
    transactions = []

    today = datetime.now(timezone.utc).date()

    params = {
        "date_from": (
            today - timedelta(days=days)
        ).isoformat(),
        "date_to": today.isoformat()
    }

    while True:
        response = api(
            "GET",
            f"/accounts/{account_id}/transactions",
            params=params
        )

        transactions.extend(response["transactions"])

        key = response.get("continuation_key")

        if not key:
            break

        params["continuation_key"] = key

    return transactions


# DISPLAY DATA

def show_data(command):
    sessions = load_sessions()

    if not sessions:
        print("No connected banks.")
        return

    for bank, session_id in sessions.items():
        print(f"\n========== {bank} ==========")

        for account_id in get_accounts(session_id):
            print(f"\nAccount: {account_id}")

            if command == "balances":
                for balance in get_balances(account_id):
                    amount = balance["balance_amount"]

                    print(
                        balance["balance_type"],
                        amount["amount"],
                        amount["currency"]
                    )

            elif command == "accounts":
                print(json.dumps(
                    get_details(account_id),
                    indent=4
                ))

            elif command == "transactions":
                print(json.dumps(
                    get_transactions(account_id),
                    indent=4
                ))


# EXPORT EVERYTHING

def export_all():
    result = {}

    for bank, session_id in load_sessions().items():
        result[bank] = []

        for account_id in get_accounts(session_id):
            result[bank].append({
                "account_id": account_id,
                "details": get_details(account_id),
                "balances": get_balances(account_id),
                "transactions": get_transactions(account_id)
            })

    save_json("bank_data.json", result)

    print("Data exported to bank_data.json")


# DISCONNECT BANK

def disconnect_bank(name):
    sessions = load_sessions()

    if name not in sessions:
        print("Bank not connected")
        return

    api(
        "DELETE",
        f"/sessions/{sessions[name]}"
    )

    del sessions[name]

    save_json(SESSIONS_FILE, sessions)

    print(f"{name} disconnected")


# COMMAND LINE

if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) > 1 else ""

    if command == "banks":
        list_banks()

    elif command == "connect" and len(sys.argv) > 2:
        connect_bank(sys.argv[2])

    elif command in ["balances", "accounts", "transactions"]:
        show_data(command)

    elif command == "all":
        export_all()

    elif command == "disconnect" and len(sys.argv) > 2:
        disconnect_bank(sys.argv[2])

    else:
        print("Available commands:")
        print("  banks")
        print("  connect <bank>")
        print("  balances")
        print("  accounts")
        print("  transactions")
        print("  all")
        print("  disconnect <bank>")
