"""Stdlib evidence gate tests: fixture file bytes, no neural execution claim."""
import hashlib
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from genesis_model.qualification_evidence import validate_training, validate_inference, EvidenceError

ROOT = Path(__file__).resolve().parents[1]


class ModelQualificationEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.ckpt = self.root / "qualification-artifacts/tiny-genesis/genesis.pt"
        self.ckpt.parent.mkdir(parents=True)
        self.ckpt.write_bytes(b"synthetic fixture not model weights")
        self.sha = hashlib.sha256(self.ckpt.read_bytes()).hexdigest()
        self.train = {"schema": "genesis.model-qualification-train/v1",
                      "checkpoint": "qualification-artifacts/tiny-genesis/genesis.pt",
                      "checkpoint_sha256": self.sha, "checkpoint_size_bytes": self.ckpt.stat().st_size,
                      "requested_steps": 5, "steps": 5, "tokens_seen": 320,
                      "manifest": {"timed_out": False, "steps": 5, "tokens_seen": 320},
                      "inspect": {"parameters": 100, "format_version": 1,
                                  "meta": {"steps": 5, "tokens_seen": 320}}}
        self.infer = {"schema": "genesis.model-qualification-inference/v2",
                      "checkpoint_sha256_expected_from_train": self.sha,
                      "checkpoint_sha256_observed": self.sha, "meta_steps": 5,
                      "meta_tokens_seen": 320, "parameters": 100, "format_version": 1,
                      "runtime_demo_verified": True, "completion": "sample", "completion_greedy":"sample",
                      "generation_seconds": 0.1, "generation_greedy_seconds": 0.1,
                      "evaluation_classification": "TRAINING_CORPUS_SMOKE_NOT_HELDOUT",
                      "training_corpus_probe_perplexity":{"scored_tokens":10,"loss":1.0,"perplexity":2.718}}
        self.write_reports()

    def tearDown(self):
        self.temp.cleanup()

    def write_reports(self):
        for name, report in (("train-report.json", self.train), ("infer-report.json", self.infer)):
            (self.ckpt.parent.parent / name).write_text(json.dumps(report))

    def test_valid_synthetic_reports_are_bound(self):
        self.assertEqual(validate_training(self.root)["checkpoint_sha256"], self.sha)
        self.assertEqual(validate_inference(self.root)["checkpoint_sha256_observed"], self.sha)

    def test_changed_weights_rejected_before_inference(self):
        self.ckpt.write_bytes(b"changed bytes")
        with self.assertRaises(EvidenceError):
            validate_training(self.root)

    def test_incomplete_training_rejected(self):
        for key,value in (("steps",4),("tokens_seen",0),("requested_steps",6),("checkpoint_size_bytes",1)):
            original=self.train[key]
            with self.subTest(key=key):
                self.train[key]=value;self.write_reports()
                with self.assertRaises(EvidenceError):
                    validate_training(self.root)
                self.train[key]=original
        self.train["manifest"]["timed_out"]=True;self.write_reports()
        with self.assertRaises(EvidenceError):
            validate_training(self.root)

    def test_inference_wrong_checkpoint_or_metadata_rejected(self):
        for key,value in (("checkpoint_sha256_expected_from_train",None),("checkpoint_sha256_observed","0"*64),
                          ("parameters",101),("meta_steps",4),("runtime_demo_verified",False),
                          ("evaluation_classification","HELD_OUT"),("completion","")):
            original=self.infer[key]
            with self.subTest(key=key):
                self.infer[key]=value;self.write_reports()
                with self.assertRaises(EvidenceError):
                    validate_inference(self.root)
                self.infer[key]=original

    def test_nonfinite_or_missing_metrics_rejected(self):
        self.infer["training_corpus_probe_perplexity"]["loss"]=float("nan")
        self.write_reports()
        with self.assertRaises(EvidenceError):
            validate_inference(self.root)

    def test_pipeline_exit_status_must_propagate(self):
        cmd = "exit 17 | tee /dev/null"
        old = subprocess.run(["bash", "-e", "-c",cmd],check=False)
        fixed = subprocess.run(["bash","-e","-o","pipefail","-c",cmd],check=False)
        self.assertEqual(old.returncode,0)
        self.assertEqual(fixed.returncode,17)
        workflow=(ROOT/".github/workflows/genesis-model-qualification.yml").read_text()
        self.assertIn("shell: bash",workflow)
        self.assertIn("set -euo pipefail",workflow)
        self.assertIn("python -m genesis_model.qualification_evidence",workflow)
        self.assertIn("if-no-files-found: error",workflow)
        self.assertIn("pull_request:",workflow)
        self.assertIn("inputs.steps || '2'",workflow)


if __name__ == "__main__":
    unittest.main()
