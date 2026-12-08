# Runs the generated Plotly code in its own process, never imported.
# dashboard_agent starts it as:
#     python dashboard_sandbox_runner.py <df_pickle> <code_file>

import builtins
import json
import sys

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import plotly.io as pio

# Chart code only gets these built-ins, nothing that opens files or runs code.
safe_names = [
    "abs", "all", "any", "bool", "dict", "divmod", "enumerate", "float",
    "format", "frozenset", "int", "isinstance", "issubclass", "len",
    "list", "map", "max", "min", "range", "repr", "reversed", "round",
    "set", "slice", "sorted", "str", "sum", "tuple", "zip",
]
safe_builtins = {n: getattr(builtins, n) for n in safe_names
                 if hasattr(builtins, n)}

# Chart code may only import pandas and Plotly.
real_import = builtins.__import__
allowed_imports = {"pandas", "plotly", "plotly.express",
                   "plotly.graph_objects"}


def safe_import(name, globals=None, locals=None, fromlist=(), level=0):
    """Stand-in for import that refuses anything not on the list."""
    if level != 0 or name not in allowed_imports:
        raise ImportError(f"import of '{name}' is not allowed in the "
                          "chart sandbox")
    return real_import(name, globals, locals, fromlist, level)


safe_builtins["__import__"] = safe_import


def main():
    """Run the chart code and print its figures as JSON."""
    df = pd.read_pickle(sys.argv[1])
    with open(sys.argv[2]) as f:
        code = f.read()

    namespace = {"__builtins__": safe_builtins, "df": df, "pd": pd,
                 "px": px, "go": go}
    exec(code, namespace)

    # Turn each figure into a plain dict so it can go back as JSON.
    figures = [json.loads(pio.to_json(namespace[name]))
               for name in ("fig1", "fig2", "fig3") if name in namespace]
    print(json.dumps(figures))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        # Errors go back as JSON too, with a non-zero exit code.
        print(json.dumps({"error": f"{type(e).__name__}: {e}"}))
        sys.exit(1)
