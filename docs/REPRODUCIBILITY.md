# Reproducibility

Run the tested Windows dependency set with requirements-win-py315.lock and requirements-dev.txt. macOS setup uses platform installation from requirements.txt. Verify the distribution checksum before extracting. Keep evidence fixture bytes and proof-fingerprinted source bytes intact.

    python -m pytest -q
    python -m pip check
    git diff --check
    python -m benchmark.release_datasets --validate

Use benchmark/investigator_comparison.py and benchmark/investigator_metrics.py for the bounded synthetic comparison. The historical comparison needs the bfd7932 Git history and its retained 5cb429f implementation. Training lives in training/. Public development evaluation lives in benchmark/. The original private snapshot retains original Markdown, run directories, dependencies manifests and test suites. Run phase-specific reproduction and packaging utilities from that archived layout where they depend on original documentation paths.

The private research checkpoint retains reserved GraphBench recipes, questions, review and execution modules, worksheets and dependent tests. Earlier held-out and independent final generation inputs and the historical supplement packager also remain private. Public scripts and tests cover training, development, proof replay and the author-reviewed workflow. Historical aggregate results remain available with their original scope, and independent expert validation is pending. Classroom cases are separate from research cases. See [external dataset provenance](EXTERNAL_DATASETS.md) for original acquisition and validation instructions.
