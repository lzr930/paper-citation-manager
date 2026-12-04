"""One command, whole pipeline: intake -> parse -> dedup -> match -> cite -> verify
-> render -> audit -> assemble.

    python scripts/run_all.py --input /input --work /app/work --out /app/output

Exit codes: 0 usable result, 1 audit errors, 2 bad usage, 3 unusable input.

Every step writes its intermediate state under --work so a failure can be
inspected without re-running the whole thing, and so a reviewer can see what the
audit saw rather than only what it concluded.
"""

import argparse
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import audit as audit_mod            # noqa: E402
import citelib                       # noqa: E402
import cite                          # noqa: E402
import dedup as dedup_mod            # noqa: E402
import export as export_mod          # noqa: E402
import library as library_mod        # noqa: E402
import manuscript as manuscript_mod  # noqa: E402
import match as match_mod            # noqa: E402
import render                        # noqa: E402
import verify as verify_mod          # noqa: E402

STYLE_HINTS = [
    (r"gb/?t\s*7714|顺序编码|著者-?出版年|gbt", "gbt7714-2015"),
    (r"\bapa\b|author[- ]date|著者.出版年", "apa-7"),
    (r"vancouver|温哥华", "vancouver"),
]
ACTION_HINTS = [
    (r"插入|insert|add citation|补充引用", "insert"),
    (r"编号|renumber|renumbering|序号", "renumber"),
    (r"去重|合并|dedup|duplicate|merge", "dedup"),
    (r"格式|转换|convert|style|gbt|apa", "convert"),
    (r"核验|verif|check|校对|一致性", "verify"),
]


def log(lines, message):
    lines.append(message)
    print(message)


def discover(input_dir):
    """Read case.json and task.md; find the manuscript and the library."""
    case = {}
    case_path = os.path.join(input_dir, "case.json")
    if os.path.exists(case_path):
        case = citelib.read_json(case_path)
    task_path = os.path.join(input_dir, "task.md")
    task_text = citelib.read_text(task_path) if os.path.exists(task_path) else ""

    inputs = case.get("inputs") or {}
    manuscript_path = resolve(input_dir, inputs.get("manuscript")) or find_first(
        input_dir, ("manuscript.md", "manuscript.txt", "manuscript.tex", "manuscript.pdf",
                    "paper.md", "paper.txt", "article.md", "draft.md", "manuscript.docx"))
    library_path = resolve(input_dir, inputs.get("library")) or find_first(
        input_dir, ("library.bib", "library.ris", "library.json", "references.bib",
                    "references.ris", "references.json", "refs.bib", "library.txt",
                    "references.txt"))
    if library_path is None:
        for name in sorted(os.listdir(input_dir)):
            if name.lower().endswith((".bib", ".ris")):
                library_path = os.path.join(input_dir, name)
                break

    style = case.get("style") or case.get("target_style")
    if not style:
        blob = (task_text + " " + json.dumps(case, ensure_ascii=False)).lower()
        for pattern, value in STYLE_HINTS:
            if re.search(pattern, blob):
                style = value
                break
    style = style or "gbt7714-2015"
    style = normalise_style(style)

    actions = case.get("actions") or []
    if not actions:
        blob = task_text + " " + str(case.get("task") or "")
        for pattern, value in ACTION_HINTS:
            if re.search(pattern, blob, re.I) and value not in actions:
                actions.append(value)
    if not actions:
        actions = ["convert", "renumber", "verify"]

    return {
        "case": case, "task_text": task_text,
        "manuscript": manuscript_path, "library": library_path,
        "style": style, "actions": actions,
        "case_id": case.get("case_id") or derive_case_id(input_dir),
        "contract": case.get("output_contract") or
                    ["manuscript", "bibliography", "citation_map", "dedup_log",
                     "verification", "uncertainty", "change_log", "qa_report"],
    }


def normalise_style(value):
    value = (value or "").strip().lower()
    if value in ("gbt7714-2015", "gbt7714", "gb/t 7714-2015", "gb7714"):
        return "gbt7714-2015"
    if value in ("apa", "apa7", "apa-7", "apa 7th"):
        return "apa-7"
    if value in ("vancouver",):
        return "vancouver"
    return value


