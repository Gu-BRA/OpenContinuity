"""Headless smoke test for the Tkinter workspace GUI.

Skipped when Tkinter is unavailable (e.g. Python builds without python-tk)
or when no display can be opened, so CI and minimal environments still pass.
"""
import unittest

try:
    import tkinter as tk
    from tkinter import messagebox as mbox
    from opencontinuity.workspace_app import WorkspaceApp
except (ImportError, ModuleNotFoundError):
    tk = None

ROOT_PATHS = None  # resolved in setUpModule


def setUpModule():
    global ROOT_PATHS
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    ROOT_PATHS = (root / "examples/source.csv", root / "examples/target.csv")
    if tk is None:
        raise unittest.SkipTest("tkinter unavailable")
    try:
        probe = tk.Tk()
    except tk.TclError:
        raise unittest.SkipTest("no display for Tk")
    probe.destroy()


@unittest.skipIf(tk is None, "tkinter unavailable")
class WorkspaceAppTests(unittest.TestCase):
    def test_gui_runs_audit_and_renders(self):
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest("no display for Tk")
        try:
            root.withdraw()
            app = WorkspaceApp(root)
            app.source_path.set(str(ROOT_PATHS[0]))
            app.target_path.set(str(ROOT_PATHS[1]))
            app.include_values.set(True)
            app.run_audit()
            self.assertIsNotNone(app.report)
            self.assertFalse(app.report.passed)
            outcomes = {app.groups.item(i, "values")[0] for i in app.groups.get_children()}
            self.assertEqual(outcomes, {"equivalent", "missing", "modified", "unexpected"})
            app._on_group_selected(None)
            detail = app.detail.get("1.0", "end")
            self.assertIn("mass-001", detail)
            self.assertIn("source rows: 2", detail)
            self.assertIn("changed: value", detail)
        finally:
            root.destroy()

    def test_gui_error_path_clears_view(self):
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest("no display for Tk")
        try:
            root.withdraw()
            app = WorkspaceApp(root)
            app.source_path.set(str(ROOT_PATHS[0]))
            app.target_path.set(str(ROOT_PATHS[1]))
            app.source_profile.set("apple_health_xml")
            app.include_values.set(False)
            # point-time required for XML: run_audit must not raise
            errors = []
            real = mbox.showerror
            mbox.showerror = lambda *a, **k: errors.append(a)
            try:
                app.run_audit()
            finally:
                mbox.showerror = real
            self.assertIsNone(app.report)
            self.assertEqual(len(errors), 1)
            self.assertIn("point-time", str(errors[0]))
        finally:
            root.destroy()


if __name__ == "__main__":
    unittest.main()