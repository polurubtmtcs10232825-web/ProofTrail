"""Persistent MLX-LM inference worker; one model load serves bounded JSON requests."""
import argparse, json, sys
from pathlib import Path
from time import monotonic

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mlx_lm.utils import load
from mlx_lm.generate import stream_generate

parser = argparse.ArgumentParser()
parser.add_argument("--model", required=True)
parser.add_argument("--adapter-path")
args = parser.parse_args()
model, tokenizer = load(args.model, adapter_path=args.adapter_path)
print(json.dumps({"ready": True}), flush=True)

for line in sys.stdin:
    try:
        request = json.loads(line)
        messages = ([{"role": "system", "content": request.get("system", "")}] if request.get("system") else [])
        messages.append({"role": "user", "content": request["prompt"]})
        prompt = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True,
                                               enable_thinking=False)
        text = ""; tokens = 0; last = None
        started = monotonic()
        for response in stream_generate(model, tokenizer, prompt,
                                         max_tokens=int(request.get("max_tokens", 512))):
            text += response.text; tokens += 1; last = response
        print(json.dumps({"raw": text, "done": True, "stop_reason": "stop",
                          "generated_tokens": tokens, "elapsed": monotonic()-started}), flush=True)
    except Exception as exc:
        print(json.dumps({"error": str(exc)}), flush=True)
