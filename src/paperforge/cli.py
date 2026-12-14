from __future__ import annotations
import argparse
import json
import re
import shutil
import sys
import zipfile
from pathlib import Path
from .io import Blocked, read, write, sha, lock, event, now
from .engine import run, snapshot, resolve_agent_command
from .literature import merge, ingest
from .prompts import SKILLS

def init(args):
    repo = Path(args.repo).resolve()
    if not repo.is_dir():
        raise Blocked("Repository directory does not exist")
    root = Path(args.run_dir).resolve() if args.run_dir else repo / ".paperforge" / args.name
    if root.exists() and any(root.iterdir()):
        raise Blocked("Run directory is not empty; choose another name or resume")
    command = json.loads(args.agent_command) if args.agent_command else None
    if command is not None and (not isinstance(command, list) or not command or not all(isinstance(x, str) and x for x in command)):
        raise Blocked("agent-command must be a nonempty JSON array of executable and arguments")
    if args.max_rounds < 2 or args.pages_per_query < 1:
        raise Blocked("max-rounds must be >=2 and pages-per-query >=1")
    root.mkdir(parents=True, exist_ok=True)
    for folder in ("literature", "evidence", "paper", "audits", "repairs", "logs", "tasks", "receipts"):
        (root / folder).mkdir(exist_ok=True)
    write(root / "config.json", {"schema_version": "1.0", "repo": str(repo), "topic": args.topic,
          "paper_type": args.type, "venue": args.venue, "agent_command": command,
          "agent_timeout_seconds": 3600, "providers": ["openalex", "arxiv"],
          "pages_per_query": args.pages_per_query, "ocr": args.ocr, "max_rounds": args.max_rounds,
          "required_clean_rounds": 2, "max_stagnant_rounds": 2,
          "overfull_threshold_pt": 1.0, "build_ignore_patterns": []})
    write(root / "state.json", {"stage": "plan", "round": 1, "status": "initialized", "clean_rounds": 0})
    return {"run_directory": str(root), "next": f'paperforge run "{root}"'}

def validate_config(c):
    if c.get("paper_type") not in {"research", "narrative-review", "scoping-review", "systematic-review"}:
        raise Blocked("Invalid paper_type")
    for key in ("max_rounds", "pages_per_query", "agent_timeout_seconds", "required_clean_rounds", "max_stagnant_rounds"):
        if type(c.get(key)) is not int or c[key] < 1:
            raise Blocked("Invalid positive integer config: " + key)
    if c["required_clean_rounds"] < 2:
        raise Blocked("At least two clean audit rounds are required")
    if not isinstance(c.get("providers"), list) or any(p not in {"openalex", "arxiv"} for p in c["providers"]):
        raise Blocked("Unknown discovery provider")
    cmd = c.get("agent_command")
    if cmd is not None and (not isinstance(cmd, list) or not cmd or not all(isinstance(x, str) and x for x in cmd)):
        raise Blocked("agent_command must be null or a JSON argv array")
    if "agent_commands" in c:
        cmds = c["agent_commands"]
        if not isinstance(cmds, dict):
            raise Blocked("agent_commands must be a JSON object")
        for k, v in cmds.items():
            if k == "audit" and isinstance(v, dict):
                for sk, sv in v.items():
                    if not isinstance(sv, list) or not sv or not all(isinstance(x, str) and x for x in sv):
                        raise Blocked(f"agent_commands.audit.{sk} must be a non-empty argv array")
            elif not isinstance(v, list) or not v or not all(isinstance(x, str) and x for x in v):
                raise Blocked(f"agent_commands.{k} must be a non-empty argv array")
    if "agent_timeouts" in c:
        ts = c["agent_timeouts"]
        if not isinstance(ts, dict) or any(type(v) is not int or v < 1 for v in ts.values()):
            raise Blocked("agent_timeouts must map stage names to positive integers")
    if not Path(c["repo"]).is_dir():
        raise Blocked("Repository path is unavailable")
    if "overfull_threshold_pt" in c:
        th = c["overfull_threshold_pt"]
        if isinstance(th, bool) or not isinstance(th, (int, float)) or th < 0:
            raise Blocked("overfull_threshold_pt must be a non-negative number")
    if "build_ignore_patterns" in c:
        pats = c["build_ignore_patterns"]
        if not isinstance(pats, list) or not all(isinstance(p, str) for p in pats):
            raise Blocked("build_ignore_patterns must be a list of regex strings")
        for p in pats:
            try:
                re.compile(p)
            except re.error as exc:
                raise Blocked(f"Invalid regex in build_ignore_patterns ({p}): {exc}") from exc

