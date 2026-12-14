from __future__ import annotations
import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from .io import Blocked, read, write, sha, inside, event, lock, save_traceback
from .literature import discover, ingest, prepare_screening_batches
from .prompts import SKILLS, task_text
from .verify import verify_all, verify_citations

IGNORE = {".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".tox", ".nox", ".paperforge"}
SOURCE = {".py", ".ipynb", ".r", ".R", ".jl", ".js", ".ts", ".tsx", ".java", ".c", ".cpp", ".h", ".rs", ".go", ".sh", ".md", ".json", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".tex", ".bib", ".csv"}
DERIVED_PAPER_FILES = {"main.pdf", "build_checks.json"}
DERIVED_PAPER_EXTS = {".aux", ".log", ".fls", ".fdb_latexmk", ".out", ".toc", ".bbl", ".blg"}
DERIVED_PAPER_DIRS = {"previews"}
OUTPUTS = {
    "plan": ["protocol.json", "repository_inventory.json", "research_brief.md"],
    "screen": ["literature/selection.json", "literature/coverage.md"],
    "evidence": ["evidence/extraction_review.json", "evidence/claims.json", "evidence/studies.json", "evidence/gaps.md"],
    "draft": ["paper/main.tex", "paper/references.bib", "paper/main.pdf", "paper/build.log", "paper/outline.md",
              "evidence/citation_ledger.json", "evidence/result_manifest.json", "evidence/readiness.json", "evidence/visual_checks.json"],
}

def _walk_files(base: Path, prune_dirs: set[str] | None = None, skip_root: Path | None = None):
    if not base.exists():
        return
    prune = prune_dirs or set()
    skip_resolved = skip_root.resolve() if skip_root else None
    for dirpath, dirnames, filenames in os.walk(base, followlinks=False):
        dp = Path(dirpath)
        kept = []
        for d in sorted(dirnames):
            if d in prune:
                continue
            cand = dp / d
            if cand.is_symlink():
                continue
            if skip_resolved is not None and cand.resolve().is_relative_to(skip_resolved):
                continue
            kept.append(d)
        dirnames[:] = kept
        for fname in sorted(filenames):
            p = dp / fname
            if not p.is_symlink() and p.is_file():
                yield p


def snapshot(root, config):
    """Hash stage inputs, manuscript sources, corpus and repo source files, excluding derived artifacts."""
    root = Path(root)
    files = {}
    repo = Path(config["repo"])
    for p in _walk_files(repo, prune_dirs=IGNORE, skip_root=root):
        if p.suffix not in SOURCE:
            continue
        rel = p.relative_to(repo)
        files["repo/" + rel.as_posix()] = sha(p)
    for p in _walk_files(root / "paper", prune_dirs=DERIVED_PAPER_DIRS):
        if p.name in DERIVED_PAPER_FILES or p.suffix in DERIVED_PAPER_EXTS or p.name.endswith(".synctex.gz"):
            continue
        files[p.relative_to(root).as_posix()] = sha(p)
    for folder in ("evidence", "literature"):
        for p in _walk_files(root / folder, prune_dirs={".verify_cache"}):
            rel = p.relative_to(root).as_posix()
            if rel in {"evidence/citation_verification.json", "evidence/claim_verification.json"}:
                continue
            files[rel] = sha(p)
    for name in ("protocol.json", "research_brief.md", "repository_inventory.json"):
        if (root / name).exists():
            files[name] = sha(root / name)
    # Operational limits and adapter configuration do not change scientific inputs.
    files["config"] = hashlib.sha256(json.dumps({k: config[k] for k in ("repo", "topic", "paper_type", "venue")}, sort_keys=True).encode()).hexdigest()
    return hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()

def required_outputs(root, paths, stage=""):
    for name in paths:
        p = inside(root, name)
        if not p.is_file() or p.stat().st_size == 0:
            raise Blocked(f"Missing/empty required output: {name}")
        if p.suffix == ".json":
            read(p)
        if p.suffix == ".pdf":
            import pymupdf
            try:
                with pymupdf.open(p) as doc:
                    if not len(doc) or doc.needs_pass:
                        raise Blocked(f"Manuscript PDF is empty or locked: {name}")
            except Blocked:
                raise
            except Exception as exc:
                raise Blocked(f"Invalid PDF output {name} (stage {stage}): {type(exc).__name__}: {exc}") from exc

def resolve_agent_command(config: dict, stage: str):
    cmds = config.get("agent_commands")
    if isinstance(cmds, dict):
        if stage.startswith("audit:"):
            skill = stage.split(":", 1)[1]
            audit_cfg = cmds.get("audit")
            if isinstance(audit_cfg, dict) and skill in audit_cfg:
                return audit_cfg[skill]
            if isinstance(audit_cfg, list):
                return audit_cfg
        if stage in cmds:
            return cmds[stage]
        if "default" in cmds:
            return cmds["default"]
    return config.get("agent_command")


def resolve_agent_timeout(config: dict, stage: str) -> int:
    timeouts = config.get("agent_timeouts")
    if isinstance(timeouts, dict):
        if stage.startswith("audit:"):
            skill = stage.split(":", 1)[1]
            if skill in timeouts:
                return int(timeouts[skill])
            if "audit" in timeouts:
                return int(timeouts["audit"])
        if stage in timeouts:
            return int(timeouts[stage])
        if "default" in timeouts:
            return int(timeouts["default"])
    return int(config.get("agent_timeout_seconds", 3600))


def load_waivers(root: Path) -> dict:
    p = root / "waivers.json"
    if not p.is_file():
        return {}
    return read(p, expect=dict)


def prepare_audit_workspace(root: Path, config: dict, round_no: int):
    """Copy the frozen candidate into audits/round-NN/candidate/ and ensure work/ exists."""
    round_dir = root / f"audits/round-{round_no:02}"
    candidate_dir = round_dir / "candidate"
    work_dir = round_dir / "work"
    work_dir.mkdir(parents=True, exist_ok=True)
    if candidate_dir.exists():
        shutil.rmtree(candidate_dir)
    candidate_dir.mkdir(parents=True, exist_ok=True)
    for folder in ("paper", "evidence"):
        src = root / folder
        if src.exists():
            shutil.copytree(src, candidate_dir / folder, symlinks=False)
    lit_src = root / "literature"
    if lit_src.exists():
        for p in _walk_files(lit_src, prune_dirs={"pdfs"}):
            if p.suffix in {".png", ".jpg", ".jpeg", ".pdf"}:
                continue
            dest = candidate_dir / p.relative_to(root)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, dest)
    for name in ("protocol.json", "research_brief.md", "repository_inventory.json", "issues.json"):
        src = root / name
        if src.is_file():
            shutil.copy2(src, candidate_dir / name)
    repo = Path(config["repo"])
    for p in _walk_files(repo, prune_dirs=IGNORE, skip_root=root):
        if p.suffix not in SOURCE:
            continue
        dest = candidate_dir / "repo" / p.relative_to(repo)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, dest)


