"""Read the packaged Markdown verbatim, including original line endings."""

from importlib.resources import files
from pathlib import Path

SECTIONS = ("fidelity_rules", "batch_gate_policy")


def read_spec(section: str) -> str:
    if section not in SECTIONS:
        raise ValueError("Unknown section")
    name = section + ".md"
    source = files(__package__).joinpath("spec", name)
    if not source.is_file():  # Editable checkout without wheel data
        source = Path(__file__).resolve().parents[2] / "spec" / name
    return source.read_bytes().decode("utf-8")
