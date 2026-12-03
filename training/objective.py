"""Assistant-token masking and causal token-weighted loss for single-GPU Gemma."""
IGNORE = -100


def encode(tokenizer, row, limit=1024):
    chat = [{"role": "user", "content": row["prompt"]}]
    prefix = tokenizer.apply_chat_template(chat, tokenize=True, add_generation_prompt=True)
    full = tokenizer.apply_chat_template(
        [*chat, {"role": "assistant", "content": row["response"]}], tokenize=True)
    if not prefix or full[:len(prefix)] != prefix or not len(prefix) < len(full) <= limit:
        raise ValueError(f"Invalid sequence or context overflow: {row['id']}")
    return dict(input_ids=full, labels=[IGNORE]*len(prefix)+full[len(prefix):],
                attention_mask=[1]*len(full))


def positions(labels):
    if labels.shape[0] != 1:
        raise ValueError("Only batch size one is supported")
    return labels[0, 1:].ne(IGNORE).nonzero(as_tuple=True)[0]


def token_loss(outputs, labels, num_items_in_batch=None):
    from torch.nn.functional import cross_entropy

    selected = positions(labels)
    targets = labels[0, selected + 1]
    total = cross_entropy(outputs.logits[0].float(), targets, reduction="sum")
    return total / (targets.numel() if num_items_in_batch is None else num_items_in_batch)


def measure(model, data):
    import torch

    model.eval()
    total = count = 0
    with torch.inference_mode():
        for row in data:
            batch = {name: torch.tensor([value], device=model.device) for name, value in row.items()}
            labels = batch.pop("labels")
            selected = positions(labels)
            result = model(**batch, logits_to_keep=selected, use_cache=False)
            total += token_loss(result, labels, selected.numel()).item() * selected.numel()
            count += selected.numel()
    return {"nll": total / count, "assistant_tokens": count}
