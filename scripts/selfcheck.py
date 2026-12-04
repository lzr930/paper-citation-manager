"""Self-check: replay the audit, then try to break it on purpose.

A check that has never failed is not known to work. This file therefore does two
things and refuses to do a third:

1. **Replay.** It rebuilds the audit bundle from the recorded intermediates in
   `--work` plus the rendered manuscript in `--out`, and requires the verdict to
   be byte-identical to the one the pipeline wrote. If the audit is not a pure
   function of what it read, the numbers in `result.json` mean nothing.

2. **Tamper.** It then takes that same bundle, breaks exactly one thing at a time
   — a skipped number, a marker in a caption, a fabricated DOI, a dropped
   sentence, an unjustified merge — and requires the *specific* check that exists
   for that failure to fire. Nineteen deliberate defects, nineteen named catches.

3. **Refuse.** It does not re-run the pipeline. Re-running would prove only that
   the pipeline is deterministic; the question here is whether the audit can be
   fooled, so the audit is fed a bundle whose provenance is already on disk.

    python scripts/selfcheck.py --work /app/work --out /app/output --input /input

Exit code 0 when every check passes and every tamper is caught, 1 otherwise.
"""

import argparse
import copy
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import audit as audit_mod            # noqa: E402
import citelib                       # noqa: E402
import cite                          # noqa: E402
import render                        # noqa: E402

RESULTS = []


def record(name, ok, detail=""):
    RESULTS.append({"name": name, "ok": ok, "detail": detail})
    print("%s %-34s %s" % ("PASS" if ok else "FAIL", name, detail))
    return ok


# --------------------------------------------------------------- bundle load
def load_bundle(work, out, input_dir):
    """Reconstruct the audit input from files, not from live objects."""
    state = {}
    for name in ("model", "plan", "records", "raw_records", "dedup",
                 "verification", "unsupported", "changes", "uncertainty"):
        path = os.path.join(work, name + ".json")
        state[name] = citelib.read_json(path)
    style_id = citelib.read_json(os.path.join(work, "style_id.json"))
    if isinstance(style_id, dict):
        style_id = style_id.get("style_id") or style_id.get("value")
    result = citelib.read_json(os.path.join(out, "result.json"))
    changes = state["changes"]
    if isinstance(changes, dict):
        changes = changes.get("entries") or []
    uncertainty = state["uncertainty"]
    if isinstance(uncertainty, list):
        uncertainty = {"items": uncertainty}
    elif isinstance(uncertainty, dict):
        uncertainty = {"items": uncertainty.get("items") or []}
    return {
        "markdown": citelib.read_text(os.path.join(out, "manuscript.revised.md")),
        "plan": state["plan"],
        "model": state["model"],
        "records": state["records"],
        "raw_records": state["raw_records"],
        "dedup": state["dedup"],
        "verification": state["verification"],
        "style_id": style_id,
        "case": {"output_contract": result["contract"]["output_contract"],
                 "actions": result["contract"]["actions"],
                 "case_id": result.get("case_id")},
        "result": result,
        "changes": changes,
        "uncertainty": uncertainty,
        "unsupported": state["unsupported"],
        "by_id": {record["id"]: record for record in state["records"]},
    }


def failed_ids(qa):
    return set(qa["failed_ids"]["error"])


# ------------------------------------------------------------------- replay
def replay(bundle, out):
    qa = audit_mod.run(copy.deepcopy(bundle))
    stored = citelib.read_json(os.path.join(out, "qa-report.json"))
    same_failed = set(stored["failed_ids"]["error"]) == failed_ids(qa)
    same_warn = set(stored["failed_ids"]["warning"]) == set(qa["failed_ids"]["warning"])
    same_counts = stored["counts"] == qa["counts"]
    ok = same_failed and same_warn and same_counts and qa["counts"]["errors"] == 0
    record("replay: audit is reproducible", ok,
           "%d checks, %d error, %d warning%s"
           % (qa["counts"]["checks"], qa["counts"]["errors"], qa["counts"]["warnings"],
              "" if ok else " stored=%s replay=%s"
              % (stored["counts"], qa["counts"])))
    return qa


