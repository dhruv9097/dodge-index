"""M3 on a GPU: fine-tune a small encoder on the Gemini labels, then predict.

    python -m dodge.student train   --name mbert-2048 [--model answerdotai/ModernBERT-base] [--max-len 2048]
    python -m dodge.student predict --name mbert-2048 --split dev test
    python -m dodge.distill score   --run mbert-2048          # then compare with Gemini on dev
    python -m dodge.student corpus  --name mbert-large-v2 [--weights DIR] [--shard 0 --shards 2]

Two heads on mean-pooled encoder output: the item label (4 classes, class-weighted) and `main`
(yes/no). The best epoch is picked on the validation slice of the Gemini labels (label kappa +
main kappa), never on the gold dev/test items. Weights go to runs/<name>/ (not in git);
predictions go to labels/student/<name>/<split>.jsonl.

Needs torch and transformers (preinstalled on Kaggle/Colab): pip install -e ".[train]".
"""

import argparse
import json
import math
import random
import time
from pathlib import Path

import torch
from torch import nn
from transformers import AutoModel, AutoTokenizer, get_linear_schedule_with_warmup

from dodge.agreement import SCORED, cohen_kappa
from dodge.distill import (
    MAIN,
    PREDS,
    ROOT,
    class_weights,
    corpus_rows,
    examples,
    format_pair,
    load_texts,
    macro_f1,
    preds_path,
    shard_of,
)

RUNS = ROOT / "runs"


class Student(nn.Module):
    def __init__(self, name: str):
        super().__init__()
        self.encoder = AutoModel.from_pretrained(name)
        hidden = self.encoder.config.hidden_size
        self.drop = nn.Dropout(0.1)
        self.label_head = nn.Linear(hidden, len(SCORED))
        self.main_head = nn.Linear(hidden, len(MAIN))

    def forward(self, input_ids, attention_mask):
        h = self.encoder(input_ids=input_ids, attention_mask=attention_mask).last_hidden_state
        m = attention_mask.unsqueeze(-1).to(h.dtype)
        pooled = self.drop((h * m).sum(1) / m.sum(1).clamp(min=1))
        return self.label_head(pooled), self.main_head(pooled)


def encode(tok, rows: list[dict], max_len: int) -> list[dict]:
    pairs = [format_pair(r) for r in rows]
    enc = tok([a for a, _ in pairs], [b for _, b in pairs], truncation="longest_first", max_length=max_len)
    out = []
    for k, r in enumerate(rows):
        item = {"input_ids": enc["input_ids"][k], "attention_mask": enc["attention_mask"][k]}
        if r.get("label") in SCORED:
            item["label"] = SCORED.index(r["label"])
        if r.get("main") in MAIN:
            item["main"] = MAIN.index(r["main"])
        out.append(item)
    return out


def batches(items: list[dict], size: int, shuffle: bool, seed: int = 0) -> list[list[int]]:
    """Group similar lengths so padding stays small; shuffle within and across groups when training."""
    idx = list(range(len(items)))
    rng = random.Random(seed)
    if shuffle:
        rng.shuffle(idx)
    chunk = size * 50
    out = []
    for s in range(0, len(idx), chunk):
        part = sorted(idx[s:s + chunk], key=lambda i: len(items[i]["input_ids"]))
        out += [part[j:j + size] for j in range(0, len(part), size)]
    if shuffle:
        rng.shuffle(out)
    return out


def collate(tok, items: list[dict], ids: list[int], device) -> dict:
    batch = tok.pad([{k: items[i][k] for k in ("input_ids", "attention_mask")} for i in ids],
                    return_tensors="pt")
    out = {k: v.to(device) for k, v in batch.items()}
    for key in ("label", "main"):
        if all(key in items[i] for i in ids):
            out[key] = torch.tensor([items[i][key] for i in ids], device=device)
    return out