def resolve(base, name):
    if not name:
        return None
    path = name if os.path.isabs(name) else os.path.join(base, name)
    return path if os.path.exists(path) else None


def find_first(base, names):
    for name in names:
        path = os.path.join(base, name)
        if os.path.exists(path):
            return path
    return None


def derive_case_id(input_dir):
    base = os.path.basename(os.path.abspath(input_dir))
    return re.sub(r"[^A-Za-z0-9_.-]+", "-", base) or "case"


def main(argv=None):
    parser = argparse.ArgumentParser(description="citation repair and renumbering pipeline")
    parser.add_argument("--input", default="/input")
    parser.add_argument("--work", default="/app/work")
    parser.add_argument("--out", default="/app/output")
    parser.add_argument("--style", default=None, help="override the case's target style")
    parser.add_argument("--insert-threshold", type=float, default=match_mod.ACCEPT)
    parser.add_argument("--no-insert", action="store_true",
                        help="never insert a citation; only report candidates")
    parser.add_argument("--built-at", default=None, help="recorded in result.json")
    args = parser.parse_args(argv)

    lines = []
    started = time.time()
    citelib.ensure_dir(args.work)
    citelib.ensure_dir(args.out)

    info = discover(args.input)
    log(lines, "case: %s | style: %s | actions: %s"
        % (info["case_id"], args.style or info["style"], ",".join(info["actions"])))
    if not info["manuscript"]:
        log(lines, "FAIL no manuscript found in %s" % args.input)
        return finish(args, lines, {"case_id": info["case_id"], "status": "failed",
                                    "reason": "no manuscript"}, 3)
    if not info["library"]:
        log(lines, "FAIL no reference library found in %s" % args.input)
        return finish(args, lines, {"case_id": info["case_id"], "status": "failed",
                                    "reason": "no library"}, 3)

    style_id = args.style or info["style"]
    render.style(style_id)  # fail fast on an unknown style

    # ------------------------------------------------------------------ parse
    model = manuscript_mod.parse_file(info["manuscript"])
    if model.get("status") != "ok":
        log(lines, "FAIL manuscript unusable: %s" % model.get("reason"))
        return finish(args, lines, {"case_id": info["case_id"], "status": "failed",
                                    "reason": model.get("reason")}, 3)
    model = manuscript_mod.split_bibliography(model)
    log(lines, "manuscript: %d blocks, %d sentences, %d chars, bibliography %s"
        % (len(model["blocks"]), sum(len(b["sentences"]) for b in model["blocks"]),
           model["chars"], "present" if model["bibliography"]["present"] else "absent"))

    records, library_format = library_mod.load(info["library"])
    log(lines, "library: %d records (%s)" % (len(records), library_format))
    if not records:
        log(lines, "FAIL library parsed to zero records")
        return finish(args, lines, {"case_id": info["case_id"], "status": "failed",
                                    "reason": "empty library"}, 3)

    # ------------------------------------------------------------------ dedup
    dedup_result = dedup_mod.cluster(records)
    merged = dedup_result["records"]
    log(lines, "dedup: %d -> %d records (%d merges, %d reviews, %d refusals)"
        % (dedup_result["input_count"], dedup_result["output_count"],
           len(dedup_result["merges"]), len(dedup_result["reviews"]),
           len(dedup_result["refusals"])))

    # ------------------------------------------------------------ match/cite
    index = match_mod.build_index(merged)
    index["existing_entries"] = match_existing_entries(model, merged, index)
    proposals = match_mod.propose(model, merged, index, args.insert_threshold)
    if args.no_insert:
        for proposal in proposals:
            proposal["decision"] = "review" if proposal["decision"] == "accept" else proposal["decision"]
    plan = cite.build(model, merged, index, proposals, render.style(style_id)["system"])
    plan["_records"] = merged
    at = model["bibliography"].get("insert_at")
    plan["_insert_bibliography_at"] = model["blocks"][at - 1]["block_id"] if at and at > 0 else None
    unsupported = cite.unsupported_claims(model, merged, index)
    log(lines, "citations: %d slots (%d inserted, %d unresolved items, %d need review)"
        % (plan["stats"]["slots"], plan["stats"]["inserted"],
           plan["stats"]["unresolved_items"], plan["stats"]["slots_needing_review"]))

    # ----------------------------------------------------------------- verify
    verification = verify_mod.run(model, plan, merged, index)
    log(lines, "verify: %s" % json.dumps(verification["summary"], ensure_ascii=False))

    # ----------------------------------------------------------------- output
    by_id = {record["id"]: record for record in merged}
    limits = [
        "Claim-to-reference support is judged from titles and abstracts only; without "
        "full text, 'undetermined' means undecidable, not doubtful.",
        "A citation deleted from a group that still has citations leaves no trace in the "
        "text; only wholly uncited sentences can be detected.",
        "DOI resolution was not attempted: the pipeline runs offline, so a DOI is checked "
        "for shape and uniqueness, not for existence at the registration agency.",
        "Tables and figure captions are read but never used as insertion points.",
    ]
    if model["format"] == "pdf":
        limits.append("The manuscript came from a PDF; text was extracted without layout "
                      "analysis, so paragraph boundaries are approximate.")
    artifacts, changes, uncertainty = export_mod.write_outputs(
        args.out, model, plan, style_id, merged, dedup_result, verification,
        proposals, unsupported,
        {"case_id": info["case_id"], "limits": limits})

    dump_state(args.work, {
        "style_id": style_id, "model": model, "plan": plan,
        "records": merged, "raw_records": records, "dedup": dedup_result,
        "verification": verification, "proposals": proposals,
        "unsupported": unsupported, "changes": changes, "uncertainty": uncertainty,
    })

    markdown = citelib.read_text(os.path.join(args.out, "manuscript.revised.md"))
    result = assemble(args, info, model, plan, merged, records, dedup_result,
                      verification, changes, uncertainty, artifacts, style_id,
                      library_format, proposals, unsupported)
    qa = audit_mod.run({"markdown": markdown, "plan": plan, "model": model,
                        "records": merged, "raw_records": records, "dedup": dedup_result,
                        "verification": verification, "style_id": style_id,
                        "case": info["case"], "result": result, "changes": changes,
                        "uncertainty": {"items": uncertainty},
                        "unsupported": unsupported, "by_id": by_id})
    result["qa"] = {"checks": qa["counts"]["checks"], "errors": qa["counts"]["errors"],
                    "warnings": qa["counts"]["warnings"], "artifact": "qa-report.json",
                    "failed": qa["failed_ids"]}
    citelib.write_json(os.path.join(args.out, "qa-report.json"), qa)

    if qa["counts"]["errors"]:
        result["status"] = "failed"
    elif any(action["status"] == "declined" for action in result["actions"]):
        result["status"] = "partial"
    else:
        result["status"] = "success"
    if not result.get("status"):
        result["status"] = "partial"

    citelib.write_json(os.path.join(args.out, "result.json"), result)
    write_sums(args.out)

    log(lines, "audit: %d checks, %d error, %d warning%s"
        % (qa["counts"]["checks"], qa["counts"]["errors"], qa["counts"]["warnings"],
           (" -> " + ", ".join(qa["failed_ids"]["error"])) if qa["failed_ids"]["error"] else ""))
    log(lines, "status: %s | %d outputs | %.1fs"
        % (result["status"], len(artifacts), time.time() - started))
    code = 1 if qa["counts"]["errors"] else 0
    return finish(args, lines, None, code)


