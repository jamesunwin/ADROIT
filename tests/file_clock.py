"""The file clock's tick, for tests that rewrite a file in place and expect the write to be seen.

A file is known as one version by its stat (``core.file_reads.identity``: inode, size, modification and change times).
macOS stamps files to the nanosecond; Linux stamps them from a coarse clock that moves once a jiffy (4 ms at 250 Hz,
before the multigrain timestamps of Linux 6.13), so a file rewritten with as many bytes within the tick of its last
write keeps every field of its stat. A test that rewrites a file just written waits for the next tick first, as any
real rewrite, milliseconds or more after the read it would invalidate, has.
"""
from __future__ import annotations

import os
import time
from pathlib import Path


def next_tick(path: Path) -> None:
    """Return once the file clock of ``path``'s folder has moved past the present (at most a second)."""
    probe = Path(path).parent / f".tick-{os.getpid()}"
    probe.write_bytes(b"")
    try:
        start, deadline = probe.stat().st_ctime_ns, time.monotonic() + 1.0
        while time.monotonic() < deadline:
            time.sleep(0.001)
            os.utime(probe)
            if probe.stat().st_ctime_ns != start:
                return
    finally:
        probe.unlink(missing_ok=True)
