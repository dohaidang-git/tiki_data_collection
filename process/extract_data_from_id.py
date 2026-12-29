"""Compatibility entry point for existing commands and services."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tiki_pipeline.bootstrap import extract_data_from_id as implementation

if __name__ == "__main__":
    implementation.cli()
sys.modules[__name__] = implementation
