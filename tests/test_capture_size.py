"""Exercise the checkpoint writer and reader with real temporary files."""
from datetime import datetime, timezone
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "plugins/resumepoint/scripts/checkpoint.py"
SPEC = importlib.util.spec_from_file_location("checkpoint_size_test", SCRIPT)
cp = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(cp)


class CheckpointSizeTests(unittest.TestCase):
    notes = {"goal": "", "next": "Resume the analysis", "verified": ""}
    base = {"checkout": "fixture", "head": "0" * 40, "branch": "main",
            "files": {}, "untracked_count": 0, "excluded_dirty_count": 0}

    def setUp(self):
        self.temp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.root = self.temp / "checkout"
        self.root.mkdir()
        clock = self.enterContext(patch.object(cp, "datetime"))
        clock.now.return_value = datetime(2026, 1, 1, 12, tzinfo=timezone.utc)

    def capture(self, state, name):
        destination = self.temp / name
        with patch.object(cp, "snapshot", return_value=state):
            cp.capture(self.root, destination, self.notes)
        return destination

    def test_serialized_snapshot_over_limit_is_rejected_before_create(self):
        entry = {"state": ".M", "index_evidence": ["1" * 40, "2" * 40],
                 "modes": ["100644"] * 3, "worktree": "sha256:" + "b" * 64}
        # Printable names in allowed-length path components. JSON's escaping
        # expands these; counting characters or paths cannot enforce byte size.
        parent = "/".join(["🐍" * 60] * 8)
        files = {f"{parent}/{i:03d}{'🐍' * 15}.txt": entry for i in range(700)}
        with self.assertRaisesRegex(ValueError, "Checkpoint exceeds"):
            self.capture({**self.base, "files": files}, "oversized.json")
        self.assertFalse((self.temp / "oversized.json").exists())

    def test_exact_limit_round_trips_and_one_byte_smaller_is_rejected(self):
        size_ref = self.capture(self.base, "reference.json").read_bytes()
        with patch.object(cp, "LIMIT", len(size_ref)):
            at_limit = self.capture(self.base, "at-limit.json")
            self.assertEqual(at_limit.read_bytes(), size_ref)
            self.assertEqual(cp.load(at_limit)["state"], self.base)
        with patch.object(cp, "LIMIT", len(size_ref) - 1):
            with self.assertRaisesRegex(ValueError, "Checkpoint exceeds"):
                self.capture(self.base, "one-byte-over.json")
        self.assertFalse((self.temp / "one-byte-over.json").exists())


if __name__ == "__main__":
    unittest.main()