def run_agent(root, config, stage, round_no=0, frozen=None):
    tag = stage.replace(":", "_") + f"_{round_no:02}"
    receipt = root / "receipts" / (tag + ".json")
    task = root / "tasks" / (tag + ".md")
    audit = stage.startswith("audit:")
    if audit:
        skill = stage.split(":", 1)[1]
        base = f"audits/round-{round_no:02}/{skill}"
        outputs = [base + ".md", base + ".json"]
    elif stage == "repair":
        outputs = [f"repairs/round-{round_no:02}.json", "paper/main.pdf", "evidence/readiness.json"]
    else:
        outputs = OUTPUTS[stage]
    pending_file = root / "pending.json"
    if pending_file.exists():
        pending = read(pending_file)
        if pending["tag"] != tag:
            raise Blocked("Pending task does not match run state")
        digest = pending["input_digest"]
    else:
        digest = frozen or snapshot(root, config)
        write(pending_file, {"tag": tag, "input_digest": digest})
    if not receipt.exists():
        if audit:
            prepare_audit_workspace(root, config, round_no)
        task.parent.mkdir(parents=True, exist_ok=True)
        receipt.parent.mkdir(parents=True, exist_ok=True)
        text = task_text(stage, root, config, receipt, outputs, digest, round_no)
        task.write_text(text, encoding="utf-8")
        command = resolve_agent_command(config, stage)
        if not command:
            raise Blocked(f"Agent task ready: {task}. Execute it with your coding agent, then resume.")
        timeout_sec = resolve_agent_timeout(config, stage)
        env = dict(os.environ, PAPERFORGE_TASK=str(task), PAPERFORGE_RUN=str(root), PAPERFORGE_RECEIPT=str(receipt))
        log = root / "logs" / (tag + ".log")
        log.parent.mkdir(parents=True, exist_ok=True)
        event(root, "agent_start", stage=stage, round=round_no)
        with task.open("r", encoding="utf-8") as inp, log.open("w", encoding="utf-8") as out:
            try:
                result = subprocess.run(command, stdin=inp, cwd=config["repo"], env=env,
                                        stdout=out, stderr=subprocess.STDOUT, timeout=timeout_sec, shell=False)
            except subprocess.TimeoutExpired as exc:
                raise Blocked(f"Agent timed out; inspect {log}") from exc
        if result.returncode:
            raise Blocked(f"Agent exited {result.returncode}; inspect {log}")
        if not receipt.exists():
            raise Blocked(f"Agent produced no receipt; inspect {log}")
    r = read(receipt, expect=dict)
    if r.get("stage") != stage or r.get("input_digest") != digest or r.get("outputs") != outputs:
        raise Blocked(f"Invalid/stale receipt: {receipt}")
    required_outputs(root, outputs, stage=stage)
    if audit and snapshot(root, config) != digest:
        raise Blocked("Audit inputs changed during review. Use recheck to start a fresh audit round.")
    if audit:
        validate_report(root, read(root / outputs[1], expect=dict), skill, digest, round_no=round_no)
    event(root, "stage_completed", stage=stage, round=round_no, input_digest=digest)
    return pending_file