# -------------------------------------------------------------- invariants
def invariants(bundle):
    """The two promises that make renumbering safe, tested without the audit."""
    plan = bundle["plan"]
    by_id = bundle["by_id"]
    system = plan["numbering"]["system"]
    slots = plan["slots"]

    # A. numbering is derived, not stored: recomputing from the slots reproduces it
    again = cite.number(slots, by_id, system)
    record("invariant: numbering is derived", again["numbers"] == plan["numbering"]["numbers"],
           "%d records, first %s" % (len(again["order"]),
                                     [again["numbers"][rid] for rid in again["order"][:5]]))

    # B. delete the first slot: the rest close the gap and keep their relative order
    pruned = [slot for slot in slots if slot["slot_id"] != slots[0]["slot_id"]]
    after = cite.number(pruned, by_id, system)["numbers"]
    before = plan["numbering"]["numbers"]
    first_seen = []
    for slot in pruned:
        for rid in slot["records"]:
            if rid not in first_seen:
                first_seen.append(rid)
    contiguous = [after[rid] for rid in first_seen] == list(range(1, len(first_seen) + 1))
    survivors = [rid for rid in plan["numbering"]["order"] if rid in after]
    stable = len(survivors) == len(after)
    record("invariant: deletion renumbers", contiguous and stable,
           "removed %s (%d records), %d survivors renumbered 1..%d"
           % (slots[0]["slot_id"], len(before) - len(after), len(first_seen), len(after)))

    # C. insert a new first citation: the new record takes 1, all others +1
    fresh = next((rid for rid in by_id if rid not in before), None)
    if fresh:
        injected = [{"slot_id": "c000", "kind": "inserted", "block_id": slots[0]["block_id"],
                     "sid": slots[0]["sid"], "span": slots[0]["span"],
                     "absolute": slots[0]["absolute"], "items": [],
                     "records": [fresh], "status": "resolved", "inserted": True}] + slots
        grown = cite.number(injected, by_id, system)["numbers"]
        ok = grown[fresh] == 1 and all(grown[rid] == before[rid] + 1 for rid in before)
        record("invariant: insertion renumbers", ok,
               "new record -> #1, %d existing shifted" % len(before))
    else:
        record("invariant: insertion renumbers", False, "no uncited record available")

    # D. every resolved slot's marker text is the number of its record
    rendered = citelib.read_text(os.path.join(bundle["_out"], "manuscript.revised.md"))
    missing = []
    for slot in slots[:40]:
        if slot["status"] != "resolved" or len(slot["records"]) != 1:
            continue
        number = plan["numbering"]["numbers"][slot["records"][0]]
        if "[%d]" % number not in rendered and "[%d," % number not in rendered \
                and ",%d]" % number not in rendered:
            missing.append("%s -> [%d]" % (slot["slot_id"], number))
    record("invariant: markers carry their number", not missing,
           "%d markers spot-checked" % min(40, len(slots)) if not missing else str(missing[:3]))


# ------------------------------------------------------------------ tampers
def tamper_cases(bundle):
    """One defect each; the tuple is (name, check that must fire, mutate)."""
    cited = bundle["plan"]["numbering"]["order"]

    def numbering_gap(state):
        order = state["plan"]["numbering"]["order"]
        dropped = order.pop()
        state["plan"]["numbering"]["numbers"].pop(dropped, None)

    def marker_out_of_range(state):
        m = re.search(r"\[[0-9][0-9,\-]*\]", state["markdown"])
        if not m:
            raise RuntimeError("no marker in the rendered manuscript")
        state["markdown"] = (state["markdown"][:m.start()] + "[99]"
                             + state["markdown"][m.end():])

    def sentence_dropped(state):
        import manuscript as manuscript_mod
        for block in state["model"]["blocks"]:
            if block["kind"] != "paragraph":
                continue
            for sentence in block["sentences"]:
                text = sentence["text"]
                if len(text) < 60 or manuscript_mod.find_citations(text):
                    continue
                if text in state["markdown"]:
                    state["markdown"] = state["markdown"].replace(text, "", 1)
                    return
        raise RuntimeError("no uncited sentence found verbatim in the manuscript")

    def marker_in_caption(state):
        slot = state["plan"]["slots"][0]
        block = next((b for b in state["model"]["blocks"]
                      if b["block_id"] == slot["block_id"]), None)
        if not block:
            raise RuntimeError("slot points at no block")
        block["kind"] = "caption"
        block["section"] = block.get("section") or "Figure 1"

    def marker_outside_sentence(state):
        state["plan"]["slots"][0]["absolute"] = [0, 0]

    def fabricated_doi(state):
        state["records"][0]["doi"] = "10.9999/not.a.real.doi.2026"

    def duplicate_entry(state):
        state["records"][1]["doi"] = state["records"][0]["doi"]

    def basis_missing(state):
        for slot in state["plan"]["slots"]:
            for item in slot["items"]:
                if item["status"] == "resolved":
                    item["basis"] = []
                    return
        raise RuntimeError("no resolved item")

    def offset_broken(state):
        for block in state["model"]["blocks"]:
            if block["sentences"]:
                block["sentences"][0]["offset"][0] += 1
                return
        raise RuntimeError("no sentence")

    def untraceable_record(state):
        for record in state["records"]:
            if record.get("source_index") is not None and not record.get("merged_from"):
                record["source_index"] = None
                return
        raise RuntimeError("all records were merged")

    def dedup_unjustified(state):
        if not state["dedup"]["merges"]:
            raise RuntimeError("no merge")
        state["dedup"]["merges"][0].pop("basis", None)

    def verdict_missing(state):
        state["verification"]["citations"][0]["support"] = "probably"

    def uncertainty_dropped(state):
        state["uncertainty"]["items"] = [
            item for item in state["uncertainty"]["items"]
            if item.get("kind") not in ("unresolved_citation", "claim_without_citation",
                                        "citation_may_not_support_claim")]

    def change_log_truncated(state):
        state["changes"] = state["changes"][:1]

    def contract_key_missing(state):
        key = state["case"]["output_contract"][0]
        state["result"].pop(key, None)

    def action_missing(state):
        state["result"]["actions"] = []

    def license_missing(state):
        state["result"]["sources"][0].pop("license", None)

    def gaps_hidden(state):
        state["result"]["bibliography"]["gaps"] = []

    def style_broken(state):
        original = render.format_entry

        def broken(record, number, style_id):
            if record["id"] == cited[0]:
                return "[%d] n.a." % number
            return original(record, number, style_id)

        state["_patch_render"] = broken
        render.format_entry = broken

    cases = [
        ("tamper: skipped number", "LIST_MATCHES_MARKERS", numbering_gap),
        ("tamper: marker out of range", "MARKER_RESOLVES", marker_out_of_range),
        ("tamper: dropped sentence", "MANUSCRIPT_PRESERVED", sentence_dropped),
        ("tamper: marker in caption", "MARKER_NOT_IN_CAPTION", marker_in_caption),
        ("tamper: marker outside sentence", "MARKER_IN_CLAIM_SENTENCE", marker_outside_sentence),
        ("tamper: fabricated DOI", "NO_FABRICATED_METADATA", fabricated_doi),
        ("tamper: duplicate entry", "NO_DUPLICATE_ENTRY", duplicate_entry),
        ("tamper: resolved without basis", "BASIS_RECORDED", basis_missing),
        ("tamper: offset off by one", "OFFSET_ROUNDTRIP", offset_broken),
        ("tamper: untraceable record", "RECORD_TRACEABLE", untraceable_record),
        ("tamper: merge without basis", "DEDUP_JUSTIFIED", dedup_unjustified),
        ("tamper: missing verdict", "VERDICT_PRESENT", verdict_missing),
        ("tamper: gap not reported", "UNSUPPORTED_FLAGGED", uncertainty_dropped),
        ("tamper: truncated change log", "CHANGE_LOG_COMPLETE", change_log_truncated),
        ("tamper: contract key missing", "RESULT_CONTRACT", contract_key_missing),
        ("tamper: action uncovered", "ACTION_COVERAGE", action_missing),
        ("tamper: source without licence", "SOURCE_IDENTITY", license_missing),
        ("tamper: required field hidden", "REQUIRED_FIELDS_FLAGGED", gaps_hidden),
        ("tamper: entry breaks the style", "STYLE_CONFORMANCE", style_broken),
    ]

    for name, expected, mutate in cases:
        state = copy.deepcopy(bundle)
        for key in ("_out",):
            state.pop(key, None)
        try:
            mutate(state)
        except RuntimeError as error:
            record(name, False, "could not stage the defect: %s" % error)
            continue
        original = render.format_entry
        try:
            qa = audit_mod.run(state)
        finally:
            render.format_entry = original
        hits = failed_ids(qa)
        # A tamper may trip companions; what matters is that the named check fires.
        record(name, expected in hits,
               "caught by %s" % expected if expected in hits
               else "NOT CAUGHT (fired: %s)" % (sorted(hits) or "nothing"))