@torch.no_grad()
def run_model(model, tok, items, batch_size, device, fp16) -> tuple[list[list[float]], list[list[float]]]:
    model.eval()
    label_p, main_p = [None] * len(items), [None] * len(items)
    for ids in batches(items, batch_size, shuffle=False):
        b = collate(tok, items, ids, device)
        with torch.autocast(device_type=device.type, dtype=torch.float16, enabled=fp16):
            ll, lm = model(b["input_ids"], b["attention_mask"])
        for k, i in enumerate(ids):
            label_p[i] = ll[k].float().softmax(-1).tolist()
            main_p[i] = lm[k].float().softmax(-1).tolist()
    return label_p, main_p


def evaluate(model, tok, items, rows, batch_size, device, fp16) -> dict:
    label_p, main_p = run_model(model, tok, items, batch_size, device, fp16)
    gold = [r["label"] for r in rows]
    pred = [SCORED[max(range(len(p)), key=p.__getitem__)] for p in label_p]
    gm = [r["main"] for r in rows]
    pm = [MAIN[max(range(len(p)), key=p.__getitem__)] for p in main_p]
    return {"label_kappa": cohen_kappa(gold, pred), "label_macro_f1": macro_f1(gold, pred, SCORED),
            "label_acc": sum(g == p for g, p in zip(gold, pred)) / len(gold),
            "main_kappa": cohen_kappa(gm, pm)}


def device_and_fp16(name: str | None) -> tuple[torch.device, bool]:
    dev = torch.device(name or ("cuda" if torch.cuda.is_available() else "cpu"))
    return dev, dev.type == "cuda"  # T4/P100 have no bf16; fp16 + GradScaler on CUDA only


