"""Offline ProofTrail bundle replay using a separately obtained trust input."""
import argparse
import json

from reports.proof_engine import replay_bundle


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle")
    parser.add_argument("--support",action="store_true",help="Show normalized proof roles and finding stage")
    parser.add_argument("--graph",action="store_true",help="Replay a compositional proof graph")
    trust = parser
    trust.add_argument("--trusted-key", help="Ed25519 raw public key in hex")
    trust.add_argument("--expected-digest", help="Trusted canonical manifest SHA-256")
    args = parser.parse_args()
    if not (args.trusted_key or args.expected_digest):
        parser.error('External trust input required')
    try:
        engine = replay_bundle
        options = {"include_support":args.support}
        if args.graph:
            from reports.compositional import replay as engine
            options = {}
        result = engine(args.bundle, trusted_key=bytes.fromhex(args.trusted_key)
                               if args.trusted_key else None, expected_digest=args.expected_digest, **options)
    except (ValueError, OSError) as exc:
        parser.exit(1, f"Replay rejected: {exc}\n")
    print(json.dumps(result, sort_keys=True, ensure_ascii=True))


if __name__ == "__main__":
    main()