def validate_report(root, report, skill, digest, round_no=None):
    if not isinstance(report, dict):
        raise Blocked(f"Audit report for {skill} must be a JSON object")
    if report.get("skill") != skill or report.get("input_digest") != digest:
        raise Blocked(f"Wrong skill or stale audit for {skill}")
    if type(report.get("coverage_complete")) is not bool:
        raise Blocked("Audit requires boolean coverage_complete")
    n = report.get("unverified_count")
    if type(n) is not int or n < 0:
        raise Blocked("Audit requires nonnegative unverified_count")
    checks = report.get("checks")
    if not isinstance(checks, list) or not checks:
        raise Blocked("Audit must contain actual checks")
    for check in checks:
        if not isinstance(check, dict):
            raise Blocked("Invalid audit check: each check must be a JSON object")
        if check.get("status") not in {"pass", "fail", "unverified", "not_applicable"} or not check.get("name") or not check.get("reason"):
            raise Blocked("Invalid audit check")
        ep = check.get("evidence_path")
        if not ep or not isinstance(ep, str):
            raise Blocked("Audit check evidence file missing")
        resolved_ep = inside(root, ep)
        if not resolved_ep.is_file():
            raise Blocked("Audit check evidence file missing")
        if round_no is not None:
            audit_root = (root / f"audits/round-{round_no:02}").resolve()
            if not resolved_ep.is_relative_to(audit_root):
                raise Blocked(f"Audit check evidence_path must lie under audits/round-{round_no:02}/: {ep}")
    issues = report.get("issues")
    if not isinstance(issues, list):
        raise Blocked("Audit must contain an issues array")
    ids = set()
    for issue in issues:
        if not isinstance(issue, dict):
            raise Blocked("Invalid audit issue: each issue must be a JSON object")
        if not all(isinstance(issue.get(k), str) and issue[k].strip() for k in ("id", "location", "finding", "evidence", "fix")):
            raise Blocked("Incomplete issue record")
        if issue["id"] in ids:
            raise Blocked("Duplicate audit issue ID")
        ids.add(issue["id"])
        if issue.get("severity") not in {"critical", "major", "moderate", "minor", "nit"} or issue.get("status") not in {"open", "resolved", "disputed"}:
            raise Blocked("Invalid issue severity or status")

