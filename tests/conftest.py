import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from recon import engine, load, synth  # noqa: E402


@pytest.fixture(scope="session")
def settings():
    return load.read_settings(ROOT / "settings.toml")


@pytest.fixture
def migrate(tmp_path, settings):
    """Plant mistakes, optionally tamper with the files, reconcile."""
    def go(breaks=None, tamper=None, rules=None, seed=2027, **size):
        files, truth = synth.build(seed=seed, breaks=breaks, **size)
        if tamper:
            tamper(files)
        legacy, target = synth.write(tmp_path, files, truth)
        return engine.reconcile(load.open_run(legacy, target, settings), "test", settings, rules), truth
    return go
