import os

# Local Ollama configuration
OLLAMA_URL = os.getenv(
    "PROOFTRAIL_OLLAMA_URL",
"http://localhost:11434/api/generate")

OLLAMA_MODEL = os.getenv(
    "PROOFTRAIL_OLLAMA_MODEL",
    "gemma3:4b"
)

# Default model selection
DEFAULT_PROVIDER = "local"

# Available providers (cloud will be configured later)
AVAILABLE_PROVIDERS = ["local"]
