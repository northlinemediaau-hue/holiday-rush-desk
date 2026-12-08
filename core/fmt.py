"""One rounding rule for every percentage we show: one decimal, halves go up.
The page does the same sum in JavaScript (Math.round(part / whole * 1000) / 10), so server text and page figure agree.
Python's own round() goes to the even digit on ties and must not be used for a shown percentage."""
import math


def pct_of(part, whole):
    """part as a percentage of whole, one decimal, half up. None when whole is 0."""
    if not whole:
        return None
    return math.floor(part / whole * 1000 + 0.5) / 10


def pct_text(p):
    """A percentage as text with exactly one decimal, for example 67.0 or 56.5 (no percent sign)."""
    return "%.1f" % (math.floor(float(p) * 10 + 0.5) / 10)


def half_up(x):
    """Whole number, halves go up (the same as JavaScript Math.round for positive numbers)."""
    return int(math.floor(float(x) + 0.5))
