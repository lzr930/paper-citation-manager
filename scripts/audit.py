"""Twenty-two error-level checks and eight warnings, all mechanical.

The audit exists because a citation pipeline can look right and be wrong: numbers
can be contiguous while pointing at the wrong entry, a list can be complete while
a marker sits in a figure caption, and a rewritten manuscript can read perfectly
while quietly dropping a sentence. Every check below reads the *rendered* text
where it can, not the plan, so a formatter bug cannot hide behind a correct plan.

Errors block `status: success`. Warnings are honest gaps: an uncited library
record, a citation that only a human can adjudicate, a year that agrees to within
one. They are reported, not silenced.
"""

import re
import unicodedata
from collections import Counter

import citelib
import manuscript as manuscript_mod
import render

MARKER = re.compile(r"\[([0-9]+(?:[-,][0-9]+)*(?:,\?)?|\?)\]")


def norm(text):
    return unicodedata.normalize("NFKC", text or "").strip()


def expand(body):
    """'1-3,5,?' -> [1,2,3,5]; '?' is dropped."""
    out = []
    for part in body.split(","):
        part = part.strip()
        if part.isdigit():
            out.append(int(part))
        elif "-" in part:
            start, end = part.split("-", 1)
            if start.isdigit() and end.isdigit():
                out.extend(range(int(start), int(end) + 1))
    return out


