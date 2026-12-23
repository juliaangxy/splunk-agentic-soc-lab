#!/usr/bin/env python3
"""Build the option-2 CloudFormation template from source: template.src.yaml with the two Lambdas inlined
(loader.py, and the /search handler = ../api/search_format.py + ../api/lambda_function.py, the same code the shared lab
API runs). Writes dist/soclab-kb-stack.yaml (never commit the built file; publish it as a release asset).

  python3 kb-stack/build.py"""
import ast, pathlib, re

HERE = pathlib.Path(__file__).resolve().parent
API = HERE.parent / "api"
LIMIT = 4096   # CloudFormation's ZipFile size limit


def strip_docstring(src):
    tree = ast.parse(src)
    if tree.body and isinstance(tree.body[0], ast.Expr) and isinstance(getattr(tree.body[0], "value", None), ast.Constant):
        lines = src.splitlines(True)
        return "".join(lines[tree.body[0].end_lineno:])
    return src


def compact(src):
    out = []
    for line in strip_docstring(src).splitlines():
        if line.strip().startswith("#") or not line.strip():
            continue
        out.append(line.rstrip())
    return "\n".join(out) + "\n"


search = compact((API / "search_format.py").read_text()) + compact(
    re.sub(r"^from search_format import search_response\n", "", (API / "lambda_function.py").read_text(), flags=re.M))
loader = compact((HERE / "loader.py").read_text())
for name, code in (("search", search), ("loader", loader)):
    assert len(code) <= LIMIT, "%s code is %d chars, over CloudFormation's %d" % (name, len(code), LIMIT)
indent = lambda code: "\n".join(("          " + l) if l else "" for l in code.splitlines())
tpl = (HERE / "template.src.yaml").read_text().replace("__LOADER_CODE__", indent(loader)).replace("__SEARCH_CODE__", indent(search))
out = HERE / "dist" / "soclab-kb-stack.yaml"
out.parent.mkdir(exist_ok=True)
out.write_text(tpl)
print("wrote", out, "| search code %d chars, loader code %d chars (limit %d)" % (len(search), len(loader), LIMIT))
