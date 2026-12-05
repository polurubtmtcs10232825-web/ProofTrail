import sys

from pathlib import Path

from reports.proof_engine import (
    create_proof,
    replay_proof,
)

DB_PATH = Path("events.sqlite3")
REPORTS_DIR = Path("reports")
CASE_ID = sys.argv[1]

claim = {
    "type": "TRANSFER",
    "sender": "person_a@upi",
    "receiver": "account_x@upi",
    "amount": 20000,
}

print("\n--- GENERATING PROOF ---")

proof, proof_path = create_proof(
    DB_PATH,
    REPORTS_DIR,
    CASE_ID,
    claim,
)

print("Proof ID:", proof["proof_id"])
print("Verdict:", proof["result"]["status"])
print("Proof SHA-256:", proof["proof_sha256"])
print("Saved at:", proof_path)

print("\n--- REPLAYING PROOF ---")

replay = replay_proof(
    DB_PATH,
    proof_path, CASE_ID,
)

for key, value in replay.items():
    print(f"{key}: {value}")
