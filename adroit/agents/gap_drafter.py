"""G11's gap drafting: where the core lacks a piece, an agent drafts the module and its tests, and the draft stays
in quarantine until a person reviews it (paid; opt-in).

**The quarantine.** A draft is written to ``drafts/quarantine/<name>/`` (git-ignored, outside the ``adroit``
package): the module, its tests, and ``DRAFT.md`` with its provenance (the agent, the date, the gap) and the words
"provisional: not reviewed". Nothing in ``adroit`` imports from ``drafts``, which a test checks over the whole
package. A person may run a draft's own tests (``review``), in a separate process with the draft's folder on its
path. A draft reaches a verdict only by being reviewed and moved into the package by a person, with its tests.

So every number a draft computes is provisional, and every verdict that would depend on it stays undecided with
the gap named, as before the draft.
"""

from __future__ import annotations

import datetime as dt
import re
import subprocess
import sys
from pathlib import Path

from pydantic import Field

from adroit.core.config import child_environment
from adroit.agents.llm import StructuredLLM
from adroit.core.config import PROJECT_ROOT
from adroit.core.state import StrictModel

DEFAULT_MODEL = "claude-opus-5-5"
QUARANTINE = PROJECT_ROOT / "drafts" / "quarantine"
# A physics module and its tests come after a long reasoning: at 16,000 output tokens Opus 5.5 spent them all on
# reasoning and returned nothing (2026-10-15). A draft asks for 32,000; its client needs a request timeout of
# about ten minutes (``LLMClient(timeout_s=…)``).
DRAFT_TOKENS = 32_000

SYSTEM = """You draft one missing physics module for ADROIT, a Python 3.12 dark matter code, and its pytest tests.
The draft will be quarantined and reviewed by a physicist before any use. Return JSON for the Draft schema:
- name: a short snake_case module name;
- purpose: one paragraph, what the module computes and in which approximation;
- module_code: the module, self-contained (numpy and scipy only; no import from adroit), with Google-style
  docstrings citing the equations it implements (paper, arXiv number, equation);
- test_code: pytest tests of the module against limits and published numbers you can cite (import the module by
  its name);
- references: the papers, as "First author et al., arXiv:XXXX.XXXXX, eq. (N)";
- open_questions: what a reviewer must check (conventions, normalisations, ranges of validity).
Do not invent published numbers: a test against a published value quotes where it is printed. Return only the
JSON object."""


class Draft(StrictModel):
    """A drafted module (module docstring)."""
    name: str
    purpose: str
    module_code: str
    test_code: str
    references: list[str] = Field(default_factory=list)
    open_questions: list[str] = Field(default_factory=list)


def slug(name: str) -> str:
    """A safe folder and module name."""
    out = re.sub(r"[^a-z0-9_]", "_", name.lower()).strip("_")
    return out or "draft"


