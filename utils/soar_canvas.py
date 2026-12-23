"""The SOAR visual-editor canvas for a generated playbook, built from the playbook's own Python.

Every `@phantom.playbook_block()` function becomes one block: on_start / on_finish are the start and end blocks, a
function that calls phantom.act(...) is an action block, anything else a code block. Each block carries its exact
source as `customCode`, so saving from the visual editor keeps the code instead of regenerating it from the block
settings; code above the first block goes in `globalCustomCode`. Edges follow the real calls between blocks
(`name(...)` or `callback=name`), laid out top to bottom in run order.

A trimmed copy of the canvas builder the lab's playbooks were first generated with: only what
soar/build_shadow_ai_playbook.py uses (no child-playbook or custom-function blocks). The output is unchanged.
"""

import ast
import re

HTTP_APP_ID = "290b7499-0374-4930-9cdc-5e9b05d65827"   # SOAR's HTTP connector
DECORATOR = "@phantom.playbook_block()\n"
LOOP = {"enabled": False, "exitAfterUnit": "m", "exitAfterValue": 10, "exitConditionEnabled": False,
        "exitLoopAfter": 2, "pauseUnit": "m", "pauseValue": 2}
X_LEFT, X_GAP, Y_GAP = 200, 380, 150


def node(nid, ntype, data, x, y, **extra):
    """One canvas block in SOAR's export format (schema 5.0.20)."""
    d = {"data": dict(data, id=nid, type=ntype), "errors": {}, "id": nid, "type": ntype, "warnings": {}, "x": x, "y": y}
    d.update(extra)
    return d


def split_blocks(py):
    """Return (preamble, [(name, source_without_decorator), ...]) and check they rebuild `py` exactly."""
    starts = [m.start() for m in re.finditer(r"^@phantom\.playbook_block\(\)\ndef \w+\(", py, re.M)]
    if not starts:
        raise ValueError("no @phantom.playbook_block() functions found")
    preamble, blocks = py[:starts[0]], []
    for i, pos in enumerate(starts):
        src = py[pos + len(DECORATOR):starts[i + 1] if i + 1 < len(starts) else len(py)]
        name = re.match(r"def (\w+)\(", src).group(1)
        stray = [l for l in src.rstrip("\n").split("\n")[1:] if l and not l[0].isspace() and not l.startswith(")")]
        if stray:
            raise ValueError("module-level code inside block %s would be lost on the canvas: %r" % (name, stray[0]))
        blocks.append((name, src))
    if preamble + "".join(DECORATOR + src for _, src in blocks) != py:
        raise ValueError("splitting the playbook into blocks does not round-trip")
    return preamble, blocks


def global_code(preamble):
    """The preamble without its leading module docstring: imports, settings and helpers."""
    m = re.match(r'\s*""".*?"""\s*\n', preamble, re.S)
    return (preamble[m.end():] if m else preamble).strip("\n") + "\n"


def _resolve(preamble, expr):
    """A string literal, or the value of a module-level NAME = "..." constant."""
    expr = expr.strip()
    if expr[:1] in "\"'":
        return expr.strip("\"'")
    m = re.search(r'^%s = "([^"]*)"' % re.escape(expr), preamble, re.M)
    return m.group(1) if m else None


def classify(preamble, name, src):
    """Return (kind, info) for one block: start / end / action / code."""
    if name in ("on_start", "on_finish"):
        return ("start" if name == "on_start" else "end"), {}
    m = re.search(r'phantom\.act\(\s*"([^"]+)"(.*?)\)\n', src, re.S)
    if not m:
        return "code", {}
    act_name = re.search(r'name="(\w+)"', m.group(2))
    assets = re.search(r"assets=\[([^\]]+)\]", m.group(2))
    location = re.search(r'"location":\s*"([^"]+)"', src)
    return "action", {"action": m.group(1), "label": act_name.group(1) if act_name else name,
                      "asset": _resolve(preamble, assets.group(1)) if assets else None,
                      "location": location.group(1) if location else None}


def calls(src, name, names):
    """Blocks this block calls directly or names as its callback, in the order they appear in the code."""
    found = []
    for n in ast.walk(ast.parse(src)):
        if isinstance(n, ast.Call):
            targets = [n.func.id] if isinstance(n.func, ast.Name) else []
            targets += [kw.value.id for kw in n.keywords if kw.arg == "callback" and isinstance(kw.value, ast.Name)]
            found += [(n.lineno, t) for t in targets if t in names and t != name]
    out = []
    for _, t in sorted(found):
        if t not in out:
            out.append(t)
    return out


