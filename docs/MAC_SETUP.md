# macOS setup

Use a fresh macOS virtual environment with CPython 3.15 and install the checked-in runtime requirements. The release was tested on Windows. macOS installation and hardware performance have yet to be validated. Check current vendor platform requirements before installing. [Ollama macOS instructions](https://docs.ollama.com/macos).

    python3.15 -m venv .venv
    source .venv/bin/activate
    python -m pip install -r requirements.txt
    python -m pip check
    mkdir -p .streamlit
    cp config/streamlit-secrets.example.toml .streamlit/secrets.toml
    chmod 600 .streamlit/secrets.toml

Open the local secrets file and replace the example with a new private passphrase. Choose a fresh local evidence directory, start Ollama bound to loopback, and retrieve the model if needed.

    export PROOFTRAIL_DATA_DIR="$HOME/ProofTrail-cases"
    mkdir -p "$PROOFTRAIL_DATA_DIR"
    ollama pull gemma3:4b
    python -m streamlit run app.py --server.address 127.0.0.1 --browser.gatherUsageStats false

Import evidence from a single datasets/<case>/evidence directory and apply the recipes in datasets/inventory.json. No training environment is needed. Optional semantic search can use an absolute Python executable set via PROOFTRAIL_SEMANTIC_PYTHON and a local encoder directory set via PROOFTRAIL_SEMANTIC_MODEL_DIR. By default it uses the current interpreter and checks for the local encoder. Missing dependencies yield a bounded fallback.

## Exact Gemma transfer

The release reference tag is gemma3:4b with digest 68ceab7e468a31c988b44d5a4984a0e21f58c4f7158c6ce29c1804babac38df7. Check the digest after a pull. Tags can change. The local Ollama 0.40.21 manifest has its own SHA-256 and references the registry manifest digest returned by the API. Preserve both.

    curl --fail http://127.0.0.1:11434/api/tags

For an offline move, stop Ollama and copy the Gemma manifest manifests/registry.ollama.ai/library/gemma3/4b and all matching content-addressed blobs listed in its config and layers into their original relative paths under an empty destination model directory. Preserve each blob filename and bytes. Check the local manifest and all blob SHA-256 values against the model-transfer inventory before launch and confirm the tag digest after start. Ollama normally stores artifacts in ~/.ollama/models and supports a configured OLLAMA_MODELS directory. [Ollama local configuration](https://docs.ollama.com/faq) · [Model list API](https://docs.ollama.com/api/tags).

The application ZIP contains project source and synthetic evidence. Python wheels, Ollama, CUDA, private keys and model weights are delivered independently.