def run(bundle):
    checks = []
    state = dict(bundle)
    md = state["markdown"]
    plan = state["plan"]
    model = state["model"]
    records = state["records"]
    raw_records = state.get("raw_records") or records
    dedup = state["dedup"]
    verification = state["verification"]
    style_id = state["style_id"]
    spec = render.style(style_id)
    numbers = plan["numbering"]
    total = len(numbers["order"])

    # ---------------------------------------------------------------- helpers
    def check(check_id, severity, description, failures, hint=""):
        failures = [failure for failure in failures if failure]
        checks.append({"id": check_id, "severity": severity, "description": description,
                       "pass": not failures, "failures": failures[:12],
                       "count": len(failures), "hint": hint})

    parsed = manuscript_mod.split_bibliography(manuscript_mod.parse_text(md, "markdown"))
    body_text = "\n\n".join(block["text"] for block in parsed["blocks"])

    # 1 -------------------------------------------------------------------
    contract = state["case"].get("output_contract") or []
    missing = [key for key in contract
               if key not in state["result"] or state["result"][key] is None]
    check("RESULT_CONTRACT", "error",
          "result.json carries case_id, status and every key the case asked for",
          (["missing: %s" % ", ".join(missing)] if missing else []) +
          ([] if state["result"].get("case_id") else ["case_id is empty"]))

    # 2 -------------------------------------------------------------------
    def sentences_of(doc):
        out = []
        for block in doc["blocks"]:
            if block["kind"] in ("front", "table"):
                continue
            for sentence in block["sentences"]:
                text = norm(manuscript_mod.plain_text(sentence["text"]))
                if text:
                    out.append(text)
        return out

    before = Counter(sentences_of(model))
    after = Counter(sentences_of(parsed))
    lost = [text for text in before if after[text] < before[text]]
    check("MANUSCRIPT_PRESERVED", "error",
          "every input sentence survives in the rewritten manuscript",
          ["lost: %s" % text[:110] for text in lost[:6]])

    # 3 -------------------------------------------------------------------
    markers = [(m.start(), m.group(1)) for m in MARKER.finditer(body_text)]
    bad_numbers = []
    for _, body in markers:
        for part in body.split(","):
            part = part.strip()
            if part in ("?", ""):
                continue
            if "-" in part:
                start, end = part.split("-")
                if not (start.isdigit() and end.isdigit()):
                    bad_numbers.append(part)
                    continue
                if not (1 <= int(start) <= total and 1 <= int(end) <= total):
                    bad_numbers.append(part)
            elif not part.isdigit() or not (1 <= int(part) <= total):
                bad_numbers.append(part)
    check("MARKER_RESOLVES", "error",
          "every rendered marker points at a number between 1 and %d" % total,
          ["out of range: %s" % value for value in bad_numbers])

    # 4 -------------------------------------------------------------------
    first_seen = []
    for _, body in markers:
        for value in expand(body):
            if value not in first_seen:
                first_seen.append(value)
    expected = list(range(1, total + 1))
    order_ok = first_seen == expected
    check("NUMBERING_FIRST_APPEARANCE", "error",
          "numbers are assigned in order of first appearance",
          [] if order_ok else ["first-seen order: %s" % first_seen[:20]])

    # 5 -------------------------------------------------------------------
    cited = set()
    duplicates_inside = []
    for _, body in markers:
        local = expand(body)
        if len(local) != len(set(local)):
            duplicates_inside.append(body)
        cited.update(local)
    check("NUMBERING_CONTIGUOUS", "error",
          "the cited numbers are exactly 1..N with no repeats inside a marker",
          (["gap: %s" % sorted(set(range(1, total + 1)) - cited)] if cited != set(range(1, total + 1)) else [])
          + ["repeated number in [%s]" % body for body in duplicates_inside])

    # 6 -------------------------------------------------------------------
    list_numbers = []
    for record_id in numbers["order"]:
        entry = render.format_entry(state["by_id"][record_id], numbers["numbers"][record_id], style_id)
        match = re.match(r"^\[(\d+)\]", entry)
        if match:
            list_numbers.append(int(match.group(1)))
    check("LIST_MATCHES_MARKERS", "error",
          "the reference list holds exactly the cited records, in number order",
          ([] if sorted(cited) == sorted(list_numbers) else
           ["cited %s vs listed %s" % (sorted(cited)[:12], sorted(list_numbers)[:12])]) +
          ([] if list_numbers == sorted(list_numbers) else ["list is not in ascending number order"]) +
          ([] if len(numbers["order"]) == total else ["list length %d != %d" % (len(numbers["order"]), total)]))

    # 7 -------------------------------------------------------------------
    outside = []
    for slot in plan["slots"]:
        block = next((b for b in model["blocks"] if b["block_id"] == slot["block_id"]), None)
        if not block:
            outside.append("%s: no block" % slot["slot_id"])
            continue
        sentence = next((s for s in block["sentences"] if s["sid"] == slot["sid"]), None)
        if not sentence:
            outside.append("%s: no sentence" % slot["slot_id"])
            continue
        position = slot["absolute"][0]
        if not (sentence["offset"][0] <= position <= sentence["offset"][1]):
            outside.append("%s: marker at %d outside sentence %s"
                           % (slot["slot_id"], position, sentence["offset"]))
    check("MARKER_IN_CLAIM_SENTENCE", "error",
          "every marker sits inside the sentence that carries its claim",
          outside)

    # 8 -------------------------------------------------------------------
    caption_hits = []
    for slot in plan["slots"]:
        block = next((b for b in model["blocks"] if b["block_id"] == slot["block_id"]), None)
        if block and block["kind"] in ("caption", "table"):
            caption_hits.append("%s in %s" % (slot["slot_id"], block["kind"]))
    check("MARKER_NOT_IN_CAPTION", "error",
          "no citation was placed in a table or a figure caption",
          caption_hits)

    # 9 -------------------------------------------------------------------
    anchor_failures = []
    for block in model["blocks"]:
        for sentence in block["sentences"]:
            start, end = sentence["offset"]
            if model["text"][start:end] != sentence["text"]:
                anchor_failures.append("%s: offset does not slice the sentence" % sentence["sid"])
    check("OFFSET_ROUNDTRIP", "error",
          "every sentence offset reproduces the sentence from the canonical text",
          anchor_failures)

    # 10 ------------------------------------------------------------------
    unbasis = []
    for slot in plan["slots"]:
        for item in slot["items"]:
            if item["status"] != "resolved":
                continue
            basis = [b for b in item.get("basis") or [] if b.get("signal") and b.get("detail")]
            if not basis:
                unbasis.append("%s: %s has no basis" % (slot["slot_id"], item.get("text") or "inserted"))
    check("BASIS_RECORDED", "error",
          "every resolved citation records why it resolved",
          unbasis)

    # 11 ------------------------------------------------------------------
    unknown = [record_id for record_id in numbers["order"]
               if record_id not in {record["id"] for record in records}]
    orphan = [record["id"] for record in records
              if record.get("source_index") is None and not record.get("merged_from")]
    check("RECORD_TRACEABLE", "error",
          "every record in the list traces back to a library entry",
          ["not in library: %s" % value for value in unknown] +
          ["no source index: %s" % value for value in orphan])

    # 12 ------------------------------------------------------------------
    source_values = {}
    for record in records:
        group = [record["id"]] + (record.get("merged_from") or [])
        values = set()
        for member in raw_records:
            if member["id"] in group:
                values.add(citelib.fold(member.get("title")))
                values.add(citelib.fold(member.get("container")))
                values.add(str(member.get("year")))
                values.add(str(member.get("volume")))
                values.add(str(member.get("pages")))
                values.add(citelib.fold(member.get("doi")))
        source_values[record["id"]] = values
    fabricated = []
    for record in records:
        values = source_values[record["id"]]
        for field in ("title", "container", "volume", "pages", "doi"):
            value = record.get(field)
            if value and citelib.fold(value) not in values:
                fabricated.append("%s: %s=%r not present in any source record"
                                  % (record["id"], field, value))
    check("NO_FABRICATED_METADATA", "error",
          "no rendered field was invented; each value exists in a source record",
          fabricated)

    # 13 ------------------------------------------------------------------
    bad_style = []
    for record_id in numbers["order"]:
        record = state["by_id"][record_id]
        entry = render.format_entry(record, numbers["numbers"][record_id], style_id)
        pattern = (spec.get("audit") or {}).get(record.get("type")) or \
                  (spec.get("audit") or {}).get("misc")
        if pattern and not re.match(pattern, entry):
            bad_style.append("%s: %s" % (record_id, entry[:120]))
    check("STYLE_CONFORMANCE", "error",
          "every rendered entry matches the %s pattern for its type" % style_id,
          bad_style)

    # 14 ------------------------------------------------------------------
    gaps = {gap["record_id"]: set(gap["missing"])
            for gap in state["result"].get("bibliography", {}).get("gaps", [])}
    unflagged = []
    for record in records:
        required = (spec.get("required") or {}).get(record.get("type"), [])
        missing_fields = {field for field in required if not record.get(field)}
        if missing_fields - gaps.get(record["id"], set()):
            unflagged.append("%s: %s" % (record["id"], ", ".join(sorted(missing_fields))))
    check("REQUIRED_FIELDS_FLAGGED", "error",
          "every record missing a required field says so in the output",
          unflagged)

    # 15 ------------------------------------------------------------------
    rendered = [render.format_entry(state["by_id"][record_id], numbers["numbers"][record_id], style_id)
                for record_id in numbers["order"]]
    seen_doi, seen_text, collisions = {}, {}, []
    for record_id, entry in zip(numbers["order"], rendered):
        record = state["by_id"][record_id]
        doi = citelib.fold(record.get("doi"))
        if doi:
            if doi in seen_doi:
                collisions.append("same DOI in %s and %s" % (seen_doi[doi], record_id))
            seen_doi[doi] = record_id
        key = re.sub(r"^\[\d+\]\s*", "", entry).strip()
        if key in seen_text:
            collisions.append("identical entries %s and %s" % (seen_text[key], record_id))
        seen_text[key] = record_id
    check("NO_DUPLICATE_ENTRY", "error",
          "no two list entries are the same work",
          collisions)

    # 16 ------------------------------------------------------------------
    unjustified = []
    for entry in dedup["merges"]:
        if not entry.get("basis") or not entry.get("signals"):
            unjustified.append("merge without basis: %s" % entry["keys"])
        signals = entry.get("signals") or {}
        if (signals.get("doi_conflict") and entry.get("kind") != "version"):
            unjustified.append("merged two different DOIs without a version basis: %s" % entry["keys"])
    for entry in dedup["refusals"]:
        if not entry.get("basis"):
            unjustified.append("refusal without basis: %s" % entry["keys"])
    check("DEDUP_JUSTIFIED", "error",
          "every merge and every refusal carries its signals and its reason",
          unjustified)

    # 17 ------------------------------------------------------------------
    verdict_missing = []
    for citation in verification["citations"]:
        if citation.get("record_id") and citation.get("support") not in ("supported", "weak", "undetermined"):
            verdict_missing.append("%s: support=%r" % (citation["slot_id"], citation.get("support")))
        if citation.get("status") not in ("ok", "needs_review", "unresolved"):
            verdict_missing.append("%s: status=%r" % (citation["slot_id"], citation.get("status")))
    check("VERDICT_PRESENT", "error",
          "every citation has a support verdict and an integrity status",
          verdict_missing)

    # 18 ------------------------------------------------------------------
    uncertainty_kinds = {(item.get("slot_id"), item["kind"])
                         for item in state["uncertainty"]["items"]}
    unflagged_uncertainty = []
    for citation in verification["citations"]:
        if citation["status"] in ("needs_review", "unresolved"):
            if not any(slot == citation["slot_id"] for slot, _ in uncertainty_kinds):
                unflagged_uncertainty.append("%s: %s" % (citation["slot_id"], citation["status"]))
        if citation.get("group_outlier"):
            if (citation["slot_id"], "citation_may_not_support_claim") not in uncertainty_kinds:
                unflagged_uncertainty.append("%s: group outlier not reported" % citation["slot_id"])
    check("UNSUPPORTED_FLAGGED", "error",
          "every questionable citation is written into uncertainty.json",
          unflagged_uncertainty)

    # 19 ------------------------------------------------------------------
    unmarked = []
    for slot in plan["slots"]:
        if slot["status"] != "needs_review":
            continue
        block = next(b for b in model["blocks"] if b["block_id"] == slot["block_id"])
        segments = render.block_segments(block, [slot], numbers, style_id, state["by_id"])
        marker = "".join(chunk for chunk, kind in segments if kind == "marker")
        if "?" not in marker:
            unmarked.append("%s rendered %r" % (slot["slot_id"], marker))
    check("UNRESOLVED_MARKED", "error",
          "an unresolved citation is visible in the text as '?', not silently dropped",
          unmarked)

    # 20 ------------------------------------------------------------------
    changed = {entry["block_id"] for entry in state["changes"]}
    missing_changes = []
    for block in model["blocks"]:
        slots = [slot for slot in plan["slots"] if slot["block_id"] == block["block_id"]]
        if not slots:
            continue
        segments = render.block_segments(block, slots, numbers, style_id, state["by_id"])
        if "".join(chunk for chunk, _ in segments) != block["text"] and block["block_id"] not in changed:
            missing_changes.append(block["block_id"])
    for entry in state["changes"]:
        if not entry.get("before_sha256") or not entry.get("after_sha256"):
            missing_changes.append("%s: no hash" % entry["block_id"])
    check("CHANGE_LOG_COMPLETE", "error",
          "every edited block has a before/after record",
          missing_changes)

    # 21 ------------------------------------------------------------------
    wanted = [action for action in state["case"].get("actions") or []]
    covered = {item["action"] for item in state["result"].get("actions", [])}
    check("ACTION_COVERAGE", "error",
          "each action the case asked for has a status and a count",
          ["uncovered: %s" % action for action in wanted if action not in covered])

    # 22 ------------------------------------------------------------------
    identity = []
    sources = state["result"].get("sources") or []
    dois = [source.get("doi") for source in sources if source.get("doi")]
    if len(set(dois)) != len(dois):
        identity.append("two sources share a DOI")
    for source in sources:
        if not source.get("license"):
            identity.append("%s has no licence recorded" % source.get("source_id"))
        if not source.get("sha256"):
            identity.append("%s has no hash" % source.get("source_id"))
    check("SOURCE_IDENTITY", "error",
          "each source keeps its own DOI, licence and hash",
          identity)

    # ------------------------------------------------------------- warnings
    uncited = [record["id"] for record in records if record["id"] not in numbers["numbers"]]
    check("UNCITED_RECORD", "warning",
          "library records that never appear in the text",
          ["%s (%s)" % (record_id, next(r.get("raw_key") for r in records if r["id"] == record_id))
           for record_id in uncited])

    check("CLAIM_WITHOUT_CITATION", "warning",
          "sentences that make a checkable claim but carry no citation",
          ["%s: %s" % (item["sid"], item["sentence"][:80]) for item in state["unsupported"]])

    tolerances = [c for c in verification["citations"]
                  if any(r["code"] == "year_off_by_one" for r in c["reasons"])]
    check("YEAR_TOLERANCE", "warning",
          "citations whose year differs from the record by one",
          ["%s: %s" % (c["slot_id"], c["display"]) for c in tolerances])

    inferred = [record["id"] for record in records
                if record.get("metadata_source") == "citation_string" or record.get("inferred")]
    check("FIELD_INFERRED", "warning",
          "records whose metadata came from a citation string, not from a deposit",
          inferred)

    ambiguous = [c for c in verification["citations"] if c["status"] == "unresolved"
                 and any(r["code"] == "ambiguous_citation" for r in c["reasons"])]
    check("AMBIGUOUS_CITATION", "warning",
          "citations the library cannot separate",
          ["%s: %s" % (c["slot_id"], c["display"]) for c in ambiguous])

    outliers = [c for c in verification["citations"] if c.get("group_outlier")]
    check("CITATION_GROUP_OUTLIER", "warning",
          "a citation with no lexical support inside a group that has some",
          ["%s: %s" % (c["slot_id"], c.get("record", {}).get("title", "")[:70]) for c in outliers])

    short = [entry for entry in rendered if len(entry) < 40]
    check("SHORT_ENTRY", "warning",
          "list entries too short to be a complete reference",
          short)

    if len(records) < 3:
        check("LIBRARY_SMALL", "warning", "the library is suspiciously small",
              ["only %d records" % len(records)])
    else:
        check("LIBRARY_SMALL", "warning", "the library is suspiciously small", [])

    cited_blocks = {slot["block_id"] for slot in plan["slots"]}
    cited_counts = {}
    for block in model["blocks"]:
        if block["kind"] not in ("paragraph", "list_item"):
            continue
        key = block["section"]
        cited_counts[key] = cited_counts.get(key, 0) + (1 if block["block_id"] in cited_blocks else 0)
    section_paragraphs = {}
    for block in model["blocks"]:
        if block["kind"] in ("paragraph", "list_item") and block["section"]:
            section_paragraphs[block["section"]] = section_paragraphs.get(block["section"], 0) + 1
    empty_sections = [section for section, count in cited_counts.items()
                      if count == 0 and section and section_paragraphs.get(section)]
    check("SECTION_WITHOUT_CITATIONS", "warning",
          "sections that cite nothing at all",
          sorted(set(empty_sections))[:8])

    errors = [c for c in checks if c["severity"] == "error" and not c["pass"]]
    warnings = [c for c in checks if c["severity"] == "warning" and not c["pass"]]
    return {
        "checks": checks,
        "counts": {"checks": len(checks), "errors": len(errors), "warnings": len(warnings),
                   "passed": len(checks) - len(errors) - len(warnings)},
        "failed_ids": {"error": [c["id"] for c in errors],
                       "warning": [c["id"] for c in warnings]},
    }
