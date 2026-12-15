"""Load an interface exactly as main.rs does: settings.py followed by the script."""
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BINARY = ROOT / "target/release/rudra-rs"


def load_interface(name, *argv):
    sys.argv = [name, *map(str, argv)]
    module = types.ModuleType(name)
    source = "\n".join((ROOT / "src" / file).read_text(encoding="utf-8") for file in ("settings.py", f"{name}.py"))
    exec(compile(source, f"{name}.py", "exec"), module.__dict__)
    return module
