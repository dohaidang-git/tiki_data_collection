"""Local dashboard entry point used by systemd."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tiki_pipeline.adapters.inbound import dashboard

if __name__ == "__main__":
    dashboard.serve()
else:
    sys.modules[__name__] = dashboard
