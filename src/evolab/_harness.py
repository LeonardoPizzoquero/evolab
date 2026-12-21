"""Subprocess entry point: load a problem's evaluator and print its result.

Usage: python -I _harness.py EVALUATOR CANDIDATE DATA_DIR SPLIT WORKDIR
Prints one line: EVOLAB_RESULT {json}
"""

import importlib.util
import json
import sys
import traceback


def main() -> None:
    evaluator_path, candidate, data_dir, split, workdir = sys.argv[1:6]
    spec = importlib.util.spec_from_file_location("evolab_evaluator", evaluator_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load evaluator {evaluator_path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    try:
        result = mod.evaluate(candidate, data_dir, split, workdir)
    except Exception:
        result = {"valid": False, "feedback": "evaluator raised:\n" + traceback.format_exc()[-1500:]}
    print("EVOLAB_RESULT " + json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
