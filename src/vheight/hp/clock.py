"""CPU budget of one query, on ``time.process_time``. No MuJoCo import."""

import math
import time


class Deadline(Exception):
    """The CPU budget is spent. Not a RuntimeError: the source planner swallows those."""


class Clock:
    def __init__(self, budget_s=math.inf):
        self.budget_s = math.inf if budget_s is None else float(budget_s)
        if not self.budget_s > 0:
            raise ValueError(f"Budget must be positive: {budget_s}")
        self.start = time.process_time()

    def spent(self):
        return time.process_time() - self.start

    def left(self):
        return self.budget_s - self.spent()

    def check(self):
        if self.left() <= 0:
            raise Deadline(f"{self.budget_s:g} CPU s spent")
