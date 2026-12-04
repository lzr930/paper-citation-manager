"""Write the deliverables: manuscript, bibliography, maps and logs.

Everything a reviewer needs to check the work by hand is written out, because the
claim being made is "every citation can be traced back", and a claim like that is
only worth something if the trace is a file.

Text outputs are UTF-8 with LF endings. The .docx is a real OOXML package so the
manuscript can keep being edited in Word; the .html is the rendered preview of the
same segment list.
"""

import csv
import io
import json
import os

import citelib
import manuscript as manuscript_mod
import render


def csv_rows(plan, model, verification, records):
    by_id = {record["id"]: record for record in records}
    verdicts = {(c["slot_id"], c["record_id"]): c for c in verification["citations"]}
    blocks = {block["block_id"]: block for block in model["blocks"]}
    sentences = {}
    for block in model["blocks"]:
        for sentence in block["sentences"]:
            sentences[sentence["sid"]] = sentence
    numbers = plan["numbering"]["numbers"]
    rows = []
    for slot in plan["slots"]:
        block = blocks.get(slot["block_id"], {})
        sentence = sentences.get(slot["sid"], {})
        for item in slot["items"]:
            record = by_id.get(item.get("record_id"))
            verdict = verdicts.get((slot["slot_id"], item.get("record_id")), {})
            rows.append({
                "slot_id": slot["slot_id"],
                "number": numbers.get(item.get("record_id"), ""),
                "record_id": item.get("record_id") or "",
                "raw_key": (record or {}).get("raw_key", ""),
                "doi": (record or {}).get("doi", ""),
                "mode": slot["kind"],
                "status": item["status"],
                "support": verdict.get("support", ""),
                "block_id": slot["block_id"],
                "sentence_id": slot["sid"],
                "section": block.get("section", ""),
                "locator": citelib.make_locator(model["source_id"], slot["block_id"],
                                                sentence["offset"]) if sentence else "",
                "claim": reflow(sentence.get("text", ""))[:180],
                "basis": reflow("; ".join("%s: %s" % (b.get("signal"), b.get("detail"))
                                          for b in item.get("basis") or []))[:200],
            })
    return rows


def reflow(text):
    return " ".join((text or "").split())


def write_csv(path, rows):
    citelib.ensure_dir(os.path.dirname(path))
    with io.open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()) if rows else ["slot_id"],
                                lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def dedup_markdown(dedup_result):
    lines = ["# Duplicate decisions", "",
             "Every pair that looked similar enough to consider is listed, including the ones "
             "that were refused. Refusals are the point: merging two papers by the same author "
             "in the same year is the expensive mistake.", ""]
    groups = [("Merged", dedup_result["merges"]), ("Sent for review", dedup_result["reviews"]),
              ("Kept separate", dedup_result["refusals"])]
    for title, entries in groups:
        lines.append("## %s (%d)" % (title, len(entries)))
        lines.append("")
        if not entries:
            lines.append("_none_")
            lines.append("")
            continue
        lines.append("| kept | other | signals | basis |")
        lines.append("|-|-|-|-|")
        for entry in entries:
            signals = entry["signals"]
            marks = []
            if signals["doi_equal"]:
                marks.append("same DOI")
            elif signals["doi_conflict"]:
                marks.append("different DOI")
            marks.append("title %.2f" % signals["title_jaccard"])
            marks.append("authors %.2f" % signals["author_overlap"])
            if signals["year_delta"] is not None:
                marks.append("Δyear %d" % signals["year_delta"])
            lines.append("| `%s` | `%s` | %s | %s |"
                         % (entry["keys"][0], entry["keys"][1], "; ".join(marks),
                            entry["basis"] or "distinct works"))
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def uncertainty_items(plan, model, verification, dedup_result, records, style_id,
                      proposals, unsupported):
    items = []
    sentences = {}
    by_record = {record["id"]: record for record in records}
    for block in model["blocks"]:
        for sentence in block["sentences"]:
            sentences[sentence["sid"]] = sentence
    for slot in plan["slots"]:
        for item in slot["items"]:
            if item["status"] == "resolved":
                continue
            sentence = sentences.get(slot["sid"], {})
            items.append({
                "kind": "unresolved_citation" if item["status"] == "unresolved" else "ambiguous_citation",
                "slot_id": slot["slot_id"], "sentence_id": slot["sid"],
                "display": item.get("text"),
                "reason": item.get("reason") or "no record matched",
                "candidates": item.get("candidates") or [],
                "locator": citelib.make_locator(model["source_id"], slot["block_id"],
                                                sentence.get("offset") or [0, 0]),
                "recommended_action": "check the original source; the marker was kept as '?' "
                                      "rather than filled with a guess",
            })
    for citation in verification["citations"]:
        if citation.get("group_outlier"):
            items.append({
                "kind": "citation_may_not_support_claim",
                "slot_id": citation["slot_id"], "sentence_id": citation["sid"],
                "display": citation.get("display"),
                "record_id": citation.get("record_id"),
                "reason": next((r["detail"] for r in citation["reasons"]
                                if r["code"] == "no_support_in_group"), ""),
                "locator": citation["evidence"].get("locator"),
                "recommended_action": "confirm by reading the cited work; titles alone cannot "
                                      "settle this",
            })
    for entry in dedup_result["reviews"]:
        items.append({
            "kind": "duplicate_needs_review", "keys": entry["keys"],
            "reason": entry["basis"],
            "recommended_action": "decide by hand; both records were kept",
        })
    for record in records:
        if record.get("missing"):
            items.append({
                "kind": "record_missing_fields", "record_id": record["id"],
                "raw_key": record.get("raw_key"),
                "missing": record["missing"],
                "reason": "the library entry does not carry these fields; nothing was filled in",
                "recommended_action": "complete the entry from the publisher record",
            })
    for entry in proposals:
        if entry["decision"] == "review":
            items.append({
                "kind": "citation_suggested_not_inserted",
                "sentence_id": entry["sid"], "block_id": entry["block_id"],
                "sentence": entry.get("sentence"),
                "best": entry["best"], "score": entry["score"],
                "candidate": by_record.get(entry["best"], {}).get("title"),
                "candidate_key": by_record.get(entry["best"], {}).get("raw_key"),
                "reason": "similarity below the insertion threshold",
                "recommended_action": "read the sentence and the candidate; insert manually if it fits",
            })
    for entry in unsupported[:40]:
        items.append({
            "kind": "claim_without_citation", "sentence_id": entry["sid"],
            "block_id": entry["block_id"], "best": entry["best"], "score": entry["score"],
            "reason": "the sentence makes a checkable claim but carries no citation, and a "
                      "library record shares %d%% of its terms" % int(entry["score"] * 100),
            "recommended_action": "confirm whether a source is needed; nothing was inserted",
        })
    return items