def write(draft: Draft, gap: str, model: str, root: Path = QUARANTINE) -> Path:
    """The draft's quarantine folder: the module, its tests, and DRAFT.md (module docstring), published as one
    generation. The three are written into a new folder that this call makes inside ``root``, then that folder takes
    the draft's name by a rename; a draft of the same name before it is kept beside it, renamed
    ``<name>.replaced-<UTC time>``, never mixed with it nor deleted (AW-03: two writers, or one interrupted, had left
    one draft's code beside another's tests and provenance). The draft's name inside ``root`` is never written
    through: a link there is refused (AW-01: a linked folder had sent the draft outside the quarantine). ``root``
    itself is the caller's choice, a link or not. Two writers in one ``root`` at once: the second is refused.

    Every file is made through handles, never by a path that could be swapped (AWR-01: the staging folder replaced by
    a link had sent the three files outside the root): the staging folder is made and opened inside the root's handle,
    without following a link, and the files are made inside the staging folder's own handle, so they land in it
    whatever its name points to by then. Before and after its publication, the name it takes must be that same folder;
    otherwise the draft is refused, never returned."""
    import os
    import secrets
    import stat
    import uuid
    from adroit.core.checkpoint import run_lock
    name = slug(draft.name)
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    root = root.resolve()
    final = root / name
    generation = uuid.uuid4().hex
    notes = [f"# {name} — provisional: not reviewed", "", f"Drafted by {model} on {dt.date.today().isoformat()} "
             "(ADROIT G11, gap drafting). Quarantined: nothing in `adroit` imports it, and no verdict depends on it.",
             "", f"Generation {generation}: this module, its tests and these notes were written together.",
             "", f"**The gap.** {gap}", "", f"**Purpose.** {draft.purpose}", "", "**References.**",
             *[f"- {r}" for r in draft.references], "", "**For the reviewer.**",
             *[f"- {q}" for q in draft.open_questions]]
    files = {f"{name}.py": draft.module_code, f"test_{name}.py": draft.test_code, "DRAFT.md": "\n".join(notes) + "\n"}
    nofollow = os.O_NOFOLLOW | os.O_DIRECTORY | os.O_RDONLY

    def entry(label: str, at: int):
        try:
            return os.stat(label, dir_fd=at, follow_symlinks=False)
        except FileNotFoundError:
            return None

    with run_lock(root):
        here = os.open(root, os.O_RDONLY | os.O_DIRECTORY)                   # the root as chosen, held
        try:
            found = entry(name, here)
            if found is not None and not stat.S_ISDIR(found.st_mode):
                raise ValueError(f"{final} is a link or not a folder: a draft is never written through it (it would "
                                 "leave the quarantine); remove it, then draft again")
            staging = f".{name}.{secrets.token_hex(8)}.writing"
            os.mkdir(staging, 0o700, dir_fd=here)
            try:
                folder = os.open(staging, nofollow, dir_fd=here)             # the folder just made, never a link
            except OSError:
                raise ValueError(f"the staging folder {root / staging} was replaced as it was made: the draft is not "
                                 "written") from None
            mine = os.fstat(folder)
            published = False

            def ours(label: str) -> bool:
                """Whether ``label`` in the root is this draft's own folder, the entry itself (never followed)."""
                now = entry(label, here)
                return now is not None and (now.st_dev, now.st_ino) == (mine.st_dev, mine.st_ino)
            try:
                for label, text in files.items():                          # inside the folder's own handle
                    handle = os.open(label, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600,
                                     dir_fd=folder)
                    with os.fdopen(handle, "w") as stream:
                        stream.write(text)

                if not ours(staging):
                    raise ValueError(f"the staging folder {root / staging} was replaced while the draft was written: "
                                     "it is not published")
                aside = None
                if entry(name, here) is not None:
                    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
                    aside = f"{name}.replaced-{stamp}"
                    os.rename(name, aside, src_dir_fd=here, dst_dir_fd=here)
                try:
                    os.rename(staging, name, src_dir_fd=here, dst_dir_fd=here)
                except OSError:
                    if aside is not None:
                        os.rename(aside, name, src_dir_fd=here, dst_dir_fd=here)   # the previous generation back
                    raise
                if not ours(name):                                          # a swap between the check and the rename
                    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
                    os.rename(name, f"{name}.not-written-here-{stamp}", src_dir_fd=here, dst_dir_fd=here)  # the entry
                    if aside is not None:                                   # itself, never followed; the previous back
                        os.rename(aside, name, src_dir_fd=here, dst_dir_fd=here)
                    raise ValueError(f"{final} was replaced as the draft was published: what took its place is set "
                                     f"aside as {name}.not-written-here-{stamp}, never returned"
                                     + ("; the previous generation is back" if aside else ""))
                published = True
            finally:
                if not published:
                    for label in files:
                        try:
                            os.unlink(label, dir_fd=folder)
                        except OSError:
                            pass
                    if ours(staging):                                       # our own folder only
                        try:
                            os.rmdir(staging, dir_fd=here)
                        except OSError:
                            pass
                os.close(folder)
        finally:
            os.close(here)
    return final


def review(folder: Path, timeout: int = 600) -> tuple[bool, str]:
    """Run a draft's own tests in a separate process, the draft's folder on its path only (for a person)."""
    done = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", str(folder)],
                          cwd=folder, capture_output=True, text=True, timeout=timeout, env=child_environment())
    return done.returncode == 0, (done.stdout + done.stderr)[-3000:]


class GapDrafter:
    """A named gap → a quarantined draft (module docstring)."""

    def __init__(self, llm: StructuredLLM, model: str = DEFAULT_MODEL) -> None:
        self.llm, self.model = llm, model

    def run(self, gap: str, context: str = "", root: Path = QUARANTINE, run_id: str | None = None) -> Path:
        message = [{"role": "user", "content": f"The gap:\n{gap}\n\nContext from ADROIT:\n{context}"}]
        draft = self.llm.complete_structured(SYSTEM, message, Draft, model=self.model, run_id=run_id,
                                             actor="gap_drafter", max_tokens=DRAFT_TOKENS)
        return write(draft, gap, self.model, root)
