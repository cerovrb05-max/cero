"""CERO: Carbon and Energy Routing Optimizer."""
import os

# Usage statistics of the libraries stay off: nothing about our runs leaves this computer.
os.environ.setdefault("MLFLOW_DISABLE_TELEMETRY", "true")
os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "true")
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")

__version__ = "0.1.0"
