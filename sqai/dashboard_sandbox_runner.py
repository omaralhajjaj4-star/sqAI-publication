"""Runs generated Plotly code in an isolated process.

Never imported — dashboard_agent launches it via subprocess so bad or
runaway chart code can't take down the graph. Called as:
    python dashboard_sandbox_runner.py <df_pickle> <code_file>
"""
import sys
import json
import builtins

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import plotly.io as pio

# Expose only the built-ins required by chart code.
_SAFE_NAMES = [
    "abs", "all", "any", "bool", "dict", "divmod", "enumerate", "float",
    "format", "frozenset", "int", "isinstance", "issubclass", "len",
    "list", "map", "max", "min", "range", "repr", "reversed", "round",
    "set", "slice", "sorted", "str", "sum", "tuple", "zip",
]
_SAFE_BUILTINS = {n: getattr(builtins, n) for n in _SAFE_NAMES if hasattr(builtins, n)}

# Allow only pandas and Plotly imports.
_real_import = builtins.__import__
_ALLOWED_IMPORTS = {"pandas", "plotly", "plotly.express", "plotly.graph_objects"}


def _safe_import(name, globals=None, locals=None, fromlist=(), level=0):
    if level != 0 or name not in _ALLOWED_IMPORTS:
        raise ImportError(f"import of '{name}' is not allowed in the chart sandbox")
    return _real_import(name, globals, locals, fromlist, level)


_SAFE_BUILTINS["__import__"] = _safe_import


def main():
    df = pd.read_pickle(sys.argv[1])
    with open(sys.argv[2]) as f:
        code = f.read()

    # Expose only approved names to generated code.
    ns = {"__builtins__": _SAFE_BUILTINS, "df": df, "pd": pd, "px": px, "go": go}
    exec(code, ns)

    # Convert generated figures to plain dictionaries.
    figures = []
    for name in ("fig1", "fig2", "fig3"):
        fig = ns.get(name)
        if fig is not None:
            figures.append(json.loads(pio.to_json(fig)))

    print(json.dumps(figures))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        # Return sandbox errors as JSON with a non-zero exit code.
        print(json.dumps({"error": f"{type(e).__name__}: {e}"}))
        sys.exit(1)
