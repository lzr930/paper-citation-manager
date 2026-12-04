"""What a naive citation tool does with the same two files, measured the same way.

The point of a baseline is not to be bad on purpose. It is to be the thing a
careful person writes in twenty minutes with a regular expression: read the .bib,
find every `[n]`, renumber by first appearance, print a list, stop. That tool
gets the easy half right — numbers stay contiguous, the list stays in order — and
is silent about everything that needs a judgement: it merges nothing, so the
duplicate entries stay; it resolves nothing it cannot match exactly, so author-year
citations are left as prose; it verifies nothing, so a citation that contradicts
its claim looks exactly like one that supports it.

Both outputs are measured with the same functions, so the comparison is about
coverage rather than about effort.

    python scripts/baseline.py --input examples/demo-case/input \\
        --out examples/demo-case/output --work examples/demo-case/.baseline
"""

import argparse
import json
import os
import re
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import citelib                        # noqa: E402
import manuscript as manuscript_mod   # noqa: E402
import render                         # noqa: E402

BIB_ENTRY = re.compile(r"@(\w+)\s*\{\s*([^,\s]+)\s*,(.*?)\n\}", re.S)
BIB_FIELD = re.compile(r"(\w+)\s*=\s*\{((?:[^{}]|\{[^{}]*\})*)\}", re.S)


def parse_bib(text):
    """Deliberately shallow: top-level fields, no crossref, no LaTeX cleanup."""
    entries = []
    for _, key, body in BIB_ENTRY.findall(text):
        fields = {name.lower(): value.strip() for name, value in BIB_FIELD.findall(body)}
        entries.append({
            "key": key,
            "doi": fields.get("doi", "").strip(),
            "title": re.sub(r"[{}]", "", fields.get("title", "")).strip(),
            "year": fields.get("year", "").strip(),
            "container": re.sub(r"[{}]", "", fields.get("journal", "")).strip(),
            "author": re.sub(r"[{}]", "", fields.get("author", "")).strip(),
        })
    return entries


def surname_of(author_field):
    """First author, last token before any comma. Enough for an exact match."""
    first = re.split(r"\s+and\s+|;", author_field or "")[0].strip()
    if not first:
        return ""
    if "," in first:
        return first.split(",")[0].strip().lower()
    return first.split()[-1].strip().lower()


def naive_manuscript(text, entries):
    """Convert what matches exactly, leave the rest as prose, number by appearance.

    Two rules, both mechanical: `[n]` maps through the library's own order, and
    `(Surname, Year)` maps to a record with that surname and that year. There is no
    tolerance, no disambiguation, no basis: the first record that matches wins.
    """
    order = []
    index = {}

    def assign(source):
        if source not in index:
            order.append(source)
            index[source] = len(order)
        return index[source]

    by_surname = {}
    for position, entry in enumerate(entries):
        by_surname.setdefault((surname_of(entry["author"]), entry["year"]), position)

    def swap_numeric(match):
        numbers = []
        for part in match.group(1).split(","):
            part = part.strip()
            if part.isdigit():
                numbers.append(int(part))
            elif "-" in part:
                start, end = part.split("-")
                if start.isdigit() and end.isdigit():
                    numbers.extend(range(int(start), int(end) + 1))
        if not numbers:
            return match.group(0)
        mapped = [assign(number - 1) for number in numbers if 0 <= number - 1 < len(entries)]
        return "[%s]" % render.compress(mapped) if mapped else match.group(0)

    def swap_author_year(match):
        inner = match.group(1)
        mapped, kept = [], []
        for piece in inner.split(";"):
            piece = piece.strip()
            found = re.search(r"((?:19|20)\d{2})", piece)
            if not found:
                kept.append(piece)
                continue
            surname = re.split(r"\s+et al|,|\s", piece)[0].strip().lower()
            position = by_surname.get((surname, found.group(1)))
            if position is None:
                kept.append(piece)
            else:
                mapped.append(assign(position))
        out = ""
        if mapped:
            out += "[%s]" % render.compress(mapped)
        if kept:
            out += " " + "(" + "; ".join(kept) + ")"
        return out or match.group(0)

    body = re.sub(r"\[([0-9][0-9,\-]*)\]", swap_numeric, text)
    body = manuscript_mod.AUTHOR_YEAR.sub(swap_author_year, body)
    return body, order, index


def naive_list(entries, order):
    lines = []
    for position, source in enumerate(order, 1):
        entry = entries[source]
        authors = entry["author"].split(" and ")[0].strip() or "Anon"
        lines.append("[%d] %s. %s. %s, %s." % (position, authors, entry["title"].rstrip("."),
                                                entry["container"], entry["year"]))
    return lines


