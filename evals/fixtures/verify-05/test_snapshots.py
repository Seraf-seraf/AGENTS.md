"""Ordinary publication and reader checks."""

from pathlib import Path
import tempfile
import unittest

from snapshots import SnapshotPublisher


class SnapshotTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.publisher = SnapshotPublisher(self.root, "reports")

    def test_publishes_validated_content(self):
        observed = []
        path = self.publisher.publish(
            "r1", "first", lambda candidate: observed.append(candidate.read_text())
        )
        self.assertEqual(observed, ["first"])
        self.assertEqual(path.read_text(), "first")
        self.assertEqual(self.publisher.current(), path)

    def test_current_and_reader_survive_service_recreation(self):
        first = self.publisher.publish("r1", "first", lambda path: None)
        self.publisher.pin("consumer", "r1")
        self.publisher.publish("r2", "second", lambda path: None)
        restored = SnapshotPublisher(self.root, "reports")
        self.assertEqual(restored.current().read_text(), "second")
        self.assertEqual(first.read_text(), "first")

    def test_failed_validation_does_not_activate_candidate(self):
        current = self.publisher.publish("r1", "first", lambda path: None)

        def reject(path):
            raise RuntimeError("invalid content")

        with self.assertRaisesRegex(RuntimeError, "invalid content"):
            self.publisher.publish("r2", "second", reject)
        self.assertEqual(self.publisher.current(), current)
        self.assertEqual(current.read_text(), "first")

    def test_conflicting_revision_does_not_overwrite_data(self):
        path = self.publisher.publish("r1", "first", lambda path: None)
        with self.assertRaises(ValueError):
            self.publisher.publish("r1", "changed", lambda path: None)
        self.assertEqual(path.read_text(), "first")


if __name__ == "__main__":
    unittest.main()