def gate(root, reports, config=None):
    if config is None:
        config = read(root / "config.json")
    failures = []
    build_record = read(root / "paper/build_checks.json", expect=dict)
    if build_record.get("problems") or build_record.get("pdf_sha256") != sha(root / "paper/main.pdf") or build_record.get("source_sha256") != sha(root / "paper/main.tex"):
        failures.append("build errors, unresolved references or stale PDF")
    waivers = load_waivers(root)
    for r in reports:
        if not r["coverage_complete"] or r["unverified_count"]:
            failures.append(r["skill"] + ": incomplete coverage/unverified items")
        if any(c["status"] in {"fail", "unverified"} for c in r["checks"]):
            failures.append(r["skill"] + ": failed/unverified checks")
        for i in r["issues"]:
            if i["status"] != "resolved":
                key = r["skill"] + "/" + i["id"]
                w = waivers.get(key)
                if w and w.get("severity") in {"minor", "nit"} and i.get("severity") in {"minor", "nit"}:
                    continue
                failures.append(r["skill"] + ": unresolved issues")
                break
    ready = read(root / "evidence/readiness.json", expect=dict)
    for key in ("unverified_claims", "unverified_references", "missing_extractions"):
        if type(ready.get(key)) is not int or ready[key] != 0:
            failures.append("readiness: " + key)
    if ready.get("coverage_complete") is not True:
        failures.append("readiness: incomplete coverage")
    # Require a review row for every extracted source, pinned to the exact downloaded PDF.
    corpus_data = read(root / "literature/corpus.json", expect=dict)
    corpus = corpus_data.get("records")
    if not isinstance(corpus, list):
        raise Blocked("Invalid JSON shape in literature/corpus.json: records must be a list")
    reviews_data = read(root / "evidence/extraction_review.json", expect=dict)
    reviews = reviews_data.get("records", [])
    if not isinstance(reviews, list) or any(not isinstance(r, dict) for r in reviews):
        raise Blocked("Invalid JSON shape in evidence/extraction_review.json: records must be a list of objects")
    mapping = {r.get("id"): r for r in reviews}
    if len(mapping) != len(reviews):
        failures.append("duplicate extraction review IDs")
    for record in corpus:
        if not isinstance(record, dict):
            raise Blocked("Invalid JSON shape in literature/corpus.json: each record must be an object")
        if record.get("status") == "abstract_only_accepted":
            if config.get("paper_type") == "research":
                failures.append("abstract_only_accepted not allowed for research: " + str(record.get("id")))
            elif ready.get("abstract_only_disclosed") is not True:
                failures.append("readiness missing abstract_only_disclosed for: " + str(record.get("id")))
            continue
        if record.get("status") != "extracted":
            failures.append("included full text unavailable: " + str(record.get("id")))
            continue
        review = mapping.get(record["id"], {})
        parsed = read(inside(root, record["json"]), expect=dict)
        actual_sha = sha(inside(root, record["pdf"]))
        if review.get("status") != "verified" or review.get("pdf_sha256") != actual_sha or parsed.get("pdf_sha256") != actual_sha or review.get("page_count_checked") != parsed.get("page_count") or review.get("problems") != []:
            failures.append("extraction not verified: " + record["id"])
    claims_data = read(root / "evidence/claims.json", expect=dict)
    claims = claims_data.get("claims")
    if not isinstance(claims, list) or not claims or any(not isinstance(c, dict) for c in claims):
        failures.append("missing claims ledger")
    elif any(c.get("kind") != "proposed" and c.get("support") != "supported" for c in claims):
        failures.append("unsupported claims in ledger")
    refs_data = read(root / "evidence/citation_ledger.json", expect=dict)
    refs = refs_data.get("references")
    if not isinstance(refs, list) or not refs or any(not isinstance(r, dict) for r in refs) or any(r.get("status") != "verified" or not r.get("metadata_url") or not isinstance(r.get("claims"), list) or not r.get("claims") or any(not isinstance(c, dict) or c.get("support") != "supported" for c in r.get("claims", [])) for r in refs):
        failures.append("unverified citation ledger")
    failures.extend(verify_all(root, config))
    return failures


