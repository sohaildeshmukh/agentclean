"""Reproducible local-vs-direct-LLM benchmark; provider calls require explicit env configuration."""
from __future__ import annotations

import json
import os
import time
import urllib.request
from dataclasses import asdict, dataclass

import pandas as pd
from backend.workflow import run_workflow

DIRTY = [
    {"name": " ada lovelace ", "email": " ADA@EXAMPLE.COM ", "phone": "+1 (415) 555-0100", "date": "Jan 2, 2025", "category": " gold ", "amount": "12.5"},
    {"name": "Grace Hopper", "email": "grace@example.com", "phone": "4155550101", "date": "2025/01/03", "category": "gold", "amount": "20"},
    {"name": " ada lovelace ", "email": " ADA@EXAMPLE.COM ", "phone": "+1 (415) 555-0100", "date": "Jan 2, 2025", "category": " gold ", "amount": "12.5"},
]
EXPECTED = [
    {"name": "ada lovelace", "email": "ada@example.com", "phone": "+14155550100", "date": "2025-01-02", "category": "gold", "amount": 12.5},
    {"name": "Grace Hopper", "email": "grace@example.com", "phone": "4155550101", "date": "2025-01-03", "category": "gold", "amount": 20.0},
]

@dataclass
class Measurement:
    method: str
    accuracy: float | None
    elapsed_ms: float
    retries: int | None
    cost_usd: float | None
    input_tokens: int | None = None
    output_tokens: int | None = None
    status: str = "measured"


def _accuracy(records):
    if len(records) != len(EXPECTED):
        return sum(len(r) for r in EXPECTED) and 0.0
    total = sum(len(row) for row in EXPECTED)
    correct = sum(1 for actual, expected in zip(records, EXPECTED) for key, value in expected.items()
                  if str(actual.get(key)) == str(value))
    return round(correct / total, 4)


def _direct_llm():
    key, model = os.getenv("OPENAI_API_KEY"), os.getenv("OPENAI_MODEL")
    if not key or not model:
        return Measurement("direct_llm", None, 0, None, None, status="not_configured")
    prompt = (
        "Standardize these rows to the schema and exact ground-truth conventions shown in the examples. "
        "Return only a JSON array with keys name,email,phone,date,category,amount. Preserve all distinct rows; "
        "remove exact duplicate rows. Normalize email to lowercase, phone to digits (preserve leading plus), "
        "date to YYYY-MM-DD, categories to the most frequent spelling, amount to number. Invalid values remain unchanged.\n"
        "Examples: date Jan 2, 2025 => 2025-01-02; email ADA@EXAMPLE.COM => ada@example.com; "
        "phone +1 (415) 555-0100 => +14155550100; category gold/Gold => gold when lowercase is more frequent in the input.\nInput rows:\n" + json.dumps(DIRTY)
    )
    body = json.dumps({"model": model, "temperature": 0, "messages": [{"role": "user", "content": prompt}]}).encode()
    request = urllib.request.Request("https://api.openai.com/v1/chat/completions", body,
                                     {"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    started = time.perf_counter()
    with urllib.request.urlopen(request, timeout=90) as response:
        result = json.loads(response.read())
    elapsed = (time.perf_counter() - started) * 1000
    usage = result.get("usage", {})
    text = result["choices"][0]["message"]["content"].strip()
    if text.startswith("```"):
        text = text.strip("`"); text = text.removeprefix("json").strip()
    rows = json.loads(text)
    input_tokens, output_tokens = usage.get("prompt_tokens"), usage.get("completion_tokens")
    in_price, out_price = os.getenv("OPENAI_INPUT_COST_PER_MILLION"), os.getenv("OPENAI_OUTPUT_COST_PER_MILLION")
    cost = None
    if input_tokens is not None and output_tokens is not None and in_price and out_price:
        cost = (input_tokens * float(in_price) + output_tokens * float(out_price)) / 1_000_000
    return Measurement("direct_llm", _accuracy(rows), round(elapsed, 2), 0, cost,
                       input_tokens, output_tokens, "measured" if cost is not None else "measured_cost_unconfigured")


def run_benchmark():
    dirty = pd.DataFrame(DIRTY)
    started = time.perf_counter()
    result = run_workflow(dirty, {"goal": "trim whitespace and normalize dates", "target_date_format": "YYYY-MM-DD",
                                  "remove_duplicates": True, "trim_text": True, "normalize_dates": True,
                                  "convert_numeric": True, "normalize_identifiers": True,
                                  "normalize_categories": True, "email_lowercase_local": True, "winsorize_outliers": False,
                                  "missing_strategy": "keep"})
    elapsed = (time.perf_counter() - started) * 1000
    local_rows = result["dataframe"].to_dict(orient="records")
    local_accuracy = _accuracy(local_rows)
    measurements = [Measurement("dataagent", local_accuracy, round(elapsed, 2),
                                sum(1 for item in result["trace"] if item.get("status") == "retry"), 0.0),
                    _direct_llm()]
    report = {"dataset": "synthetic-known-ground-truth-v1", "cells": sum(len(r) for r in EXPECTED),
              "ground_truth_rows": len(EXPECTED), "measurements": [asdict(item) for item in measurements],
              "note": "Cost is reported only when configured with actual provider token prices. Do not compare runs across different models or configurations."}
    return report

def main():
    print(json.dumps(run_benchmark(), indent=2))

if __name__ == "__main__":
    main()
