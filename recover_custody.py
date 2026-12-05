"""Seal pending custody outcomes, or explicitly record unknown interrupted actions."""
import argparse
from getpass import getpass
import json
from pathlib import Path

from vault.custody import Custody
from vault.signing_identity import load_or_create_signing_key


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ledger",type=Path)
    parser.add_argument("key",type=Path)
    parser.add_argument("case")
    parser.add_argument("--mark-interrupted",action="store_true",
                        help="Use only after stopping all writers to this ledger")
    args=parser.parse_args()
    if not args.ledger.is_file() or not args.key.is_file():
        parser.error("Existing ledger and signing key required")
    key=load_or_create_signing_key(args.key,getpass("Signing key password: "))
    print(json.dumps(Custody(args.ledger).recover(args.case,key,mark_interrupted=args.mark_interrupted),indent=2))


if __name__=="__main__":
    main()