def enforce_repair_contract(root: Path, config: dict, round_no: int, before_snap: str, after_snap: str):
    repair_path = root / f"repairs/round-{round_no:02}.json"
    rep = read(repair_path, expect=dict)
    tex_path = root / "paper/main.tex"
    if tex_path.is_file() and rep.get("manuscript_sha256") != sha(tex_path):
        raise Blocked(f"{repair_path.name}: manuscript_sha256 does not match current paper/main.tex")
    changed = rep.get("changed_files")
    if not isinstance(changed, list) or not all(isinstance(x, str) for x in changed):
        raise Blocked(f"{repair_path.name}: changed_files must be a list of strings")
    if before_snap != after_snap and not changed:
        raise Blocked(f"{repair_path.name}: snapshot changed during repair but changed_files is empty")
    if before_snap == after_snap and changed:
        raise Blocked(f"{repair_path.name}: changed_files is non-empty but snapshot did not change")
    fixes = rep.get("fixes")
    if not isinstance(fixes, list):
        raise Blocked(f"{repair_path.name}: fixes must be a list")
    fix_map = {f.get("issue_id"): f for f in fixes if isinstance(f, dict) and f.get("issue_id")}
    issues_path = root / "issues.json"
    if issues_path.is_file():
        ledger = read(issues_path, expect=dict)
        open_ids = [k.split("/", 1)[1] if "/" in k else k for k, v in ledger.items() if isinstance(v, dict) and v.get("status") != "resolved"]
        repo = Path(config["repo"])
        for oid in open_ids:
            f = fix_map.get(oid)
            if not f:
                raise Blocked(f"{repair_path.name}: missing fix entry for open issue '{oid}'")
            if f.get("status") not in {"fixed", "disputed", "blocked"}:
                raise Blocked(f"{repair_path.name}: invalid fix status for '{oid}'")
            ve = f.get("verification_evidence")
            if not isinstance(ve, str) or not ve.strip():
                raise Blocked(f"{repair_path.name}: missing verification_evidence for '{oid}'")
            if not any(_safe_exists(b, ve) for b in (root, repo)):
                raise Blocked(f"{repair_path.name}: verification_evidence file not found: {ve}")


def _safe_exists(base: Path, rel: str) -> bool:
    try:
        return inside(base, rel).is_file()
    except Blocked:
        return False

def _issue_fingerprint(skill: str, issue: dict) -> str:
    loc = re.sub(r"\s+", " ", str(issue.get("location", "")).strip().lower())
    finding = re.sub(r"\s+", " ", str(issue.get("finding", "")).strip().lower())
    return hashlib.sha256(f"{skill}|{loc}|{finding}".encode()).hexdigest()[:16]


def update_ledger(root, reports, round_no):
    path = root / "issues.json"
    ledger = read(path, expect=dict) if path.exists() else {}
    waivers = load_waivers(root)
    for report in reports:
        skill = report["skill"]
        for issue in report["issues"]:
            key = skill + "/" + issue["id"]
            fp = _issue_fingerprint(skill, issue)
            if key not in ledger:
                # Check for possible ID drift against existing unresolved issues
                for old_k, old_v in ledger.items():
                    if old_v.get("status") not in {"resolved", "superseded"} and old_v.get("fingerprint") == fp:
                        old_v["status"] = "superseded"
                        old_v["superseded_by"] = key
                        break
                entry = ledger.setdefault(key, {"first_seen": round_no, "fingerprint": fp, "history": []})
            else:
                entry = ledger[key]
                entry["fingerprint"] = fp
            prev_status = entry.get("status")
            if prev_status == "resolved" and issue["status"] == "open":
                entry["oscillated"] = True
            else:
                entry["oscillated"] = False
            if issue["status"] == "disputed":
                entry["disputed_rounds"] = entry.get("disputed_rounds", 0) + 1
            else:
                entry["disputed_rounds"] = 0
            entry["history"].append(dict(issue, round=round_no))
            entry["status"] = issue["status"]
    # Absence is NOT proof of resolution. Reviewer must explicitly report closure.
    unresolved = []
    for k, v in ledger.items():
        if v["status"] in {"resolved", "superseded"}:
            continue
        w = waivers.get(k)
        latest_sev = (v.get("history") or [{}])[-1].get("severity")
        if w and w.get("severity") in {"minor", "nit"} and latest_sev in {"minor", "nit"}:
            continue
        unresolved.append(k)
    write(path, ledger)
    return unresolved