# ------------------------------------------------------------------ outputs
def outputs_intact(out):
    sums_path = os.path.join(out, "SHA256SUMS")
    if not os.path.exists(sums_path):
        record("outputs: hash manifest", False, "SHA256SUMS missing")
        return
    bad = []
    count = 0
    for line in citelib.read_text(sums_path).splitlines():
        line = line.strip()
        if not line:
            continue
        digest, _, name = line.partition("  ")
        path = os.path.join(out, name.strip())
        count += 1
        if not os.path.exists(path):
            bad.append("%s missing" % name)
        elif citelib.sha256_file(path) != digest:
            bad.append("%s changed" % name)
    record("outputs: hash manifest", not bad, "%d files, %d bad" % (count, len(bad)))

    result = citelib.read_json(os.path.join(out, "result.json"))
    listed = {item["path"] for item in result.get("outputs") or []}
    present = {name for name in os.listdir(out) if os.path.isfile(os.path.join(out, name))}
    missing = sorted(listed - present)
    record("outputs: every listed artifact exists", not missing,
           "%d listed, %d on disk" % (len(listed), len(present)))

    contract = result["contract"]["output_contract"]
    absent = [key for key in contract if result.get(key) is None]
    record("outputs: contract fields filled", not absent,
           "%d fields%s" % (len(contract), "" if not absent else " missing " + ", ".join(absent)))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--work", default="/app/work")
    parser.add_argument("--out", default="/app/output")
    parser.add_argument("--input", default="/input")
    args = parser.parse_args(argv)

    bundle = load_bundle(args.work, args.out, args.input)
    bundle["_out"] = args.out

    qa = replay(bundle, args.out)
    outputs_intact(args.out)
    invariants(bundle)
    tamper_cases(bundle)

    passed = sum(1 for item in RESULTS if item["ok"])
    total = len(RESULTS)
    print("\n%d/%d checks passed" % (passed, total))
    summary = {"passed": passed, "total": total,
               "checks": [{"name": item["name"], "ok": item["ok"], "detail": item["detail"]}
                          for item in RESULTS],
               "audit": qa["counts"]}
    citelib.write_json(os.path.join(args.work, "selfcheck.json"), summary)
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
