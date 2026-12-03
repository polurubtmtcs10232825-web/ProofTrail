"""Offline ProofTrail bundle replay using a separately obtained trust input."""
import argparse
import json

from reports.proof_engine import replay_bundle


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle")
    trust = parser.add_mutually_exclusive_group(required=True)
    trust.add_argument("--trusted-key", help="Ed25519 raw public key in hex")
    trust.add_argument("--expected-digest", help="Trusted canonical manifest SHA-256")
    args = parser.parse_args()
    try:
        result = replay_bundle(args.bundle, trusted_key=bytes.fromhex(args.trusted_key)
                               if args.trusted_key else None, expected_digest=args.expected_digest)
    except (ValueError, OSError) as exc:
        parser.exit(1, f"Replay rejected: {exc}\n")
    print(json.dumps(result, sort_keys=True, ensure_ascii=True))


if __name__ == "__main__":
    main()