def dump_state(work_dir, state):
    """Persist what the audit looked at, so it can be replayed without re-running.

    A reviewer should be able to open one file and check a claim, rather than
    trust the verdict. `plan` is written without its `_records` copy: the records
    already live in their own file.
    """
    for name, value in state.items():
        if name == "plan":
            value = {key: item for key, item in value.items() if not key.startswith("_")}
        citelib.write_json(os.path.join(work_dir, name + ".json"), value)


def match_existing_entries(model, records, index):
    """Map the manuscript's own [n] list onto records, when it has one."""
    entries = []
    bibliography = model.get("bibliography") or {}
    if not bibliography.get("present"):
        return entries
    for entry in bibliography.get("entries") or []:
        record_id = None
        text = entry.get("text") or ""
        doi = re.search(r"(10\.\d{4,9}/[^\s,;]+)", text)
        if doi:
            hit = [record["id"] for record in records
                   if citelib.fold(record.get("doi")) == citelib.fold(doi.group(1).rstrip("."))]
            record_id = hit[0] if len(hit) == 1 else None
        if record_id is None:
            best = (0.0, None)
            for record in records:
                value = citelib.jaccard(citelib.content_tokens(text),
                                        citelib.content_tokens(record.get("title")))
                if value > best[0]:
                    best = (value, record["id"])
            if best[0] >= 0.6:
                record_id = best[1]
        entries.append({"number": entry.get("number"), "record_id": record_id,
                        "text": text})
    return entries


