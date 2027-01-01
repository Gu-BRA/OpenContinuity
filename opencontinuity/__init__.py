"""OpenContinuity: local-first data migration verification.

Public SDK surface (stable, semver-tracked from v0.2.0):

    from opencontinuity import audit, verify, build_receipt, export_receipt

Layers:

- Adapters: ``parse_csv`` / ``parse_apple_health`` turn local files into
  ``Dataset`` objects with declared profiles and resource limits.
- Engine: ``reconcile`` pairs source and target datasets deterministically
  and returns an ``AuditResult`` with coverage accounting.
- Receipts: ``build_receipt`` renders the minimized JSON receipt;
  ``verify_receipt`` rechecks a stored receipt against supplied files.
- Workspace: ``build_workspace`` / ``export_receipt`` shape the engine for
  presentation (GUI and CLI); ``load_dataset`` dispatches by profile name.

Everything is local and read-only: no network access, no telemetry, and no
writes to input artifacts. Record values stay private unless explicitly
requested with ``include_values``.
"""
__version__ = "0.2.0a1"

from .apple_health import XmlInputError, parse_apple_health
from .csv_adapter import CsvInputError, parse_csv
from .models import (AppleHealthProfile, CsvProfile, Dataset, InputIssue,
                     Observation, ParseLimits)
from .reconcile import AuditResult, Finding, IdentityPolicy, reconcile
from .report import VerificationMode, build_receipt
from .verify import VerifyInputError, VerifyResult, verify_receipt
from .workspace import (PROFILE_CHOICES, WorkspaceFinding, WorkspaceInputError,
                        WorkspaceReport, build_workspace, export_receipt,
                        load_dataset)

__all__ = [
    "__version__",
    # adapters
    "parse_csv", "parse_apple_health", "CsvInputError", "XmlInputError",
    # models
    "AppleHealthProfile", "CsvProfile", "Dataset", "InputIssue", "Observation", "ParseLimits",
    # engine
    "reconcile", "AuditResult", "Finding", "IdentityPolicy",
    # receipts
    "VerificationMode", "build_receipt",
    "verify_receipt", "VerifyInputError", "VerifyResult",
    # workspace
    "build_workspace", "export_receipt", "load_dataset", "PROFILE_CHOICES",
    "WorkspaceFinding", "WorkspaceReport", "WorkspaceInputError",
]