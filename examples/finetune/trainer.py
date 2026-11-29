"""A tiny text classifier trainer: multinomial naive Bayes, stdlib only, trains in milliseconds.

It stands in for the real thing so the harness runs anywhere. To finetune a real model, replace
train() and evaluate() with your HF Trainer script, an OpenAI/Anthropic fine-tuning job, or a
Modal/RunPod GPU job; the harness around them does not change.
"""
import json
import math
from collections import Counter
from pathlib import Path


def load(path):
    return [json.loads(l) for l in Path(path).read_text().splitlines() if l.strip()]


def train(train_path, out_path, alpha=1.0):
    rows = load(train_path)
    labels = Counter(r["label"] for r in rows)
    words = {lab: Counter() for lab in labels}
    for r in rows:
        words[r["label"]].update(r["text"].lower().split())
    vocab = set().union(*words.values())
    model = {"alpha": alpha, "prior": {l: math.log(n / len(rows)) for l, n in labels.items()},
             "loglik": {l: {w: math.log((c[w] + alpha) / (sum(c.values()) + alpha * len(vocab))) for w in vocab} for l, c in words.items()},
             "unk": {l: math.log(alpha / (sum(c.values()) + alpha * len(vocab))) for l, c in words.items()}}
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    Path(out_path).write_text(json.dumps(model))
    return {"examples": len(rows), "vocab": len(vocab), "labels": dict(labels)}


def predict(model, text):
    scores = {l: model["prior"][l] + sum(model["loglik"][l].get(w, model["unk"][l]) for w in text.lower().split()) for l in model["prior"]}
    return max(scores, key=scores.get)


def evaluate(model_path, val_path):
    model = json.loads(Path(model_path).read_text())
    rows = load(val_path)
    correct = sum(predict(model, r["text"]) == r["label"] for r in rows)
    return {"accuracy": round(correct / len(rows), 4), "examples": len(rows)}


if __name__ == "__main__":
    import tempfile

    d = Path(tempfile.mkdtemp())
    (d / "t.jsonl").write_text("\n".join(json.dumps(r) for r in [
        {"text": "great love", "label": "pos"}, {"text": "awful hate", "label": "neg"},
        {"text": "love it", "label": "pos"}, {"text": "hate it", "label": "neg"}]))
    train(d / "t.jsonl", d / "m.json")
    assert evaluate(d / "m.json", d / "t.jsonl")["accuracy"] == 1.0
    print("trainer ok")