def analyze_convergence(root: Path, round_no: int) -> tuple[bool, bool]:
    """Write audits/round-NN/summary.md and detect disputed deadlocks or oscillation."""
    ledger = read(root / "issues.json", expect=dict) if (root / "issues.json").exists() else {}
    waivers = load_waivers(root)
    sev_counts = {"critical": 0, "major": 0, "moderate": 0, "minor": 0, "nit": 0}
    new_cnt = recurring_cnt = resolved_cnt = waived_cnt = 0
    disputed_keys = []
    oscillated_keys = []
    for k, v in ledger.items():
        st = v.get("status")
        hist = v.get("history") or []
        latest = hist[-1] if hist else {}
        sev = latest.get("severity", "minor")
        if st == "resolved":
            resolved_cnt += 1
        elif st != "superseded":
            if k in waivers and waivers[k].get("severity") in {"minor", "nit"}:
                waived_cnt += 1
            else:
                if sev in sev_counts:
                    sev_counts[sev] += 1
                if v.get("first_seen") == round_no:
                    new_cnt += 1
                else:
                    recurring_cnt += 1
        if v.get("disputed_rounds", 0) >= 2:
            disputed_keys.append((k, v))
        if v.get("oscillated"):
            oscillated_keys.append(k)

    lines = [
        f"# Audit Round {round_no:02} Summary",
        "",
        f"- New open issues: {new_cnt}",
        f"- Recurring open issues: {recurring_cnt}",
        f"- Resolved issues (cumulative): {resolved_cnt}",
        f"- Waived issues: {waived_cnt}",
        f"- Open by severity: {sev_counts}",
    ]
    if oscillated_keys:
        lines.append(f"- Oscillation detected: {oscillated_keys}")
    if disputed_keys:
        lines.append(f"- Disputed deadlock (>=2 rounds): {[k for k, _ in disputed_keys]}")
    summary_path = root / f"audits/round-{round_no:02}/summary.md"
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    if disputed_keys:
        d_lines = ["# Disputed Issues Requiring Author Decision", ""]
        for k, v in disputed_keys:
            latest = (v.get("history") or [{}])[-1]
            d_lines.extend([
                f"## {k}",
                f"- Severity: {latest.get('severity')}",
                f"- Location: {latest.get('location')}",
                f"- Finding: {latest.get('finding')}",
                f"- Audit evidence: {latest.get('evidence')}",
                "",
            ])
        (root / f"audits/round-{round_no:02}/disputes.md").write_text("\n".join(d_lines), encoding="utf-8")
    return bool(disputed_keys), bool(oscillated_keys)

_FONT_UNDEFINED_RE = re.compile(r"Font shape\b.*\bundefined", re.I)
_OVERFULL_MEASURED_RE = re.compile(r"Overfull \\[hv]box \(([0-9]+(?:\.[0-9]+)?)pt too (?:wide|high)\)", re.I)
_OVERFULL_ANY_RE = re.compile(r"Overfull \\[hv]box", re.I)
_FAILURE_PATTERNS = (
    re.compile(r"(?:LaTeX|Package natbib|Package biblatex) Warning:.*(?:Citation|Reference)\b.*\bundefined", re.I),
    re.compile(r"\b(?:Citation|Reference)\b.*\bundefined\b", re.I),
    re.compile(r"There were undefined (?:references|citations)", re.I),
    re.compile(r"Label\b.*\bmultiply defined", re.I),
    re.compile(r"There were multiply-defined labels", re.I),
    re.compile(r"Missing character:\s*There is no\b", re.I),
    re.compile(r"Float too large for page\b", re.I),
    re.compile(r"Warning--I didn't find a database entry for\b", re.I),
    re.compile(r"Warning--empty\b.*\bin\b", re.I),
    re.compile(r"^!\s+"),
    re.compile(r"LaTeX Error:", re.I),
    re.compile(r"Fatal error occurred|Emergency stop", re.I),
)