def write_outputs(out_dir, model, plan, style_id, records, dedup_result, verification,
                  proposals, unsupported, extra):
    citelib.ensure_dir(out_dir)
    artifacts = []

    def note(name, path):
        artifacts.append({"name": name, "path": os.path.relpath(path, out_dir),
                          "bytes": os.path.getsize(path),
                          "sha256": citelib.sha256_file(path)})

    markdown_path = os.path.join(out_dir, "manuscript.revised.md")
    citelib.write_text(markdown_path, render.manuscript_markdown(model, plan, style_id))
    note("manuscript_markdown", markdown_path)

    docx_path = os.path.join(out_dir, "manuscript.revised.docx")
    render.write_docx(docx_path, model, plan, style_id, model.get("title"))
    note("manuscript_docx", docx_path)

    html_path = os.path.join(out_dir, "manuscript.revised.html")
    note_text = ("Preview rendered from the same segment list as the .docx. "
                 "Markers in %s are %s." % (
                     style_id, "superscript" if render.marker_superscript(style_id) else "inline"))
    citelib.write_text(html_path, render.manuscript_html(
        model, plan, style_id, model.get("title"), note_text))
    note("manuscript_html", html_path)

    refs_path = os.path.join(out_dir, "references.%s.txt" % style_id)
    by_id = {record["id"]: record for record in records}
    numbers = plan["numbering"]
    lines = [render.style(style_id).get("bibliography_heading", "References"), ""]
    for record_id in numbers["order"]:
        lines.append(render.format_entry(by_id[record_id], numbers["numbers"][record_id], style_id))
        lines.append("")
    citelib.write_text(refs_path, "\n".join(lines).rstrip() + "\n")
    note("reference_list", refs_path)

    bib_path = os.path.join(out_dir, "references.normalised.bib")
    citelib.write_text(bib_path, normalised_bibtex(records, plan))
    note("normalised_bibtex", bib_path)

    rows = csv_rows(plan, model, verification, records)
    csv_path = os.path.join(out_dir, "citation-map.csv")
    write_csv(csv_path, rows)
    note("citation_map", csv_path)

    citelib.write_json(os.path.join(out_dir, "citation-map.json"),
                       {"case_id": extra["case_id"], "rows": rows})
    note("citation_map_json", os.path.join(out_dir, "citation-map.json"))

    citelib.write_json(os.path.join(out_dir, "dedup-log.json"), dedup_result)
    note("dedup_log", os.path.join(out_dir, "dedup-log.json"))
    dedup_md = os.path.join(out_dir, "dedup-log.md")
    citelib.write_text(dedup_md, dedup_markdown(dedup_result))
    note("dedup_log_md", dedup_md)

    citelib.write_json(os.path.join(out_dir, "verification.json"), verification)
    note("verification", os.path.join(out_dir, "verification.json"))

    changes = change_entries(model, plan, style_id)
    citelib.write_json(os.path.join(out_dir, "change-log.json"),
                       {"case_id": extra["case_id"], "entries": changes})
    note("change_log", os.path.join(out_dir, "change-log.json"))

    items = uncertainty_items(plan, model, verification, dedup_result, records, style_id,
                             proposals, unsupported)
    citelib.write_json(os.path.join(out_dir, "uncertainty.json"), {
        "case_id": extra["case_id"], "items": items,
        "summary": {"items": len(items), "by_kind": kind_counts(items)},
        "limits": extra["limits"],
    })
    note("uncertainty", os.path.join(out_dir, "uncertainty.json"))
    return artifacts, changes, items


