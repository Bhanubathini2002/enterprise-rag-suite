"""RAFT LoRA training entry point — GPU host only, NOT run in tests/CI.

Usage (on a GPU machine with transformers/peft/trl installed):
    python scripts/train_raft.py --output ./raft-checkpoint
It builds the oracle+distractor dataset from ragsuite, then SFT-trains a
LoRA adapter on the cited chain-of-thought format. Without the ML deps or a
GPU it exits with a clear message instead of pretending to train.
"""
import argparse, json, sys
sys.path.insert(0, "src")
from ragsuite.projects_b import RAFTUnderwriting  # noqa: E402

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--output", default="./raft-checkpoint")
    ap.add_argument("--export-dataset", action="store_true",
                    help="only write train/val JSONL and exit (CPU-safe)")
    args = ap.parse_args()
    raft = RAFTUnderwriting()
    train, val = raft.split(raft.build_dataset())
    for name, rows in (("raft_train.jsonl", train), ("raft_val.jsonl", val)):
        with open(name, "w") as f:
            for r in rows: f.write(json.dumps(r) + "\n")
        print(f"wrote {name}: {len(rows)} examples")
    print("LoRA config:", json.dumps(raft.lora_config(), indent=2))
    if args.export_dataset:
        return
    try:
        import torch  # noqa: F401
        from peft import LoraConfig  # noqa: F401
        from trl import SFTConfig, SFTTrainer  # noqa: F401
        from transformers import AutoModelForCausalLM, AutoTokenizer  # noqa: F401
    except ImportError as e:
        sys.exit(f"Training deps unavailable ({e.name}). Install torch/transformers/peft/trl "
                 "on a GPU host. Dataset + config above are ready; no model was trained.")
    sys.exit("Deps present: wire SFTTrainer with lora_config() + raft_train.jsonl here "
             "on the GPU host and record the checkpoint path + eval_vs_base() results.")

if __name__ == "__main__":
    main()
