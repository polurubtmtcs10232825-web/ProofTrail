import sys

from pathlib import Path
from verify.claim_verifier import (
    verify_transfer,
    verify_call,
    verify_event_order,
)

DB = Path("events.sqlite3")
CASE = sys.argv[1]

print("\n--- TRANSFER TEST ---")

result = verify_transfer(
    DB, CASE,
    "person_a@upi",
    "account_x@upi",
    20000,
)

print(result)

print("\n--- CALL TEST ---")

result = verify_call(
    DB, CASE,
    "+919800000001",
    "+919800000002",
)

print(result)

print("\n--- EVENT ORDER TEST ---")

result = verify_event_order(
    DB, CASE,
    "D46CFCEE6E5FCC287EE9",
    "E5936CC8BB30532953B1",
)

print(result)
