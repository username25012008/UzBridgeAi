"""Send one completed operator-supervised call to the portal after verifying the caller."""
import json
import os
from getpass import getpass
from uuid import uuid4
from urllib.request import Request, urlopen


def post(path, payload, token=None):
    base = os.getenv("PORTAL_URL", "http://127.0.0.1:8000").rstrip("/")
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    req = Request(base + path, json.dumps(payload).encode(), headers)
    with urlopen(req, timeout=90) as response:
        return json.load(response)


def login():
    return post("/api/v1/auth/login", {
        "username": os.getenv("PORTAL_USER", "operator"),
        "password": os.environ["PORTAL_PASSWORD"],
    })["access_token"]


def identify(token):
    identity = {"full_name": input("Ism va familiya: ").strip(),
                "passport": getpass("Pasport: ").strip(),
                "birth_date": input("Tug‘ilgan sana (DD.MM.YYYY): ").strip()}
    post("/api/v1/ai/call/verify", identity, token)
    return identity


def submit(phone, transcript, token, identity, call_id):
    return post("/api/v1/ai/call/verified-intake", {
        "caller_phone": phone, "transcript": transcript,
        "identity": identity, "call_id": call_id,
    }, token)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("phone")
    parser.add_argument("transcript")
    args = parser.parse_args()
    token = login()
    print(submit(args.phone, args.transcript, token, identify(token), str(uuid4()))["complaint_number"])
