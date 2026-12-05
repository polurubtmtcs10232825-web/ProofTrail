#!/usr/bin/env bash
set -euo pipefail
# Run in repository root on CUDA-enabled WSL2 or a Colab GPU runtime.
: "${HF_TOKEN:?Set HF_TOKEN after receiving access to google/gemma-3-4b-it}"
env_dir="${PROOFTRAIL_TRAIN_ENV:-$HOME/.venvs/prooftrail-gemma}"
python3 -m venv "$env_dir"
source "$env_dir/bin/activate"
python -m pip install torch==2.8.0 torchvision==0.23.0 --index-url https://download.pytorch.org/whl/cu128
python -m pip install -r training/requirements.txt
python -m pip check
python -m benchmark.phase5.v2
python training/qlora.py --revision 093f9f388b31de276ce2de164bdc2081324b9767 "$@"
