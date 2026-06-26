
from __future__ import annotations
from datetime import datetime

class LatencyTracker:
    def __init__(self):
        self.start=None
        self.first=None

    def mark_start(self):
        self.start=datetime.utcnow()

    def mark_signal(self):
        self.first=datetime.utcnow()

    def summary(self):
        if not self.start or not self.first:
            return None
        return (self.first-self.start).total_seconds()