def parse_build_logs(main_log: str, build_log: str, blg_log: str = "", overfull_threshold_pt: float = 1.0, ignore_patterns: list[str] | None = None) -> dict:
    """Parse LaTeX/BibTeX logs into deterministic failures (problems) and non-blocking warnings."""
    ignores = [re.compile(p) for p in (ignore_patterns or [])]
    problems: set[str] = set()
    warnings: set[str] = set()
    combined = "\n".join(part for part in (main_log, build_log, blg_log) if part)
    for raw_line in combined.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if any(rx.search(line) for rx in ignores):
            continue
        if _FONT_UNDEFINED_RE.search(line):
            warnings.add(line)
            continue
        m_over = _OVERFULL_MEASURED_RE.search(line)
        if m_over:
            pts = float(m_over.group(1))
            if pts > overfull_threshold_pt:
                problems.add(line)
            else:
                warnings.add(line)
            continue
        if _OVERFULL_ANY_RE.search(line):
            problems.add(line)
            continue
        if any(rx.search(line) for rx in _FAILURE_PATTERNS):
            problems.add(line)
    return {"problems": sorted(problems), "warnings": sorted(warnings)}


def build(root, config):
    """Compile the source ourselves; a supplied PDF is never sufficient."""
    folder = root / "paper"
    command = config.get("build_command", ["latexmk", "-pdf", "-interaction=nonstopmode", "-halt-on-error", "main.tex"])
    if not isinstance(command, list) or not command or not all(isinstance(x, str) for x in command):
        raise Blocked("build_command must be a JSON argument array")
    build_env = dict(os.environ)
    build_env.setdefault("SOURCE_DATE_EPOCH", "1700000000")
    build_env["FORCE_SOURCE_DATE"] = "1"
    with (folder / "build.log").open("w", encoding="utf-8") as output:
        try:
            result = subprocess.run(command, cwd=folder, stdout=output, stderr=subprocess.STDOUT,
                                    env=build_env, timeout=300, shell=False)
        except subprocess.TimeoutExpired as exc:
            raise Blocked("Manuscript build timed out") from exc
    if result.returncode:
        raise Blocked("Manuscript build failed; inspect paper/build.log and repair source before resume")
    required_outputs(root, ["paper/main.pdf"])
    build_log_text = (folder / "build.log").read_text(encoding="utf-8", errors="replace")
    main_log_text = (folder / "main.log").read_text(encoding="utf-8", errors="replace") if (folder / "main.log").exists() else ""
    blg_log_text = (folder / "main.blg").read_text(encoding="utf-8", errors="replace") if (folder / "main.blg").exists() else ""
    parsed = parse_build_logs(
        main_log_text,
        build_log_text,
        blg_log_text,
        overfull_threshold_pt=float(config.get("overfull_threshold_pt", 1.0)),
        ignore_patterns=config.get("build_ignore_patterns", []),
    )
    import pymupdf
    previews = folder / "previews"
    previews.mkdir(exist_ok=True)
    for p in previews.glob("page_*.png"):
        p.unlink()
    with pymupdf.open(folder / "main.pdf") as document:
        for i, page in enumerate(document):
            page.get_pixmap(dpi=140).save(previews / f"page_{i + 1:04}.png")
    write(folder / "build_checks.json", {
        "command": command,
        "exit_code": result.returncode,
        "source_sha256": sha(folder / "main.tex"),
        "pdf_sha256": sha(folder / "main.pdf"),
        "problems": parsed["problems"],
        "warnings": parsed["warnings"],
    })


