"""Produce an offline dashboard and a compact, diffable summary."""
from collections import Counter
import json
from pathlib import Path


def render(out, graph, attempts, data):
    rows = data["rows"]
    scope = {k for k, r in rows.items() if r["reachable"]}
    groups = Counter(p["Group"] for p in graph["Packages"].values())
    totals = Counter(graph["Packages"][f["Package"]]["Group"] for f in graph["Functions"].values())
    summary = ["# Readonly · Rust library coverage", "",
               "TreeDB " + data["pins"]["tree-db/treedb"] + " · Goany " + data["pins"]["tree-db/goany"],
               "", data["go"] + " · " + data["rust"], "",
               "| Origin | Packages | Analyzed declarations |", "|---|---:|---:|"]
    for k in sorted(groups):
        summary.append(f"| {k} | {groups[k]} | {totals[k]} |")
    summary += ["", "| Scope | Analyzed | Probed | Emitted | Compiled | Differential |",
                "|---|---:|---:|---:|---:|---:|"]
    for title, keys in (("TreeDB", rows), ("Reachable TreeDB", scope), ("Readonly API", data["roots"])):
        values = [len(keys), sum(k in attempts for k in keys)]
        values.extend(sum(rows[k][stage] == "passed" for k in keys)
                      for stage in ("emit", "compile", "differential"))
        summary.append("| " + title + " | " + " | ".join(map(str, values)) + " |")
    summary += ["", "Only selectable TreeDB exports were probed individually. Unprobed helpers and dependencies have unknown outcomes. Reachability follows static calls within TreeDB from the public readonly roots.",
                "", "## Modeled impact", "",
                "Sole counts are potential gains if the sole modeled blocker disappeared. Chains include overlapping blockers. First counts are observed record-mode diagnostics, including errors in dependencies.",
                "", "| Gap | First | Direct | Chains | Sole | Sole exports | Sole reachable | API |",
                "|---|---:|---:|---:|---:|---:|---:|---:|"]
    impact = data["impact"]
    ranked = sorted(impact, key=lambda k: (k.startswith("boundary:"),
                    -impact[k].get("sole_reachable", 0), -impact[k].get("sole", 0),
                    -impact[k].get("reachable_chains", 0), k))
    columns = ("diagnostic", "direct", "chains", "sole", "sole_export", "sole_reachable", "api")
    for k in ranked:
        summary.append("| " + k + " | " + " | ".join(str(impact[k].get(c, 0)) for c in columns) + " |")
    (out / "summary.md").write_text("\n".join(summary) + "\n")
    payload = dict(groups=groups, totals=totals, ranked=ranked, attempts=attempts,
                   functions=graph["Functions"], packages=graph["Packages"], **data)
    template = Path(__file__).with_name("dashboard.html").read_text()
    serialized = json.dumps(payload, separators=(",", ":"), sort_keys=True).replace("<", "\\u003c")
    (out / "index.html").write_text(template.replace("__PAYLOAD__", serialized))
