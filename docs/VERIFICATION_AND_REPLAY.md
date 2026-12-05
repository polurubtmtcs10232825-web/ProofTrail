# Verification and independent replay

The deterministic verifier evaluates supported atomic and compositional claims using exact identifiers, minor monetary units, time intervals, source roles and conflicts. Missing evidence, contradictory observations and insufficient time precision have distinct outcomes. Approve relevant positive claims before signing a bundle.

With the app stopped and in a fresh directory, use the installed application environment and trusted public input:

    python /path/to/ProofTrail/replay_bundle.py proof.ptbundle --graph --trusted-key PUBLIC_KEY_HEX --expected-digest MANIFEST_SHA256

Use externally obtained trust inputs. A bundled copy of a key alone supplies no independent trust. Replay verifies the manifest, reconstructs records from included source bytes and executes the installed rules. The result covers the exact proposition and supplied evidence, with assumptions about source authenticity, acquisition completeness and the trust environment.

The release pins byte-preserving Git rules for fingerprint-bound files, including existing mixed line endings. Preserve their bytes during transfer and unpacking. This applies to historical as well as new proofs. The original detailed replay guide is preserved with checkpoint bfd7932.
