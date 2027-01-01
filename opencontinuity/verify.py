"""Independent recheck of a receipt against caller-supplied input files.

The receipt and the files are both treated as untrusted inputs: verification
recomputes digests, re-parses the artifacts with the recorded adapters and
policies, reruns reconciliation and compares the regenerated report against
the stored one. Mismatched digests, adapter or policy versions, or findings
are reported without exposing personal values unless requested.
"""
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import __version__
from .apple_health import XmlInputError, parse_apple_health
from .csv_adapter import CsvInputError, parse_csv
from .models import AppleHealthProfile, CsvProfile, Dataset
from .reconcile import IdentityPolicy, reconcile
from .report import VerificationMode, build_receipt

RECEIPT_VERSION = "0.1"


class VerifyInputError(ValueError):
    """Fatal receipt input, structure or resource failure."""


@dataclass(frozen=True, slots=True)
class VerifyResult:
    passed: bool
    receipt_path: Path
    source: Dataset
    target: Dataset
    audit: Any
    receipt: dict[str, Any]
    regenerated: dict[str, Any]
    mismatches: tuple[str, ...]


def _load(receipt: dict[str, Any], side: str, path: Path) -> Dataset:
    artifact = receipt.get("artifacts", {}).get(side)
    if not isinstance(artifact, dict):
        raise VerifyInputError(f"Receipt has no artifact entry for {side}.")
    adapter = artifact.get("adapter")
    profile = artifact.get("profile")
    try:
        if adapter == "apple-health-xml":
            return parse_apple_health(path)
        if adapter == "csv":
            return parse_csv(path, CsvProfile(profile))
    except (CsvInputError, XmlInputError) as exc:
        raise VerifyInputError(f"{side}: {exc}") from exc
    raise VerifyInputError(f"Receipt artifact {side} declares unknown adapter {adapter!r}.")


def verify_receipt(receipt_path: Path, source_path: Path, target_path: Path,
                   *, include_values: bool = False) -> VerifyResult:
    """Recheck a receipt; every check fails closed and is reported, not guessed."""
    try:
        raw = Path(receipt_path).read_bytes()
    except OSError as exc:
        raise VerifyInputError("Receipt file is unreadable.") from exc
    if len(raw) > 8 * 1024 * 1024:
        raise VerifyInputError("Receipt exceeds the 8 MiB limit.")
    try:
        receipt = json.loads(raw.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise VerifyInputError("Receipt is not valid UTF-8 JSON.") from exc
    if not isinstance(receipt, dict):
        raise VerifyInputError("Receipt must be a JSON object.")

    mismatches: list[str] = []
    if receipt.get("receipt_version") != RECEIPT_VERSION:
        mismatches.append(f"receipt_version: expected {RECEIPT_VERSION}, receipt declares {receipt.get('receipt_version')!r}")
    if receipt.get("software_version") != __version__:
        mismatches.append(f"software_version: receipt declares {receipt.get('software_version')!r}")
    mode_value = receipt.get("verification_mode")
    try:
        mode = VerificationMode(mode_value)
    except ValueError:
        raise VerifyInputError(f"Receipt declares unknown verification mode {mode_value!r}.") from None
    policy_value = receipt.get("identity_policy")
    try:
        policy = IdentityPolicy(policy_value)
    except ValueError:
        raise VerifyInputError(f"Receipt declares unknown identity policy {policy_value!r}.") from None

    source = _load(receipt, "source", source_path)
    target = _load(receipt, "target", target_path)
    for side, dataset in (("source", source), ("target", target)):
        artifact = receipt["artifacts"][side]
        if artifact.get("sha256") != dataset.input_sha256:
            mismatches.append(f"{side}: sha256 mismatch (receipt {artifact.get('sha256')!r})")
        if artifact.get("size_bytes") != dataset.size_bytes:
            mismatches.append(f"{side}: size_bytes mismatch (receipt {artifact.get('size_bytes')!r})")
        if artifact.get("adapter_version") != "0.1":
            mismatches.append(f"{side}: adapter_version mismatch (receipt declares {artifact.get('adapter_version')!r})")
        if artifact.get("record_count") != dataset.input_count:
            mismatches.append(f"{side}: record_count mismatch (receipt {artifact.get('record_count')!r})")

    audit = reconcile(source, target, identity_policy=policy)
    regenerated = build_receipt(audit, mode, include_values=include_values)
    if regenerated["policy_id"] != receipt.get("policy_id"):
        mismatches.append(f"policy_id: receipt declares {receipt.get('policy_id')!r}")
    if regenerated["passed"] != receipt.get("passed"):
        mismatches.append("passed: recomputed result differs from the receipt")
    if regenerated["coverage"] != receipt.get("coverage"):
        mismatches.append("coverage: recomputed coverage differs from the receipt")
    summary = regenerated["summary"]
    old_summary = receipt.get("summary")
    if not isinstance(old_summary, dict) or old_summary.get("findings") != summary["findings"] \
            or old_summary.get("source_accounted") != summary["source_accounted"] \
            or old_summary.get("target_accounted") != summary["target_accounted"]:
        mismatches.append("summary: recomputed findings or accounting differ from the receipt")
    if len(regenerated["findings"]) != len(receipt.get("findings", [])):
        mismatches.append("findings: recomputed finding count differs from the receipt")

    return VerifyResult(not mismatches, Path(receipt_path), source, target, audit,
                        receipt, regenerated, tuple(mismatches))