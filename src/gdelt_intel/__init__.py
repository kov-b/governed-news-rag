"""Real-Time GDELT Event Intelligence & Governed Agentic RAG Platform."""

import os

# ONNX Runtime, which runs the search models, reports its use to its maker unless told not to. An
# app that handles confidential questions calls nobody it doesn't need.
os.environ.setdefault("ORT_DISABLE_TELEMETRY", "1")

__version__ = "0.0.1"
