"""Evidence accounting and static counterfactuals for Rust record selection."""
from collections import Counter, defaultdict, deque

ROOT = "treedb.dev/readonly"
# Features rejected by the record emitter. Do not treat ordinary pointer
# receivers, byte parameters, constants or every imported symbol as blockers.
RULES = {
    "generics": "generics", "variadic": "variadic", "named results": "named results",
    "general tuple": "general tuples", "standalone error": "error representation",
    "division": "division", "unsafe pointer": "boundary: unsafe",
    "slice forwarding": "slice forwarding", "loop": "loops", "switch": "switch",
    "if initializer": "if initializers", "else": "else branches",
    "parallel assignment": "parallel assignment", "closure": "closures",
    "type assertion": "type assertions", "defer": "defer", "goroutine": "goroutines",
    "cross-package call": "cross-package calls",
    "dynamic-call": "boundary: dynamic dispatch", "bodyless": "boundary: no body",
    "foreign named type": "foreign named types",
    "embedded field": "embedded fields",
}
for kind in ("slice", "pointer", "array", "interface", "callback", "map", "channel", "noninteger scalar"):
    for where in ("field", "parameter", "result"):
        RULES[f"{kind} {where}"] = f"{kind} {where}s"


def diagnostic(msg):
    """Classify only what the actual first diagnostic establishes."""
    if "unsupported record type treedb.dev/" in msg and "[" in msg:
        return "generics"
    if "unsupported record signature func[" in msg:
        return "generics"
    if "unsupported record builtin " in msg:
        return "builtin " + msg.split("unsupported record builtin ")[1].split()[0]
    if "unsupported record signature func(" in msg:
        if "..." in msg:
            return "variadic"
        return "general tuples"
    if "unsupported external record call" in msg:
        return ("cross-package calls" if "call treedb.dev/" in msg
                else "boundary: dependency call")
    for needle, label in (
            ("unsupported record value type []", "slice representation"),
            ("unsupported record value type [", "array representation"),
            ("unsupported record value type *", "pointer representation"),
            ("unsupported record value type func(", "callback representation"),
            ("unsupported record value type string", "noninteger scalar representation"),
            ("unsupported record type error", "error representation"),
            ("unsupported record type ", "foreign named types"),
            ("passing byte buffers", "slice forwarding"),
            ("unsupported external or bodyless", "boundary: no body"),
            ("unsupported record statement *ast.ForStmt", "loops"),
            ("unsupported record binary operator /", "division"),
            ("record writes require", "mutable receivers")):
        if needle in msg:
            return label
    return "unclassified"


def walk(start, edges):
    found = set()
    todo = deque(start)
    while todo:
        key = todo.popleft()
        if key not in found:
            found.add(key)
            todo.extend(edges[key])
    return found


def stages(trials):
    if not trials:
        return "unprobed", "unprobed"
    emitted = [t for t in trials if t["emit"]["status"] == "passed"]
    if not emitted:
        return "failed", "unprobed"
    return "passed", "passed" if any(t["compile"]["status"] == "passed" for t in emitted) else "failed"


def report(graph, attempts, verified):
    functions = graph["Functions"]
    engine = {k: f for k, f in functions.items() if graph["Packages"][f["Package"]]["Group"] == "engine"}
    exports = {k for k, f in engine.items() if f["Export"]}
    if set(attempts) != exports or not set(verified) <= exports:
        raise ValueError("probe set does not match engine exports")
    roots = sorted(k for k in exports if engine[k]["Package"] == ROOT)
    edges = {k: [c for c in f["Calls"] if c in engine] for k, f in engine.items()}
    reachable = walk(roots, edges)
    direct, first, rows = {}, {}, {}
    for key, f in engine.items():
        trials = attempts.get(key, [])
        emit, compiled = stages(trials)
        if key in verified and compiled != "passed":
            raise ValueError("differential evidence without compiled root")
        rows[key] = dict(emit=emit, compile=compiled, reachable=key in reachable,
                         differential="passed" if key in verified else "unprobed")
        if compiled == "passed":
            direct[key] = set()
            continue
        flags = f["Features"]
        needs = {RULES[x] for x in flags if x in RULES}
        needs.update(x for x in flags if x.startswith("builtin ") and x not in ("builtin len", "builtin panic"))
        if any(c not in engine for c in f["Calls"]):
            needs.add("boundary: dependency call")
        if "external-call" in flags:
            needs.add("boundary: unsafe")
        if trials:
            if emit == "passed":
                needs.add("boundary: rustc failure")
            else:
                label = diagnostic(trials[0]["emit"]["error"])
                first[key] = label
                # A diagnostic may point into an embedded type or a helper.
                # Avoid double counting broad type errors and precise field sites.
                prefix = label.removesuffix(" representation")
                if label == "unclassified":
                    needs.add("boundary: unclassified diagnostic")
                elif not any(n in {prefix + " " + t for t in ("fields", "parameters", "results")}
                             for n in needs):
                    needs.add(label)
        direct[key] = needs

    # A compiled selection already includes its transitive helpers. Walk only
    # through unresolved selections. DFS/BFS with visited IDs handles cycles.
    unresolved = {k: [] if rows[k]["compile"] == "passed" else v for k, v in edges.items()}
    counts = defaultdict(Counter)
    bundles = Counter()
    for key in sorted(engine):
        chain = walk([key], unresolved)
        gaps = sorted(set().union(*(direct[c] for c in chain)))
        rows[key].update(direct=sorted(direct[key]), blockers=gaps)
        for name in direct[key]:
            counts[name]["direct"] += 1
            if key in reachable:
                counts[name]["reachable_direct"] += 1
        for name in gaps:
            counts[name]["chains"] += 1
            if key in reachable:
                counts[name]["reachable_chains"] += 1
            if key in roots:
                counts[name]["api"] += 1
            if len(gaps) == 1:
                counts[name]["sole"] += 1
                if key in exports:
                    counts[name]["sole_export"] += 1
                if key in reachable:
                    counts[name]["sole_reachable"] += 1
        if len(gaps) > 1:
            bundles[tuple(gaps)] += 1
    for label in first.values():
        counts[label]["diagnostic"] += 1
    return dict(rows=rows, roots=roots, impact=dict(counts),
                compounds=[(list(group), n) for group, n in bundles.most_common()])