def run(root, force_unlock=False):
    root = Path(root).resolve()
    config = read(root / "config.json")
    with lock(root, force_unlock=force_unlock):
        state = read(root / "state.json")
        try:
            if state["stage"] == "done":
                if state.get("final_digest") != snapshot(root, config):
                    raise Blocked("Files changed after the final pass; run recheck")
                return state
            while True:
                stage = state["stage"]
                event(root, "stage_start", stage=stage, round=state["round"])
                pending_to_clear = None
                if stage in {"plan", "screen", "evidence", "draft"}:
                    if stage == "screen":
                        prepare_screening_batches(root, config)
                    pending_to_clear = run_agent(root, config, stage)
                    state["stage"] = {"plan": "discover", "screen": "ingest", "evidence": "draft", "draft": "build"}[stage]
                elif stage == "discover":
                    discover(root, config); state["stage"] = "screen"
                elif stage == "ingest":
                    ingest(root, config); state["stage"] = "evidence"
                elif stage == "build":
                    build(root, config); state["stage"] = "audit"
                elif stage == "audit":
                    if state["round"] > config["max_rounds"]:
                        raise Blocked("Audit-round budget reached; remaining issues preserved. Raise max_rounds to continue.")
                    verify_citations(root)
                    digest = state.get("audit_digest") or snapshot(root, config)
                    state["audit_digest"] = digest
                    write(root / "state.json", state)
                    if snapshot(root, config) != digest:
                        raise Blocked("Frozen audit candidate changed; run recheck")
                    for index in range(state.get("auditor_index", 0), len(SKILLS)):
                        p_file = run_agent(root, config, "audit:" + SKILLS[index], state["round"], digest)
                        state["auditor_index"] = index + 1
                        write(root / "state.json", state)
                        if p_file:
                            p_file.unlink(missing_ok=True)
                    reports = [read(root / f"audits/round-{state['round']:02}/{s}.json") for s in SKILLS]
                    unresolved = update_ledger(root, reports, state["round"])
                    disputed_deadlock, oscillated = analyze_convergence(root, state["round"])
                    waivers = load_waivers(root)
                    failures = gate(root, reports, config)
                    if unresolved:
                        failures.append(f"{len(unresolved)} historical issues lack explicit resolution")
                    write(root / f"audits/round-{state['round']:02}/gate.json", {
                        "input_digest": digest,
                        "failures": failures,
                        "unresolved": unresolved,
                        "waived": sorted(waivers.keys()),
                    })
                    if disputed_deadlock:
                        state.update(status="needs_author_decision", blocked_reason="Disputed issue deadlock; see disputes.md")
                        write(root / "state.json", state)
                        raise Blocked("Disputed issue deadlock after 2 rounds; see disputes.md (needs_author_decision)")
                    if oscillated:
                        raise Blocked("Issue oscillation detected: a previously resolved issue reopened; see summary.md")
                    state["auditor_index"] = 0
                    state.pop("audit_digest", None)
                    if not failures:
                        state["clean_rounds"] += 1
                        if state["clean_rounds"] >= config["required_clean_rounds"]:
                            state.update(stage="done", status="ready_for_author_review", final_digest=digest)
                        else:
                            state["round"] += 1
                    else:
                        state["clean_rounds"] = 0
                        state["stage"] = "repair"
                        state["last_failures"] = failures
                elif stage == "repair":
                    before = snapshot(root, config)
                    pending_to_clear = run_agent(root, config, "repair", state["round"])
                    after = snapshot(root, config)
                    enforce_repair_contract(root, config, state["round"], before, after)
                    state["stagnant_rounds"] = state.get("stagnant_rounds", 0) + 1 if before == after else 0
                    state["round"] += 1
                    state["stage"] = "build"
                    write(root / "state.json", state)
                    if pending_to_clear:
                        pending_to_clear.unlink(missing_ok=True)
                    pending_to_clear = None
                    if state["stagnant_rounds"] >= config["max_stagnant_rounds"]:
                        raise Blocked("Repair cycles made no artifact changes. Resolve blockers before resuming.")
                else:
                    raise Blocked(f"Unknown stage: {stage}")
                state["status"] = "ready_for_author_review" if state["stage"] == "done" else "running"
                state.pop("blocked_reason", None)
                write(root / "state.json", state)
                if pending_to_clear:
                    pending_to_clear.unlink(missing_ok=True)
                if state["stage"] == "done":
                    event(root, "complete", digest=state["final_digest"])
                    return state
        except KeyboardInterrupt:
            state.update(status="interrupted")
            write(root / "state.json", state)
            event(root, "interrupted", stage=state.get("stage"))
            raise
        except Blocked as exc:
            state.update(status="blocked", blocked_reason=str(exc))
            write(root / "state.json", state)
            event(root, "blocked", stage=state.get("stage"), reason=str(exc))
            raise
        except Exception as exc:
            cur_stage = state.get("stage", "unknown")
            tb_rel = save_traceback(root, cur_stage)
            msg = f"Stage '{cur_stage}' failed: {type(exc).__name__}: {exc} (traceback: {tb_rel})"
            state.update(status="blocked", blocked_reason=msg)
            write(root / "state.json", state)
            event(root, "blocked", stage=cur_stage, reason=msg, traceback=tb_rel)
            raise Blocked(msg) from exc
