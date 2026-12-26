"""Load the merged B service, or an isolated pinned archive on the C-only branch."""
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

REF = "bc4df7855a065da48bf75a7ea087c3993ac68ea7"


@contextmanager
def agent_type():
    if (Path(__file__).resolve().parents[1] / "memory" / "service.py").exists():
        from memory.service import AgentService
        yield AgentService
        return
    with TemporaryDirectory() as tmp:
        archive = str(Path(tmp) / "memory.zip")
        subprocess.run(["git", "archive", "--format=zip", "-o", archive, REF, "memory"],
                       cwd=Path(__file__).resolve().parents[1], check=True)
        # Avoid shadowing the C branch's existing memory.visits package.
        with ZipFile(archive, "a") as bundle:
            for name in bundle.namelist():
                if name.startswith("memory/") and name.endswith(".py"):
                    bundle.writestr("_reviewed_b/" + name[7:], bundle.read(name))
        sys.path.insert(0, archive)
        try:
            from _reviewed_b.service import AgentService
            yield AgentService
        finally:
            sys.path.remove(archive)
