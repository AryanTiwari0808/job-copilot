"""AI Job Copilot."""

import os

# CrewAI reads these when it is imported, so they are set before anything else.
os.environ.setdefault("CREWAI_DISABLE_TELEMETRY", "true")
os.environ.setdefault("CREWAI_TRACING_ENABLED", "false")

__version__ = "0.1.0"