def train(args) -> None:
    torch.manual_seed(args.seed)
    device, fp16 = device_and_fp16(args.device)
    out = RUNS / args.name
    out.mkdir(parents=True, exist_ok=True)
    texts = load_texts()
    train_rows, val_rows = examples("train", texts), examples("val", texts)
    if args.limit:
        train_rows, val_rows = train_rows[:args.limit], val_rows[:max(args.limit // 5, 8)]
    print(f"train {len(train_rows)}, val {len(val_rows)}, model {args.model}, max_len {args.max_len}, {device}")

    tok = AutoTokenizer.from_pretrained(args.model)
    train_items, val_items = encode(tok, train_rows, args.max_len), encode(tok, val_rows, args.max_len)
    cut = sum(len(i["input_ids"]) >= args.max_len for i in train_items)
    print(f"{cut / len(train_items):.0%} of training inputs hit max_len and were truncated")

    model = Student(args.model).to(device)
    if args.grad_checkpoint:  # recompute activations in the backward pass: ~30% slower, far less memory
        model.encoder.gradient_checkpointing_enable()
    w_label = torch.tensor(class_weights([r["label"] for r in train_rows], SCORED), device=device)
    w_main = torch.tensor(class_weights([r["main"] for r in train_rows], MAIN), device=device)
    loss_label, loss_main = nn.CrossEntropyLoss(weight=w_label), nn.CrossEntropyLoss(weight=w_main)
    heads = [p for n, p in model.named_parameters() if not n.startswith("encoder.")]
    opt = torch.optim.AdamW([{"params": model.encoder.parameters(), "lr": args.lr},  # the randomly initialised
                             {"params": heads, "lr": args.head_lr or args.lr}],  # heads can learn faster
                            weight_decay=0.01)
    per_epoch = math.ceil(len(batches(train_items, args.batch_size, True)) / args.accum)
    sched = get_linear_schedule_with_warmup(opt, int(0.1 * per_epoch * args.epochs), per_epoch * args.epochs)
    scaler = torch.amp.GradScaler(enabled=fp16)

    best, best_epoch, history, t0 = -1e9, 0, [], time.time()
    for epoch in range(1, args.epochs + 1):
        model.train()
        bl = batches(train_items, args.batch_size, shuffle=True, seed=args.seed + epoch)
        total, recent, skipped = 0.0, 0.0, 0
        for step, ids in enumerate(bl, 1):
            b = collate(tok, train_items, ids, device)
            with torch.autocast(device_type=device.type, dtype=torch.float16, enabled=fp16):
                ll, lm = model(b["input_ids"], b["attention_mask"])
            loss = loss_label(ll.float(), b["label"]) + args.main_weight * loss_main(lm.float(), b["main"])
            scaler.scale(loss / args.accum).backward()
            total += loss.item()
            recent += loss.item()
            if step % args.accum == 0 or step == len(bl):
                scaler.unscale_(opt)
                nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                scale = scaler.get_scale()
                scaler.step(opt)
                scaler.update()
                skipped += scaler.get_scale() < scale  # fp16 overflow: this update was thrown away
                opt.zero_grad(set_to_none=True)
                sched.step()
            if step % 50 == 0:  # loss over the last 50 batches, so a stall shows within minutes
                print(f"  epoch {epoch} step {step}/{len(bl)} loss {recent / 50:.3f}"
                      + (f"  (skipped updates {skipped})" if fp16 else ""), flush=True)
                recent = 0.0
        m = evaluate(model, tok, val_items, val_rows, args.batch_size * 2, device, fp16)
        m.update(epoch=epoch, train_loss=round(total / len(bl), 4), minutes=round((time.time() - t0) / 60, 1))
        history.append(m)
        print(f"epoch {epoch}: val label κ {m['label_kappa']:.3f}  macro F1 {m['label_macro_f1']:.3f}  "
              f"main κ {m['main_kappa']:.3f}  ({m['minutes']} min"
              + (f", fp16 scale {scaler.get_scale():.0f})" if fp16 else ")"), flush=True)
        if m["label_kappa"] + m["main_kappa"] > best:
            best, best_epoch = m["label_kappa"] + m["main_kappa"], epoch
            torch.save(model.state_dict(), out / "model.pt")
        if epoch == 1 and m["label_kappa"] < args.min_kappa:
            print(f"val label κ {m['label_kappa']:.3f} after epoch 1 is below --min-kappa {args.min_kappa}; "
                  "the model is not learning, stopping to save GPU time", flush=True)
            break
        if best_epoch != epoch and args.patience and epoch - best_epoch >= args.patience:
            print(f"no val gain for {args.patience} epochs; stopping early", flush=True)
            break
    config = {"model": args.model, "max_len": args.max_len, "labels": SCORED, "main": MAIN,
              "n_train": len(train_rows), "n_val": len(val_rows), "history": history,
              "best_epoch": best_epoch,
              "args": vars(args)}
    (out / "config.json").write_text(json.dumps(config, indent=2))
    tok.save_pretrained(out)
    print(f"best epoch {config['best_epoch']}; saved to {out}")


def load_run(args, device):
    """Tokenizer, model and config of a trained run (runs/<name>, or --weights from another notebook)."""
    run = Path(args.weights) if args.weights else RUNS / args.name
    config = json.loads((run / "config.json").read_text())
    tok = AutoTokenizer.from_pretrained(run)
    model = Student(config["model"]).to(device)
    model.load_state_dict(torch.load(run / "model.pt", map_location=device))
    return tok, model, config


def prediction(row: dict, lp: list[float], mp: list[float]) -> str:
    return json.dumps({"id": row["id"], "label": SCORED[lp.index(max(lp))], "main": MAIN[mp.index(max(mp))],
                       "label_probs": [round(p, 4) for p in lp], "main_yes": round(mp[1], 4)}) + "\n"


def predict(args) -> None:
    device, fp16 = device_and_fp16(args.device)
    tok, model, config = load_run(args, device)
    texts = load_texts()
    for split in args.split:
        rows = examples(split, texts)
        items = encode(tok, rows, config["max_len"])
        t0 = time.time()
        label_p, main_p = run_model(model, tok, items, args.batch_size, device, fp16)
        secs = time.time() - t0
        path = preds_path(args.name, split)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w") as f:
            for r, lp, mp in zip(rows, label_p, main_p):
                f.write(prediction(r, lp, mp))
        speed = len(rows) / secs
        print(f"{split}: {len(rows)} items in {secs:.1f}s ({speed:.1f}/s, ~{10_000 / speed / 60:.1f} min "
              f"per 10K on {torch.cuda.get_device_name() if device.type == 'cuda' else device}) -> {path}")


def corpus(args) -> None:
    """Score every answer in the corpus (or one shard of it, one shard per GPU). Appends in chunks and
    skips ids already written, so a run that dies can be restarted where it stopped."""
    device, fp16 = device_and_fp16(args.device)
    tok, model, config = load_run(args, device)
    rows = [r for r in corpus_rows() if shard_of(r["id"], args.shards) == args.shard]
    path = PREDS / args.name / f"corpus-{args.shard}-of-{args.shards}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    done = {json.loads(line)["id"] for line in path.open()} if path.exists() else set()
    todo = [r for r in rows if r["id"] not in done][:args.limit]
    print(f"shard {args.shard}/{args.shards}: {len(rows)} answers, {len(done)} already scored, {len(todo)} to go "
          f"on {torch.cuda.get_device_name(device) if device.type == 'cuda' else device}", flush=True)
    t0, chunk = time.time(), 2000
    for s in range(0, len(todo), chunk):
        part = todo[s:s + chunk]
        label_p, main_p = run_model(model, tok, encode(tok, part, config["max_len"]), args.batch_size, device, fp16)
        with path.open("a") as f:
            f.writelines(prediction(r, lp, mp) for r, lp, mp in zip(part, label_p, main_p))
        n, secs = s + len(part), time.time() - t0
        print(f"  shard {args.shard}: {n}/{len(todo)}  {n / secs:.1f}/s  ~{(len(todo) - n) / (n / secs) / 60:.0f} min left",
              flush=True)
    print(f"shard {args.shard} done -> {path}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["train", "predict", "corpus"])
    ap.add_argument("--name", required=True, help="run name: weights in runs/<name>, predictions in labels/student/<name>")
    ap.add_argument("--model", default="answerdotai/ModernBERT-base")
    ap.add_argument("--max-len", type=int, default=2048)
    ap.add_argument("--epochs", type=int, default=8)
    ap.add_argument("--lr", type=float, default=5e-5)
    ap.add_argument("--batch-size", type=int, default=4)
    ap.add_argument("--accum", type=int, default=4, help="gradient accumulation steps (effective batch = size x accum)")
    ap.add_argument("--main-weight", type=float, default=0.5, help="weight of the main-question loss")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--min-kappa", type=float, default=0.0,
                    help="stop after epoch 1 if val label kappa is below this (0 = never)")
    ap.add_argument("--head-lr", type=float, help="learning rate for the two heads (default: --lr)")
    ap.add_argument("--grad-checkpoint", action="store_true", help="trade speed for GPU memory (large models)")
    ap.add_argument("--patience", type=int, default=0, help="stop after N epochs without val gain (0 = never)")
    ap.add_argument("--limit", type=int, help="train on the first N items only (smoke test)")
    ap.add_argument("--device", help="cuda / cpu (default: cuda if available)")
    ap.add_argument("--weights", help="predict/corpus: folder with model.pt + config.json (default runs/<name>)")
    ap.add_argument("--shard", type=int, default=0, help="corpus: which shard to score")
    ap.add_argument("--shards", type=int, default=1, help="corpus: number of shards (one per GPU)")
    ap.add_argument("--split", nargs="+", default=["dev"], choices=["val", "dev", "test"])
    args = ap.parse_args()
    if args.cmd == "train":
        train(args)
    elif args.cmd == "corpus":
        corpus(args)
    else:
        predict(args)


if __name__ == "__main__":
    main()
