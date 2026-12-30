#!/usr/bin/env python3
"""Deterministic check for research-lane memos (Phase 1 gate, AC1).

Usage: python3 scripts/check_research_lanes.py --dir docs/research/lanes --expect 10
Exits 0 only if every expected memo exists, is <= 400 lines, has the required sections,
>= 5 sources each carrying a URL and a retrieval date, and >= 3 hypotheses.
"""
import argparse, glob, os, re, sys

SECTIONS = ["Sources", "Findings", "Formulas", "Hypotheses", "Implementation notes", "Risks and open questions"]
DATE_RE = re.compile(r"(2026-12-27|2026-12|\bdate\b|retrieved|accessed)", re.I)
URL_RE = re.compile(r"https?://")


def check(path):
    problems = []
    text = open(path, encoding="utf-8").read()
    lines = text.splitlines()
    if len(lines) > 400:
        problems.append(f"too long: {len(lines)} lines (>400)")
    for sec in SECTIONS:
        if not re.search(rf"^#{{1,4}}\s*.*{re.escape(sec)}", text, re.M | re.I):
            problems.append(f"missing section: {sec}")
    m = re.search(r"^#{1,4}\s*(?:\d+[.)]\s*)?Sources.*?$", text, re.M | re.I)
    sources_block = ""
    if m:
        rest = text[m.end():]
        nxt = re.search(r"^#{1,4}\s", rest, re.M)
        sources_block = rest[: nxt.start()] if nxt else rest
    src_items = re.findall(r"^\s*(?:[-*+]|\d+[.)])\s+(.+)$", sources_block, re.M)
    good = [s for s in src_items if URL_RE.search(s) and DATE_RE.search(s)]
    all_urls = len(URL_RE.findall(sources_block))
    if len(good) < 5:
        # fallback: some memos put sources in tables or plain lines; count URL-bearing lines with a date
        url_lines = [ln for ln in sources_block.splitlines() if URL_RE.search(ln) and DATE_RE.search(ln)]
        if len(url_lines) >= 5:
            good = url_lines
        else:
            problems.append(f"only {len(good)} source items with URL+date (need >=5); urls={all_urls}, items={len(src_items)}")
    mb = re.search(r"^#{1,4}\s*(?:\d+[.)]\s*)?Hypotheses.*?$", text, re.M | re.I)
    hyps = 0
    if mb:
        rest = text[mb.end():]
        nxt = re.search(r"^#{1,4}\s", rest, re.M)
        block = rest[: nxt.start()] if nxt else rest
        # hypothesis items: bullets/numbered whose text is bold-ish or starts with H<digit> or has 'statement'/'metric'
        after = text[mb.start():]
        h_heads = re.findall(r"^#{2,4}\s*\**H\d+\b", after, re.M)
        stmts = re.findall(r"(?:^|\n)\s*(?:\d+[.)]|[-*+])\s+[^\n]*?Statement\s*[:*]", after, re.I)
        hyps = max(len(h_heads), len(stmts))
    if hyps < 3:
        problems.append(f"hypotheses with required fields: {hyps} (need >=3)")
    return problems, len(lines), len(good), len(src_items), hyps


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="docs/research/lanes")
    ap.add_argument("--expect", type=int, default=10)
    a = ap.parse_args()
    files = sorted(glob.glob(os.path.join(a.dir, "L*.md")))
    ok = True
    if len(files) != a.expect:
        print(f"FAIL count: {len(files)} memos, expected {a.expect}")
        ok = False
    for f in files:
        probs, n, good, tot, hyps = check(f)
        status = "OK " if not probs else "BAD"
        print(f"{status} {os.path.basename(f)} lines={n} sources_ok={good}/{tot} hypotheses={hyps}")
        for p in probs:
            print("      -", p)
            ok = False
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