LIMITS = [
    "Claim-to-reference support is judged from titles and abstracts only; without full text, "
    "'undetermined' means undecidable, not doubtful.",
    "A citation deleted from a group that still has citations leaves no trace in the text; "
    "only wholly uncited sentences can be detected.",
    "DOI resolution was not attempted: the pipeline runs offline, so a DOI is checked for "
    "shape and uniqueness, not for existence at the registration agency.",
    "Tables and figure captions are read but never used as insertion points.",
]


def limits_for(model):
    limits = list(LIMITS)
    if model.get("format") == "pdf":
        limits.append("The manuscript came from a PDF; text was extracted without layout "
                      "analysis, so paragraph boundaries are approximate.")
    return limits


def kind_counts(items):
    counts = {}
    for item in items:
        counts[item["kind"]] = counts.get(item["kind"], 0) + 1
    return counts


def change_entries(model, plan, style_id):
    """One entry per block whose rendered text differs from the input."""
    by_id = {record["id"]: record for record in plan["_records"]}
    numbers = plan["numbering"]
    entries = []
    for block in model["blocks"]:
        slots = [slot for slot in plan["slots"] if slot["block_id"] == block["block_id"]]
        if not slots:
            continue
        segments = render.block_segments(block, slots, numbers, style_id, by_id)
        after = "".join(chunk for chunk, _ in segments)
        if after == block["text"]:
            continue
        changes = []
        for slot in slots:
            before = block["text"][slot["span"][0]:slot["span"][1]] if not slot["inserted"] else ""
            after_marker = "".join(chunk for chunk, kind in segments
                                   if kind == "marker") if slot["inserted"] else ""
            changes.append({
                "slot_id": slot["slot_id"],
                "kind": "inserted" if slot["inserted"] else "converted",
                "before": before or "(nothing)",
                "after": after_marker or _marker_at(segments, slot,
                                                    block, numbers, style_id, by_id),
                "status": slot["status"],
            })
        entries.append({
            "block_id": block["block_id"], "section": block["section"],
            "before_sha256": citelib.sha256_text(block["text"]),
            "after_sha256": citelib.sha256_text(after),
            "slots": changes,
        })
    return entries


def _marker_at(segments, slot, block, numbers, style_id, by_id):
    """The marker text produced for a slot, without re-deriving the whole block."""
    resolved = [rid for rid in slot["records"] if rid in numbers["numbers"]]
    return render.marker_text(resolved, numbers, style_id, by_id,
                              slot["status"] == "needs_review")


def normalised_bibtex(records, plan):
    """The merged library, keyed and ordered as it appears in the list."""
    numbers = plan["numbering"]
    by_id = {record["id"]: record for record in records}
    out = []
    for record_id in numbers["order"]:
        record = by_id[record_id]
        key = record.get("raw_key") or record["id"].replace("-", "")
        fields = [("title", record.get("title")),
                  ("author", " and ".join(
                      ("%s, %s" % (a["family"], a.get("given") or "")).strip().rstrip(",")
                      for a in record.get("authors") or [])),
                  ("year", record.get("year")), ("journal", record.get("container")),
                  ("volume", record.get("volume")), ("number", record.get("issue")),
                  ("pages", record.get("pages")), ("doi", record.get("doi")),
                  ("publisher", record.get("publisher"))]
        out.append("@%s{%s," % (record.get("type", "misc"), key))
        for name, value in fields:
            if value in (None, "", 0):
                continue
            out.append("  %s = {%s}," % (name, str(value).replace("{", "").replace("}", "")))
        if len(record.get("identifiers") or []) > 1:
            out.append("  note = {merged identifiers: %s}," % ", ".join(record["identifiers"]))
        out.append("}")
    return "\n\n".join(out) + "\n"
