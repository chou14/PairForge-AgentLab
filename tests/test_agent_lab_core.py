from pathlib import Path
import tempfile
import unittest

from pairforge_lab.hermes_adapter import export_hermes_bundle
from pairforge_lab.mentor import generate_digest
from pairforge_lab.reconcile import reconcile_initiative
from pairforge_lab.storage import LabStore
from pairforge_lab.world_model import design_experiment, validate_world


class AgentLabCoreTests(unittest.TestCase):
    def test_correction_reconciles_claim(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = LabStore(Path(tmp))
            store.initialize()
            initiative = store.create_initiative("test", "goal")
            session = store.open_session(initiative, "hermes", "explorer")
            old = store.add_event(
                initiative, session, "assumption", "EXPLORE", "more is better",
                claim_key="context", claim_value="more", blocking=True
            )
            store.add_event(
                initiative, session, "correction", "MODEL", "structure matters",
                claim_key="context", claim_value="structured", supersedes_event_id=old
            )
            snap = reconcile_initiative(store, initiative)
            self.assertEqual(snap["canonical_claims"]["context"], "structured")
            self.assertEqual(snap["status"], "ACTIVE")

    def test_causal_cycle_detection_and_experiment(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = LabStore(Path(tmp))
            store.initialize()
            initiative = store.create_initiative("world", "goal")
            a = store.add_node(initiative, "A", "variable", "")
            b = store.add_node(initiative, "B", "outcome", "")
            edge = store.add_edge(
                initiative, a, b, "causes", 0.8, "mechanism", "evidence"
            )
            valid = validate_world(store, initiative)
            self.assertTrue(valid["valid"])
            experiment = design_experiment(store, initiative, edge)
            self.assertTrue(experiment["experiment_id"])

            store.add_edge(initiative, b, a, "causes", 0.7, "reverse", "test")
            invalid = validate_world(store, initiative)
            self.assertTrue(invalid["cycle_detected"])

    def test_mentor_and_hermes_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            store = LabStore(root)
            store.initialize()
            initiative = store.create_initiative("learn", "goal")
            digest = generate_digest(store, initiative)
            self.assertTrue(Path(digest["digest"]).exists())
            bundle = export_hermes_bundle(store, initiative, root / "export")
            self.assertTrue(Path(bundle["context"]).exists())
            self.assertTrue(Path(bundle["skill"]).exists())


if __name__ == "__main__":
    unittest.main()
