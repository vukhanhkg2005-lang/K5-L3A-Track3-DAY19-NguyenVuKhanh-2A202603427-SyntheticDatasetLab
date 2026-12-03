"""CLI to run a real free model or import external JSONL responses into data/raw.jsonl."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.runner import import_responses_jsonl, load_dotenv, run_model_on_tasks


def main() -> None:
    load_dotenv(ROOT / ".env")

    parser = argparse.ArgumentParser(description="Run real model or import JSONL responses into raw.jsonl.")
    parser.add_argument("--tasks", type=Path, default=ROOT / "data" / "tasks.jsonl")
    parser.add_argument("--out", type=Path, default=ROOT / "data" / "raw.jsonl")
    parser.add_argument("--overwrite", action="store_true", help="Overwrite output JSONL instead of appending")

    sub = parser.add_subparsers(dest="mode", required=True)

    p_run = sub.add_parser("run", help="Call a real model endpoint")
    p_run.add_argument("--provider", choices=["ollama", "openai_compat", "openrouter"], required=True)
    p_run.add_argument("--model", default=None)
    p_run.add_argument("--trials", type=int, default=3)
    p_run.add_argument("--temperature", type=float, default=0.7)
    p_run.add_argument("--max-tokens", type=int, default=1024)
    p_run.add_argument("--base-url", default=None)
    p_run.add_argument("--api-key-env", default=None)
    p_run.add_argument("--disable-reasoning", action="store_true", help="Send reasoning.enabled=false (OpenRouter)")

    p_imp = sub.add_parser("import", help="Import real responses from an external JSONL file")
    p_imp.add_argument("--import-jsonl", type=Path, required=True)
    p_imp.add_argument("--default-model", default="external-imported")

    args = parser.parse_args()
    if args.mode == "run":
        if args.provider == "openrouter":
            model = args.model or os.environ.get("OPENROUTER_MODEL") or "nvidia/nemotron-3.5-lightning:free"
            base_url = args.base_url or os.environ.get("OPENROUTER_BASE_URL") or "https://openrouter.ai/api/v1"
            api_key_env = args.api_key_env or "OPENROUTER_API_KEY"
        else:
            if not args.model:
                parser.error("--model is required for ollama/openai_compat")
            model = args.model
            base_url = args.base_url
            api_key_env = args.api_key_env or "OPENAI_API_KEY"

        n = run_model_on_tasks(
            tasks_path=args.tasks,
            raw_out_path=args.out,
            provider=args.provider,
            model=model,
            trials=args.trials,
            temperature=args.temperature,
            max_tokens=args.max_tokens,
            base_url=base_url,
            api_key_env=api_key_env,
            overwrite=args.overwrite,
            disable_reasoning=args.disable_reasoning or (args.provider == "openrouter"),
        )
        print(f"Recorded {n} model call(s) to {args.out}")
    elif args.mode == "import":
        n = import_responses_jsonl(
            tasks_path=args.tasks,
            import_path=args.import_jsonl,
            raw_out_path=args.out,
            default_model=args.default_model,
            overwrite=args.overwrite,
        )
        print(f"Imported {n} response(s) into {args.out}")


if __name__ == "__main__":
    main()