def assemble(args, info, model, plan, merged, records, dedup_result, verification,
             changes, uncertainty, artifacts, style_id, library_format, proposals,
             unsupported):
    by_id = {record["id"]: record for record in merged}
    numbers = plan["numbering"]
    contract = info["contract"]
    manifest = {}
    if os.path.exists(os.path.join(args.input, "corpus-manifest.json")):
        manifest = citelib.read_json(os.path.join(args.input, "corpus-manifest.json"))

    sources = []
    for paper in manifest.get("papers") or []:
        sources.append({
            "source_id": paper.get("source_id", "src-0"),
            "title": paper.get("title"), "doi": paper.get("doi"),
            "authors": paper.get("authors"), "license": paper.get("license"),
            "path": os.path.basename(info["manuscript"]),
            "sha256": citelib.sha256_file(info["manuscript"]),
        })
    if not sources:
        sources.append({"source_id": model["source_id"], "title": model.get("title"),
                        "path": os.path.basename(info["manuscript"]),
                        "sha256": citelib.sha256_file(info["manuscript"]),
                        "license": None})

    gaps = [{"record_id": record["id"], "raw_key": record.get("raw_key"),
             "missing": record["missing"]} for record in merged if record.get("missing")]

    actions = []
    wanted = set(info["actions"])
    converted = [slot for slot in plan["slots"] if not slot["inserted"]]
    if "convert" in wanted:
        unresolved = [slot for slot in converted if slot["status"] != "resolved"]
        actions.append({"action": "convert", "status": "done",
                        "count": len(converted),
                        "note": "%d citations rewritten into %s" % (len(converted), style_id)
                                + (", %d left marked" % len(unresolved) if unresolved else "")})
    if "insert" in wanted:
        actions.append({"action": "insert", "status": "done",
                        "count": len(plan["inserted"]),
                        "note": "inserted only where a library record matched above %.2f; "
                                "%d further candidates were reported instead"
                                % (args.insert_threshold,
                                   sum(1 for p in proposals if p["decision"] == "review"))})
    if "renumber" in wanted:
        library_order = [record["id"] for record in merged]
        reordered = sum(1 for position, record_id in enumerate(numbers["order"])
                        if record_id not in library_order
                        or library_order.index(record_id) != position)
        actions.append({"action": "renumber", "status": "done", "count": len(numbers["order"]),
                        "note": "%d of %d numbers differ from the library order; numbers are "
                                "derived from first appearance" % (reordered, len(numbers["order"]))})
    if "dedup" in wanted:
        actions.append({"action": "dedup",
                        "status": "done", "count": len(dedup_result["merges"]),
                        "note": "%d merges, %d reviews, %d refusals logged"
                                % (len(dedup_result["merges"]), len(dedup_result["reviews"]),
                                   len(dedup_result["refusals"]))})
    if "verify" in wanted:
        summary = verification["summary"]
        actions.append({"action": "verify", "status": "done",
                        "count": summary["citations"],
                        "note": "%d ok, %d to review, %d unresolved, %d group outliers"
                                % (summary["ok"], summary["needs_review"],
                                   summary["unresolved"], summary.get("group_outliers", 0))})
    for action in sorted(wanted - {item["action"] for item in actions}):
        actions.append({"action": action, "status": "declined", "count": 0,
                        "note": "not implemented by this skill"})

    citations_before = Counter_kinds(model)
    return {
        "case_id": info["case_id"],
        "status": "success",
        "built_at": args.built_at or "",
        "task": info["case"].get("task") or info["task_text"][:400],
        "contract": {"output_contract": contract, "style": style_id,
                     "citation_system": render.style(style_id)["system"],
                     "actions": info["actions"]},
        "sources": sources,
        "manuscript": {
            "input_format": model["format"],
            "blocks": len(model["blocks"]),
            "sentences": sum(len(block["sentences"]) for block in model["blocks"]),
            "chars": model["chars"],
            "citations_before": citations_before,
            "citations_after": {"slots": plan["stats"]["slots"],
                                "inserted": plan["stats"]["inserted"]},
            "artifacts": {"markdown": "manuscript.revised.md",
                          "docx": "manuscript.revised.docx",
                          "html_preview": "manuscript.revised.html"},
        },
        "citations": {
            "slots": plan["stats"]["slots"],
            "items": sum(len(slot["items"]) for slot in plan["slots"]),
            "resolved": plan["stats"]["resolved_items"],
            "unresolved": plan["stats"]["unresolved_items"],
            "inserted": plan["stats"]["inserted"],
            "map": "citation-map.csv",
            "numbering": {"system": numbers["system"], "order": numbers["order"],
                          "numbers": numbers["numbers"]},
        },
        "bibliography": {
            "style": style_id,
            "records": len(numbers["order"]),
            "input_records": len(records),
            "duplicates_merged": len(dedup_result["merges"]),
            "artifacts": ["references.%s.txt" % style_id, "references.normalised.bib"],
            "gaps": gaps,
            "list": [{"number": numbers["numbers"][record_id],
                      "record_id": record_id,
                      "raw_key": by_id[record_id].get("raw_key"),
                      "rendered": render.format_entry(by_id[record_id],
                                                      numbers["numbers"][record_id], style_id)}
                     for record_id in numbers["order"]],
        },
        "dedup": {"input": dedup_result["input_count"],
                  "output": dedup_result["output_count"],
                  "merges": len(dedup_result["merges"]),
                  "reviews": len(dedup_result["reviews"]),
                  "refusals": len(dedup_result["refusals"]),
                  "log": "dedup-log.json",
                  "decisions": [{"pair": entry["keys"], "decision": entry["decision"],
                                 "kind": entry["kind"], "basis": entry["basis"]}
                                for entry in dedup_result["log"]]},
        "verification": dict(verification["summary"], artifact="verification.json",
                             reasons=verification["reasons"]),
        "changes": {"blocks_changed": len(changes), "log": "change-log.json",
                    "citations_changed": sum(len(entry["slots"]) for entry in changes)},
        "uncertainty": {"items": len(uncertainty),
                        "by_kind": export_mod.kind_counts(uncertainty),
                        "artifact": "uncertainty.json",
                        "limits": export_mod.limits_for(model)},
        "actions": actions,
        "qa": {"artifact": "qa-report.json"},
        "pipeline": [{"step": step, "status": "ok"} for step in
                     ("intake", "parse", "dedup", "match", "cite", "verify", "render",
                      "export", "audit", "assemble")],
        "outputs": [{"path": item["path"], "bytes": item["bytes"],
                     "sha256": item["sha256"]} for item in artifacts],
        "uncertainty_items": len(uncertainty),
        "citation_map": "citation-map.json",
        "dedup_log": "dedup-log.json",
        "verification_report": "verification.json",
        "change_log": "change-log.json",
        "qa_report": "qa-report.json",
        "bibliography_output": "references.%s.txt" % style_id,
    }


def Counter_kinds(model):
    counts = {}
    for block in model["blocks"]:
        for citation in manuscript_mod.find_citations(block["text"]):
            counts[citation["kind"]] = counts.get(citation["kind"], 0) + 1
    return counts


def write_sums(out_dir):
    lines = []
    for name in sorted(os.listdir(out_dir)):
        path = os.path.join(out_dir, name)
        if not os.path.isfile(path) or name == "SHA256SUMS":
            continue
        lines.append("%s  %s" % (citelib.sha256_file(path), name))
    citelib.write_text(os.path.join(out_dir, "SHA256SUMS"), "\n".join(lines) + "\n")


def finish(args, lines, payload, code):
    citelib.write_text(os.path.join(args.work, "run.log"), "\n".join(lines) + "\n")
    if payload is not None:
        citelib.write_json(os.path.join(args.out, "result.json"), payload)
        citelib.write_json(os.path.join(args.work, "failure.json"), payload)
    return code


if __name__ == "__main__":
    sys.exit(main())