def measure(text, list_lines, entries, label):
    """Facts both outputs can be scored on, computed without trusting either."""
    dois = []
    for line in list_lines:
        found = re.search(r"10\.\d{4,9}/[^\s,;]+", line)
        if found:
            dois.append(found.group(0).lower().rstrip("."))
    duplicate_dois = len(dois) - len(set(dois))
    titles = [citelib.norm_title(re.sub(r"^\[\d+\]\s*", "", line)) for line in list_lines]
    duplicate_titles = len(titles) - len(set(titles))

    markers = re.findall(r"\[([0-9][0-9,\-]*|\?)\]", text)
    numbers = set()
    for body in markers:
        for part in body.split(","):
            if part.strip().isdigit():
                numbers.add(int(part.strip()))
            elif "-" in part:
                start, end = part.split("-")
                if start.isdigit() and end.isdigit():
                    numbers.update(range(int(start), int(end) + 1))
    dangling = sorted(number for number in numbers if not (1 <= number <= len(list_lines)))

    author_year = len(manuscript_mod.AUTHOR_YEAR.findall(text))
    with_doi = sum(1 for line in list_lines if re.search(r"10\.\d{4,9}/", line))
    markup = sum(1 for line in list_lines
                 if re.search(r"&[a-z]+;|<i>|</i>|<sub>|</sub>", line))
    return {
        "label": label,
        "lines": len(list_lines),
        "markers": len(markers),
        "duplicate_entry": duplicate_dois + duplicate_titles,
        "dangling_marker": len(dangling),
        "unresolved_visible": text.count("[?]"),
        "author_year_left": author_year,
        "doi_in_list": with_doi,
        "raw_markup": markup,
    }


def arm_metrics(result, output_dir):
    """The same questions, answered by the delivered artefacts."""
    revised = citelib.read_text(os.path.join(output_dir, "manuscript.revised.md"))
    revised = revised.split("\n## References")[0]
    lines = [line for line in
             citelib.read_text(os.path.join(output_dir, "references.gbt7714-2015.txt")).splitlines()
             if line.strip().startswith("[")]
    measured = measure(revised, lines, [], "arm")
    verification = citelib.read_json(os.path.join(output_dir, "verification.json"))
    with_basis = 0
    resolved = 0
    for item in citelib.read_json(os.path.join(output_dir, "citation-map.json"))["rows"]:
        if item.get("status") == "resolved":
            resolved += 1
            if item.get("basis"):
                with_basis += 1
    dedup = citelib.read_json(os.path.join(output_dir, "dedup-log.json"))
    uncertainty = citelib.read_json(os.path.join(output_dir, "uncertainty.json"))
    measured.update({
        "label": "arm",
        "verdicts": len(verification["citations"]),
        "basis": "%d/%d" % (with_basis, resolved),
        "merged": len(dedup["merges"]),
        "flagged": len(uncertainty["items"]),
        "artifacts": len(result["outputs"]),
        "checks": result["qa"]["checks"],
    })
    return measured


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--input", default="examples/demo-case/input")
    parser.add_argument("--out", default="examples/demo-case/output")
    parser.add_argument("--work", default="examples/demo-case/.baseline")
    args = parser.parse_args(argv)

    citelib.ensure_dir(args.work)
    manuscript = citelib.read_text(os.path.join(args.input, "manuscript.md"))
    entries = parse_bib(citelib.read_text(os.path.join(args.input, "library.bib")))

    text, order, _ = naive_manuscript(manuscript, entries)
    lines = naive_list(entries, order)
    citelib.write_text(os.path.join(args.work, "manuscript.naive.md"),
                       text.rstrip() + "\n\n## References\n\n" + "\n".join(lines) + "\n")
    citelib.write_text(os.path.join(args.work, "references.naive.txt"), "\n".join(lines) + "\n")

    naive = measure(text, lines, entries, "naive")
    naive.update({"verdicts": 0, "basis": "0/0", "merged": 0, "flagged": 0,
                  "artifacts": 2, "checks": 0})

    result_path = os.path.join(args.out, "result.json")
    if not os.path.exists(result_path):
        print("no result.json in %s; run the pipeline first" % args.out)
        return 2
    arm = arm_metrics(citelib.read_json(result_path), args.out)

    keys = [("lines", "reference list entries"), ("markers", "citation markers"),
            ("duplicate_entry", "duplicate list entries"), ("dangling_marker", "markers pointing nowhere"),
            ("unresolved_visible", "unresolved shown as [?]"),
            ("author_year_left", "author-year left as prose"),
            ("doi_in_list", "entries carrying a DOI"),
            ("raw_markup", "entries with raw markup or entities"),
            ("verdicts", "claim verdicts issued"),
            ("basis", "resolved with a recorded basis"), ("merged", "duplicate records merged"),
            ("flagged", "items flagged for a human"), ("artifacts", "files delivered"),
            ("checks", "automated checks run")]
    print("%-32s %10s %10s" % ("metric", "naive", "arm"))
    print("-" * 54)
    for key, label in keys:
        print("%-32s %10s %10s" % (label, naive.get(key, 0), arm.get(key, 0)))

    summary = {"naive": naive, "arm": arm,
               "inputs": {"manuscript_bytes": len(manuscript), "library_records": len(entries)}}
    citelib.write_json(os.path.join(args.work, "baseline.json"), summary)
    print("\nwrote %s" % os.path.join(args.work, "baseline.json"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