def main(argv=None):
    parser = argparse.ArgumentParser(description="PaperForge research-paper orchestration")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("init", help="Create a repository-specific run")
    p.add_argument("--repo", default=".")
    p.add_argument("--run-dir")
    p.add_argument("--name", default="paper")
    p.add_argument("--topic", default="", help="Infer from codebase when omitted")
    p.add_argument("--type", choices=["research", "narrative-review", "scoping-review", "systematic-review"], default="research")
    p.add_argument("--venue", default="")
    p.add_argument("--agent-command", help='JSON argument array; prompt sent on stdin, shell=False')
    p.add_argument("--max-rounds", type=int, default=8)
    p.add_argument("--pages-per-query", type=int, default=2)
    p.add_argument("--ocr", action="store_true")
    for name in ("run", "status", "recheck", "retry-ingest"):
        q = sub.add_parser(name); q.add_argument("run_dir")
    p = sub.add_parser("import-pdf", help="Add a lawfully obtained local paper before discovery")
    p.add_argument("run_dir"); p.add_argument("pdf"); p.add_argument("--title", required=True)
    p.add_argument("--doi", default=""); p.add_argument("--source-url", default="")
    p = sub.add_parser("export", help="Export own manuscript and audit records; excludes third-party full text")
    p.add_argument("run_dir"); p.add_argument("--out", required=True)
    p = sub.add_parser("waive", help="Waive a minor/nit audit issue with author sign-off")
    p.add_argument("run_dir"); p.add_argument("issue_key"); p.add_argument("--reason", required=True); p.add_argument("--author", required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "init":
            result = init(args)
        else:
            root = Path(args.run_dir).resolve()
            config = read(root / "config.json"); validate_config(config)
            if args.command == "run":
                result = run(root)
            elif args.command == "status":
                result = read(root / "state.json")
                if result["stage"] == "done":
                    result["artifacts_unchanged"] = result.get("final_digest") == snapshot(root, config)
                result["pending_task"] = read(root / "pending.json") if (root / "pending.json").exists() else None
                stages_to_check = ["plan", "screen", "evidence", "draft", "repair"] + [f"audit:{s}" for s in SKILLS]
                cmds_used = {json.dumps(resolve_agent_command(config, st)) for st in stages_to_check}
                if len(cmds_used) == 1 and cmds_used != {"null"}:
                    result["self_grading_warning"] = "All stages use the identical agent_command (self-grading risk)."
            elif args.command == "retry-ingest":
                with lock(root):
                    state = read(root / "state.json")
                    if state["stage"] != "ingest":
                        raise Blocked(f"retry-ingest is only valid at stage 'ingest' (current stage: {state['stage']})")
                    ingest(root, config, unresolved_only=True)
                    state["stage"] = "evidence"
                    state["status"] = "running"
                    state.pop("blocked_reason", None)
                    write(root / "state.json", state)
                    event(root, "retry_ingest_resolved")
                result = run(root)
            elif args.command == "recheck":
                with lock(root):
                    state = read(root / "state.json")
                    if not (root / "paper/main.pdf").exists():
                        raise Blocked("No manuscript to recheck; resume the unfinished stages")
                    state.update(stage="build", round=state["round"] + 1, auditor_index=0, clean_rounds=0, status="running")
                    state.pop("audit_digest", None); state.pop("final_digest", None); state.pop("blocked_reason", None)
                    (root / "pending.json").unlink(missing_ok=True)
                    write(root / "state.json", state)
                    result = state
            elif args.command == "import-pdf":
                with lock(root):
                    state = read(root / "state.json")
                    if state["stage"] not in {"plan", "discover"}:
                        raise Blocked("Import before discovery; later literature changes require a new run")
                    import pymupdf
                    with pymupdf.open(args.pdf) as doc:
                        if not len(doc) or doc.needs_pass:
                            raise Blocked("PDF is empty or encrypted")
                    path = root / "literature/additional.json"
                    records = read(path) if path.exists() else []
                    record = merge([{"title": args.title, "doi": args.doi, "source_url": args.source_url,
                                     "pdf_urls": [], "discovered_by": ["local-import"]}])[0]
                    records = merge(records + [record])
                    target = root / "literature/pdfs" / (record["id"] + ".pdf")
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(args.pdf, target)
                    write(path, records)
                    result = {"id": record["id"], "pdf_sha256": sha(target)}
            elif args.command == "waive":
                with lock(root):
                    issues_path = root / "issues.json"
                    ledger = read(issues_path, expect=dict) if issues_path.is_file() else {}
                    if args.issue_key not in ledger:
                        raise Blocked(f"Issue key not found in issues.json: {args.issue_key}")
                    hist = ledger[args.issue_key].get("history") or []
                    sev = hist[-1].get("severity") if hist else None
                    if sev not in {"minor", "nit"}:
                        raise Blocked(f"Only minor/nit issues may be waived (got {sev!r} for {args.issue_key})")
                    waivers_path = root / "waivers.json"
                    waivers = read(waivers_path, expect=dict) if waivers_path.is_file() else {}
                    waivers[args.issue_key] = {
                        "key": args.issue_key,
                        "severity": sev,
                        "reason": args.reason,
                        "author": args.author,
                        "date": now(),
                    }
                    write(waivers_path, waivers)
                    event(root, "waiver_added", key=args.issue_key, severity=sev, author=args.author, reason=args.reason)
                    result = waivers[args.issue_key]
            elif args.command == "export":
                dest = Path(args.out).resolve()
                if dest.is_relative_to(root):
                    raise Blocked("Export destination must be outside the run directory")
                dest.parent.mkdir(parents=True, exist_ok=True)
                state = read(root / "state.json")
                if state["stage"] == "done" and state.get("final_digest") != snapshot(root, config):
                    raise Blocked("Artifacts changed after final pass; recheck before exporting")
                with lock(root), zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
                    for folder in ("paper", "audits", "repairs"):
                        for p in sorted((root / folder).rglob("*")):
                            if p.is_file() and not p.is_symlink():
                                z.write(p, p.relative_to(root).as_posix())
                    for name in ("issues.json", "state.json", "research_brief.md", "protocol.json"):
                        if (root / name).exists():
                            z.write(root / name, name)
                result = {"archive": str(dest), "status": read(root / "state.json")["status"],
                          "note": "Inspect for private project details before publication. Third-party full texts excluded."}
        print(json.dumps(result, indent=2))
        return 0
    except KeyboardInterrupt:
        print("Interrupted by user", file=sys.stderr)
        return 130
    except (Blocked, OSError, ValueError, KeyError) as exc:
        print(f"Blocked: {exc}", file=sys.stderr)
        return 2

if __name__ == "__main__":
    raise SystemExit(main())
