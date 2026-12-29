"""Run the V1 partition with persistent handoff and checkpoint resume."""
from extract_split import run_split

if __name__ == "__main__":
    raise SystemExit(run_split("v1", __doc__))