def build_canvas(py, notes=None, action_overrides=None, default_asset=None):
    """(nodes, edges, globalCustomCode) for the canvas. notes: {block: note}; action_overrides: {block: extra action
    data, "type" replacing the block type}; default_asset: shown on an action whose asset is chosen at run time."""
    notes, action_overrides = notes or {}, action_overrides or {}
    preamble, blocks = split_blocks(py)
    names = [n for n, _ in blocks]
    index = {n: i for i, n in enumerate(names)}

    forward, back = {}, {}
    for name, src in blocks:
        targets = calls(src, name, names)
        forward[name] = [t for t in targets if index[t] > index[name]]
        back[name] = [t for t in targets if index[t] < index[name]]
    if "on_finish" in index:   # SOAR runs on_finish when the run ends: draw it after the blocks that end a chain
        for name in names:
            if name not in ("on_start", "on_finish") and not forward[name] and not back[name]:
                forward[name].append("on_finish")

    # Layout: one row below the lowest caller; the longest chain in column 0, branches to its right.
    parents = {n: [p for p in names if n in forward[p]] for n in names}
    level = {}
    for n in names:
        lv = [level[p] + 1 for p in parents[n] if p in level]
        level[n] = max(lv) if lv else (level[names[index[n] - 1]] + 1 if index[n] else 0)
    remaining = {}
    for n in reversed(names):
        remaining[n] = 1 + max([remaining[c] for c in forward[n]] or [0])
    main, cur = [], names[0]
    while cur is not None:
        main.append(cur)
        nxt = sorted(forward[cur], key=lambda c: (-remaining[c], index[c]))
        cur = nxt[0] if nxt else None
    column = {n: 0 for n in main}
    taken = {(level[n], 0) for n in main}
    for n in names:
        if n in column:
            continue
        col = max([column.get(p, 0) for p in parents[n]] or [0]) + 1
        while (level[n], col) in taken:
            col += 1
        column[n] = col
        taken.add((level[n], col))

    nodes, function_id = {}, 0
    for name, src in blocks:
        nid = str(index[name])
        kind, info = classify(preamble, name, src)
        note = notes.get(name, "")
        if back[name]:
            note += " Also calls %s again in code (a loop the canvas can't draw)." % ", ".join(back[name])
        note = note.strip()
        if kind == "action" and info.get("label") and info["label"] != name:
            note = ("Runs the %s action. " % info["label"] + note).strip()
        if kind in ("start", "end"):
            data = {"advanced": {"join": []}, "functionName": name}
        else:
            function_id += 1
            # SOAR derives a block's function name from its display name, so the label is the name with spaces.
            data = {"advanced": {"customName": name.replace("_", " "), "customNameId": 0, "description": note,
                                 "join": [], "note": note},
                    "functionId": function_id, "functionName": name}
            if kind == "action":
                data.update({"action": info["action"], "actionType": "generic", "connector": "HTTP",
                             "connectorConfigs": [info["asset"] or default_asset],
                             "connectorId": HTTP_APP_ID, "connectorVersion": "v1", "loop": LOOP,
                             "parameters": {"location": info["location"] or "(built in code)",
                                            "verify_certificate": False},
                             "requiredParameters": [{"data_type": "string", "field": "location"}]})
                override = dict(action_overrides.get(name, {}))
                kind = override.pop("type", kind)   # e.g. "enterpriseSecurity" for a Mission Control action
                data.update(override)
            else:
                data.update({"inputParameters": [], "outputVariables": []})
        data.update(id=nid, type=kind)
        nodes[nid] = {"customCode": src, "data": data, "errors": {}, "id": nid, "type": kind, "warnings": {},
                      "x": X_LEFT + column[name] * X_GAP, "y": level[name] * Y_GAP}

    edges = [{"id": "port_%s_to_port_%s" % (index[n], index[t]), "sourceNode": str(index[n]),
              "sourcePort": "%d_out" % index[n], "targetNode": str(index[t]), "targetPort": "%d_in" % index[t]}
             for n in names for t in forward[n]]
    return nodes, edges, global_code(preamble)


def build_canvas_from_legacy(py, legacy_nodes, default_asset=None):
    """Canvas from the full Python, taking each block's description and, for action blocks, the action settings
    (connector, asset, parameters) from hand-written blocks."""
    notes, overrides = {}, {}
    for n in legacy_nodes.values():
        d = n["data"]
        fn = d.get("functionName")
        desc = (d.get("advanced") or {}).get("description")
        if fn and desc:
            notes[fn] = desc
        if n["type"] not in ("start", "end", "code", "utility"):
            keep = {k: v for k, v in d.items() if k not in ("advanced", "functionId", "functionName", "id", "type")}
            keep["type"] = n["type"]
            overrides[fn] = keep
    return build_canvas(py, notes=notes, action_overrides=overrides, default_asset=default_asset)
