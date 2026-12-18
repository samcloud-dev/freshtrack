import sys
from pathlib import Path

# Let tests import checker.py from the expiry-checker/ folder.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest


class FakeApi:
    """Stands in for the real api: writes down what the checker asks for."""

    def __init__(self):
        self.asked_for = []  # every 'today' date the checker sent
        self.due = []  # items to hand back (empty for now)

    def due_items(self, today):
        self.asked_for.append(today)
        return self.due


@pytest.fixture
def fake_api():
    return FakeApi()
