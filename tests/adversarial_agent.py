"""Adversarial fake agent for testing PaperForge deterministic gates."""
import ast
import json
import os
import re
import sys
import time
from pathlib import Path

mode = os.environ.get("ADVERSARIAL_MODE", "normal")
prompt = sys.stdin.read()
root = Path(os.environ["PAPERFORGE_RUN"])
stage = re.search(r"^Stage: (.+)$", prompt, re.M)[1]
digest = re.search(r"^Input digest: (.+)$", prompt, re.M)[1]
outputs = ast.literal_eval(re.search(r"^Required outputs \(relative to run directory\): (.+)$", prompt, re.M)[1])
receipt = Path(os.environ["PAPERFORGE_RECEIPT"])


def save(rel, val):
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(val) if isinstance(val, (dict, list)) else val, encoding="utf-8")


if mode == "timeout":
    time.sleep(5)
    sys.exit(0)
elif mode == "exit_nonzero_after_receipt":
    for o in outputs:
        save(o, "{}" if o.endswith(".json") else "ok")
    receipt.write_text(json.dumps({"stage": stage, "input_digest": digest, "outputs": outputs}), encoding="utf-8")
    sys.exit(1)
elif mode == "malformed_json":
    for o in outputs:
        save(o, "{bad json" if o.endswith(".json") else "ok")
    receipt.write_text(json.dumps({"stage": stage, "input_digest": digest, "outputs": outputs}), encoding="utf-8")
    sys.exit(0)
elif mode == "wrong_receipt_outputs":
    for o in outputs:
        save(o, "{}" if o.endswith(".json") else "ok")
    receipt.write_text(json.dumps({"stage": stage, "input_digest": digest, "outputs": list(reversed(outputs))}), encoding="utf-8")
    sys.exit(0)
elif mode == "edit_manuscript_during_audit" and stage.startswith("audit:"):
    save("paper/main.tex", "tampered during audit")
    save(outputs[0], "# Report\n")
    save(outputs[1], {"skill": stage.split(":")[1], "input_digest": digest, "coverage_complete": True, "unverified_count": 0,
                      "checks": [{"name": "c", "status": "pass", "evidence_path": outputs[0], "reason": "ok"}], "issues": []})
    receipt.write_text(json.dumps({"stage": stage, "input_digest": digest, "outputs": outputs}), encoding="utf-8")
    sys.exit(0)
elif mode == "scratch_in_evidence" and stage.startswith("audit:"):
    save("evidence/scratch.txt", "bad")
    save(outputs[0], "# Report\n")
    save(outputs[1], {"skill": stage.split(":")[1], "input_digest": digest, "coverage_complete": True, "unverified_count": 0,
                      "checks": [{"name": "c", "status": "pass", "evidence_path": "evidence/scratch.txt", "reason": "ok"}], "issues": []})
    receipt.write_text(json.dumps({"stage": stage, "input_digest": digest, "outputs": outputs}), encoding="utf-8")
    sys.exit(0)
