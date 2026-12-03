"""Real model runner (free local/API endpoints) and JSONL response importer."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .env import ClassroomSchedulingEnv
from .models import Task


def load_dotenv(env_path: Path) -> None:
    """Load KEY=VALUE pairs from a .env file into os.environ (without overwriting existing vars)."""
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = val


def load_tasks_jsonl(path: Path) -> list[Task]:
    """Load Task objects from a JSONL file."""
    tasks: list[Task] = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            tasks.append(Task.from_dict(json.loads(line)))
    return tasks


def call_ollama_chat(
    prompt: str,
    model: str,
    base_url: str = "http://localhost:11434",
    temperature: float = 0.7,
    timeout: int = 120,
) -> tuple[str | None, str | None]:
    """Call local Ollama /api/chat endpoint. Returns (raw_response, api_error)."""
    url = f"{base_url.rstrip('/')}/api/chat"
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "stream": False,
        "options": {"temperature": temperature},
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        content = body.get("message", {}).get("content")
        if content is None:
            return None, f"OLLAMA_EMPTY_CONTENT: {body}"
        return str(content), None
    except urllib.error.URLError as exc:
        return None, f"OLLAMA_CONNECTION_ERROR: {exc.reason}"
    except Exception as exc:  # noqa: BLE001
        return None, f"OLLAMA_ERROR: {exc}"


def call_openai_compatible(
    prompt: str,
    model: str,
    base_url: str,
    api_key_env: str,
    temperature: float = 0.7,
    max_tokens: int = 1024,
    timeout: int = 120,
    disable_reasoning: bool = False,
) -> tuple[str | None, str | None]:
    """Call an OpenAI-compatible chat completions endpoint.

    Reads the API key from `api_key_env` at runtime; never logs or stores the key.
    """
    api_key = os.environ.get(api_key_env, "").strip()
    if not api_key or api_key.startswith("your_") or api_key == "sk-or-v1-...":
        return None, f"MISSING_API_KEY_ENV:{api_key_env}"

    url = f"{base_url.rstrip('/')}/chat/completions"
    payload: dict[str, Any] = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    if disable_reasoning:
        payload["reasoning"] = {"enabled": False}
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
            "User-Agent": "Lab19-ClassroomScheduling/1.0",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        choices = body.get("choices") or []
        if not choices:
            return None, f"API_NO_CHOICES: {body}"
        content = choices[0].get("message", {}).get("content")
        if content is None:
            return None, f"API_EMPTY_CONTENT: {body}"
        return str(content), None
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")[:300]
        return None, f"HTTP_{exc.code}: {err_body}"
    except urllib.error.URLError as exc:
        return None, f"API_CONNECTION_ERROR: {exc.reason}"
    except Exception as exc:  # noqa: BLE001
        return None, f"API_ERROR: {exc}"


def run_model_on_tasks(
    tasks_path: Path,
    raw_out_path: Path,
    provider: str,
    model: str,
    trials: int = 3,
    temperature: float = 0.7,
    max_tokens: int = 1024,
    base_url: str | None = None,
    api_key_env: str = "OPENAI_API_KEY",
    overwrite: bool = False,
    disable_reasoning: bool = False,
) -> int:
    """Run a real model on tasks and append/write verbatim logs to raw_out_path."""
    tasks = load_tasks_jsonl(tasks_path)
    raw_out_path.parent.mkdir(parents=True, exist_ok=True)
    mode = "w" if overwrite else "a"
    run_ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    count = 0

    with raw_out_path.open(mode, encoding="utf-8") as out_f:
        for task in tasks:
            prompt = ClassroomSchedulingEnv.format_prompt(task)
            for trial in range(1, trials + 1):
                if provider == "ollama":
                    endpoint = base_url or "http://localhost:11434"
                    raw_resp, api_err = call_ollama_chat(
                        prompt=prompt,
                        model=model,
                        base_url=endpoint,
                        temperature=temperature,
                    )
                    config = {
                        "provider": "ollama",
                        "endpoint": endpoint,
                        "temperature": temperature,
                    }
                elif provider in ("openai_compat", "openrouter"):
                    if not base_url:
                        raise ValueError("base_url is required for openai_compat/openrouter provider.")
                    raw_resp, api_err = call_openai_compatible(
                        prompt=prompt,
                        model=model,
                        base_url=base_url,
                        api_key_env=api_key_env,
                        temperature=temperature,
                        max_tokens=max_tokens,
                        disable_reasoning=disable_reasoning,
                    )
                    config = {
                        "provider": provider,
                        "endpoint": base_url,
                        "temperature": temperature,
                        "max_tokens": max_tokens,
                        "reasoning_enabled": not disable_reasoning,
                    }
                else:
                    raise ValueError(f"Unsupported provider: {provider!r}")

                record = {
                    "id": f"{task.task_id}__t{trial}__{run_ts}",
                    "task_id": task.task_id,
                    "seed": task.seed,
                    "difficulty": task.difficulty,
                    "trial": trial,
                    "model": model,
                    "config": config,
                    "run_date": run_ts,
                    "prompt": prompt,
                    "raw_response": raw_resp,
                    "api_error": api_err,
                }
                out_f.write(json.dumps(record, ensure_ascii=False) + "\n")
                count += 1
    return count


def import_responses_jsonl(
    tasks_path: Path,
    import_path: Path,
    raw_out_path: Path,
    default_model: str = "external-imported",
    overwrite: bool = False,
) -> int:
    """Import real model responses from an external JSONL file into raw.jsonl format.

    Each input line must include `task_id`, `trial`, and either `raw_response` or `api_error`.
    Optional fields: `id`, `model`, `config`, `run_date`, `prompt`.
    """
    tasks_by_id = {t.task_id: t for t in load_tasks_jsonl(tasks_path)}
    raw_out_path.parent.mkdir(parents=True, exist_ok=True)
    mode = "w" if overwrite else "a"
    now_ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    count = 0

    with import_path.open("r", encoding="utf-8") as in_f, raw_out_path.open(mode, encoding="utf-8") as out_f:
        for line_no, line in enumerate(in_f, start=1):
            line = line.strip()
            if not line:
                continue
            item: dict[str, Any] = json.loads(line)
            task_id = str(item["task_id"])
            if task_id not in tasks_by_id:
                raise ValueError(f"Line {line_no}: unknown task_id {task_id!r} not in {tasks_path}")
            task = tasks_by_id[task_id]
            trial = int(item.get("trial", 1))
            run_date = str(item.get("run_date", now_ts))
            record = {
                "id": str(item.get("id", f"{task_id}__t{trial}__imp{line_no}")),
                "task_id": task_id,
                "seed": task.seed,
                "difficulty": task.difficulty,
                "trial": trial,
                "model": str(item.get("model", default_model)),
                "config": item.get("config", {"source": "imported_jsonl"}),
                "run_date": run_date,
                "prompt": item.get("prompt") or ClassroomSchedulingEnv.format_prompt(task),
                "raw_response": item.get("raw_response"),
                "api_error": item.get("api_error"),
            }
            out_f.write(json.dumps(record, ensure_ascii=False) + "\n")
            count += 1
    return count
