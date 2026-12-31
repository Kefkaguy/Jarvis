"""How fast the engine answered last, by its own clock."""
import time


class Speeds:
    """The engine reports how fast it was after every answer. The last report is kept for the monitor."""
    def __init__(self):
        self.last = None

    def heard(self, timings):
        if not isinstance(timings, dict) or not timings.get("predicted_n"):
            return
        self.last = dict(rate=round(timings.get("predicted_per_second") or 0, 1), words=timings["predicted_n"],
                         first=round((timings.get("prompt_ms") or 0)), at=time.time())


speeds = Speeds()
