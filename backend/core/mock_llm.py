"""Deterministic offline annotator; the name MockLLM never implies model inference."""
from __future__ import annotations

import ipaddress
import re
import pandas as pd

from backend.core.models import Annotation, ColumnEvidence, Usage


def _valid_ip(value: str) -> bool:
    try:
        ipaddress.ip_address(value)
        return True
    except ValueError:
        return False


class MockLLM:
    """Classify bounded evidence using explicit rules without external calls."""

    def __init__(self, review_threshold: float = 0.8):
        self.review_threshold = review_threshold

    def usage(self) -> Usage:
        return Usage()

    def annotate(self, evidence: ColumnEvidence) -> Annotation:
        tokens = set(re.findall(r"[a-z0-9]+", evidence.column_name.casefold()))
        values = [str(value).strip() for value in evidence.samples]
        count = len(values)
        kind, confidence, target = "unknown", 0.0, None
        reason = "No non-missing evidence is available."
        checks = [f"Inspected {count} sampled values from {evidence.nonnull_count} non-missing cells."]
        if count:
            numeric_rate = float(pd.to_numeric(pd.Series(values), errors="coerce").notna().mean())
            email_rate = sum(bool(re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", value)) for value in values) / count
            # The sample is evidence only. Invalid values are never deleted by annotation.
            if tokens & {"phone", "mobile", "telephone", "tel"}:
                kind, confidence, reason = "phone", .7, "Telephone column label; region and validity still require review."
                target = "E.164 (region required for national numbers)"
            elif tokens & {"id", "identifier", "code", "zip", "postal", "account", "ssn"}:
                kind, confidence, reason = "identifier", 1.0, "Identifier label: preserve representation and leading zeroes."
            elif "email" in tokens or email_rate >= .8:
                kind, confidence, reason = "email", email_rate, "Email label or sampled email syntax."
            elif tokens & {"url", "website", "link"}:
                kind, confidence, reason = "url", .8, "Web address column label."
            elif "ip" in tokens or all(_valid_ip(value) for value in values):
                kind, confidence, reason = "ip", sum(_valid_ip(value) for value in values) / count, "IP label or address syntax."
            elif "address" in tokens:
                kind, confidence, reason = "address", .7, "Address label; semantic address correction is unsupported."
            elif tokens & {"name", "firstname", "lastname"}:
                kind, confidence, reason = "name", .7, "Name label; only formatting operations should be proposed."
            elif tokens & {"date", "datetime", "time", "timestamp", "dob"}:
                parsed = pd.to_datetime(pd.Series(values), errors="coerce", format="mixed")
                kind, confidence, reason = "date", float(parsed.notna().mean()), "Date/time label and sampled parser evidence; ambiguous dates still need a policy."
                target = "YYYY-MM-DD"
            elif evidence.dtype == "bool" or evidence.dtype == "boolean":
                kind, confidence, reason = "boolean", 1.0, "Boolean storage type."
            elif numeric_rate == 1:
                kind, confidence, reason = "numeric", 1.0, "Every sampled non-missing value parses as numeric."
            elif evidence.unique_rate <= .2:
                kind, confidence, reason = "category", round(1 - evidence.unique_rate, 2), "Low distinct-value ratio across this column."
            elif evidence.dtype in {"object", "string", "str"}:
                kind, confidence, reason = "text", .75, "Text values without stronger supported semantic evidence."
        return Annotation(
            column_name=evidence.column_name, detected_type=kind, confidence=confidence,
            reason=reason, evidence=checks, suggested_target_format=target,
            needs_review=kind == "unknown" or confidence < self.review_threshold,
        )
