"""Local read-only Tkinter workspace for OpenContinuity audits.

Run with ``python3 -m opencontinuity.workspace_app``. The GUI is a
presentation shell over :mod:`opencontinuity.workspace`: it selects local
files and profiles, renders coverage, discrepancy groups and record
references, and can export the minimized JSON receipt. No network access,
no telemetry and no writes to the input artifacts; only the receipt export
and Tk file dialogs touch the outside world, at the user's explicit action.
"""
from __future__ import annotations

try:
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk
except (ImportError, ModuleNotFoundError):  # e.g. Python builds without python-tk
    tk = None

from . import __version__
from .models import CsvProfile
from .reconcile import IdentityPolicy
from .report import VerificationMode
from .workspace import (PROFILE_CHOICES, WorkspaceInputError, WorkspaceReport,
                        build_workspace, export_receipt)

TITLE = f"OpenContinuity Workspace {__version__}"
OUTCOME_ORDER = ("modified", "missing", "unexpected", "equivalent")


class WorkspaceApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.report: WorkspaceReport | None = None
        self._build()

    # ------------------------------------------------------------- layout
    def _build(self) -> None:
        self.root.title(TITLE)
        self.root.geometry("980x640")
        self.root.minsize(760, 480)

        top = ttk.Frame(self.root, padding=(10, 8, 10, 4))
        top.pack(fill="x")
        self._add_file_row(top, 0, "Source", "source_path")
        self._add_file_row(top, 1, "Target", "target_path")

        opts = ttk.Frame(top)
        opts.grid(row=0, column=2, rowspan=2, columnspan=3, sticky="ne", padx=(12, 0))
        ttk.Label(opts, text="Source profile").grid(row=0, column=0, sticky="w")
        ttk.Label(opts, text="Target profile").grid(row=1, column=0, sticky="w")
        self.source_profile = tk.StringVar(value=CsvProfile.DECIMAL_COMMA.value)
        self.target_profile = tk.StringVar(value=CsvProfile.DECIMAL_POINT.value)
        ttk.Combobox(opts, textvariable=self.source_profile, state="readonly", width=16,
                     values=list(PROFILE_CHOICES)).grid(row=0, column=1, padx=(6, 0), pady=1)
        ttk.Combobox(opts, textvariable=self.target_profile, state="readonly", width=16,
                     values=list(PROFILE_CHOICES)).grid(row=1, column=1, padx=(6, 0), pady=1)

        controls = ttk.Frame(self.root, padding=(10, 0, 10, 6))
        controls.pack(fill="x")
        ttk.Label(controls, text="Match by").pack(side="left")
        self.match_by = tk.StringVar(value=IdentityPolicy.EXPLICIT_ID.value)
        ttk.Combobox(controls, textvariable=self.match_by, state="readonly", width=14,
                     values=[p.value for p in IdentityPolicy]).pack(side="left", padx=(6, 14))
        ttk.Label(controls, text="Include values").pack(side="left")
        self.include_values = tk.BooleanVar(value=False)
        ttk.Checkbutton(controls, variable=self.include_values).pack(side="left", padx=(6, 14))
        ttk.Button(controls, text="Run audit", command=self.run_audit).pack(side="left")
        ttk.Button(controls, text="Export receipt…", command=self.export_receipt).pack(side="left", padx=(8, 0))
        self.status = ttk.Label(controls, text="Select two local artifacts to begin.", foreground="#555")
        self.status.pack(side="right")

        body = ttk.PanedWindow(self.root, orient="horizontal")
        body.pack(fill="both", expand=True, padx=10, pady=(0, 4))
        left = ttk.Labelframe(body, text="Discrepancy groups", padding=4)
        right = ttk.Labelframe(body, text="Record references", padding=4)
        body.add(left, weight=1)
        body.add(right, weight=2)

        self.groups = ttk.Treeview(left, columns=("outcome", "count"), show="headings", height=14)
        self.groups.heading("outcome", text="Outcome")
        self.groups.heading("count", text="Records")
        self.groups.column("outcome", width=130)
        self.groups.column("count", width=70, anchor="e")
        self.groups.pack(fill="both", expand=True)
        self.groups.bind("<<TreeviewSelect>>", self._on_group_selected)

        self.detail = tk.Text(right, wrap="word", state="disabled", height=14)
        scroll = ttk.Scrollbar(right, command=self.detail.yview)
        self.detail.configure(yscrollcommand=scroll.set)
        self.detail.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

        bottom = ttk.Frame(self.root, padding=(10, 2, 10, 8))
        bottom.pack(fill="x")
        self.summary = ttk.Label(bottom, text="—", anchor="w", foreground="#333")
        self.summary.pack(side="left")

    def _add_file_row(self, parent: ttk.Frame, row: int, label: str, attr: str) -> None:
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", pady=2)
        var = tk.StringVar(value="")
        setattr(self, attr, var)
        ttk.Entry(parent, textvariable=var, width=44).grid(row=row, column=1, sticky="we", padx=(6, 4))
        ttk.Button(parent, text="Browse…", width=8,
                   command=lambda v=var: self._browse(v)).grid(row=row, column=2, padx=(0, 0))
        parent.columnconfigure(1, weight=1)

    def _browse(self, var: tk.StringVar) -> None:
        path = filedialog.askopenfilename(parent=self.root, title="Select artifact")
        if path:
            var.set(path)

    # -------------------------------------------------------------- actions
    def run_audit(self) -> None:
        source = self.source_path.get().strip()
        target = self.target_path.get().strip()
        if not source or not target:
            messagebox.showinfo("OpenContinuity", "Select both a source and a target artifact.", parent=self.root)
            return
        try:
            report = build_workspace(source, target,
                                     source_profile=self.source_profile.get(),
                                     target_profile=self.target_profile.get(),
                                     mode=VerificationMode.PREFLIGHT.value,
                                     match_by=self.match_by.get(),
                                     include_values=self.include_values.get())
        except WorkspaceInputError as exc:
            self.report = None
            self._clear_detail()
            self.summary.configure(text="—")
            self.status.configure(text="Input error", foreground="#a40")
            messagebox.showerror("OpenContinuity workspace", str(exc), parent=self.root)
            return
        self.report = report
        self._render()
        self.status.configure(
            text=f"{'passed' if report.passed else 'findings'} · {len(report.findings)} finding(s)",
            foreground="#262" if report.passed else "#a40")

    def export_receipt(self) -> None:
        if self.report is None:
            messagebox.showinfo("OpenContinuity", "Run an audit before exporting a receipt.", parent=self.root)
            return
        path = filedialog.asksaveasfilename(parent=self.root, title="Export receipt",
                                            defaultextension=".json",
                                            initialfile="opencontinuity-receipt.json")
        if not path:
            return
        try:
            export_receipt(self.report, path)
        except OSError as exc:
            messagebox.showerror("OpenContinuity workspace", f"Could not write receipt:\n{exc}", parent=self.root)
            return
        self.status.configure(text="Receipt exported", foreground="#262")

    # ------------------------------------------------------------- rendering
    def _render(self) -> None:
        report = self.report
        assert report is not None
        self.groups.delete(*self.groups.get_children())
        grouped: dict[str, list] = {}
        for finding in report.findings:
            grouped.setdefault(finding.outcome, []).append(finding)
        for outcome in OUTCOME_ORDER:
            items = grouped.pop(outcome, [])
            if not items:
                continue
            self.groups.insert("", "end", iid=outcome, values=(outcome, len(items)))
        for outcome, items in sorted(grouped.items()):
            self.groups.insert("", "end", iid=outcome, values=(outcome, len(items)))
        self.summary.configure(text=(
            f"coverage: {report.coverage}  ·  "
            f"accounted source/target: {report.source_accounted}/{report.target_accounted}  ·  "
            f"identity: {report.identity_policy}  ·  mode: {report.verification_mode}"))
        self.detail.configure(state="normal")
        self.detail.delete("1.0", "end")
        self.detail.insert("end", "Select a discrepancy group.\n")
        self.detail.configure(state="disabled")
        if self.groups.get_children():
            self.groups.selection_set(self.groups.get_children()[0])

    def _on_group_selected(self, _event) -> None:
        if self.report is None:
            return
        selection = self.groups.selection()
        if not selection:
            return
        outcome = selection[0]
        findings = [f for f in self.report.findings if f.outcome == outcome]
        lines = [f"{outcome} — {len(findings)} record(s)\n"]
        for finding in findings:
            label = finding.record_id or "(no record id)"
            lines.append(f"\n{label}")
            lines.append(f"  outcome: {finding.outcome}")
            if finding.issue_code:
                lines.append(f"  issue: {finding.issue_code} ({finding.source_side or 'paired'})")
            lines.append(f"  source rows: {', '.join(map(str, finding.source_rows)) or '—'}")
            lines.append(f"  target rows: {', '.join(map(str, finding.target_rows)) or '—'}")
            if finding.changed_fields:
                lines.append(f"  changed: {', '.join(finding.changed_fields)}")
            if not self.report.includes_record_values:
                lines.append("  record values: hidden (run with Include values to show)")
            else:
                for side, records in (("source", finding.source_records), ("target", finding.target_records)):
                    for record in records:
                        pairs = ", ".join(f"{k}={v}" for k, v in sorted(record.items()))
                        lines.append(f"  {side}: {pairs}")
        self.detail.configure(state="normal")
        self.detail.delete("1.0", "end")
        self.detail.insert("end", "\n".join(lines))
        self.detail.configure(state="disabled")

    def _clear_detail(self) -> None:
        self.groups.delete(*self.groups.get_children())
        self.detail.configure(state="normal")
        self.detail.delete("1.0", "end")
        self.detail.insert("end", "Audit failed or was not run.\n")
        self.detail.configure(state="disabled")


def main() -> int:
    if tk is None:
        import sys
        print("OpenContinuity workspace needs Tkinter (python-tk).\n"
              "macOS: brew install python-tk@<version>   ·   Debian/Ubuntu: apt install python3-tk",
              file=sys.stderr)
        return 2
    root = tk.Tk()
    WorkspaceApp(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())