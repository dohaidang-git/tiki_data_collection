"""Compatibility entry point for existing commands and services."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tiki_pipeline.adapters.outbound import tiki_settings as implementation

sys.modules[__name__] = implementation
