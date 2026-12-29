"""Synthetic edge crossings. No photos, network, archive or configuration."""

from collections import Counter

from .direction_review import crossing, point, sample, verdict


def cases():
    enter = (.83, .53, .18)
    leave = enter[::-1]
    # None represents a missing, unusable or low contrast photo.
    return (
        ("ordered", enter, leave, "left", "both"),
        ("mirrored", leave, enter, "right", "both"),
        ("reverse order", leave, enter, "left", "conflict"),
        ("same direction", enter, enter, "left", "conflict"),
        ("wait at edge", (.15,)*5, (.16,)*7, "left", "unclear"),
        ("middle only", (.47, .57), (.45, .44), "left", "unclear"),
        ("repeated frame", (.76,)*4, (.72,)*3, "left", "unclear"),
        ("no contrast", (None,)*3, (None,)*3, "left", "unclear"),
        ("return missing", enter, (), "left", "toward"),
        ("approach missing", (), leave, "left", "return"),
        ("incomplete return", enter, (.16, .35, .49), "left", "toward"),
        ("turns back", enter+leave, leave, "left", "conflict"),
        ("turns on return", enter, leave+enter, "left", "conflict"),
        ("bounded long sequence", (.9,)*40+(.2,)*30, leave, "left", "both"),
        ("two people indistinguishable", enter, leave, "left", "both"),
    )


def classify(xs):
    frames = [point(2000*i, .75, (x-.08, .1, x+.08, .9)) if x else None
              for i, x in enumerate(xs)]
    return crossing(sample(frames))


def run():
    counts = Counter()
    for name, a, b, side, expected in cases():
        result = verdict(classify(a), classify(b), side)
        if result != expected:
            raise ValueError(name, result, expected)
        counts[result] += 1
    return dict(counts)


if __name__ == "__main__":
    print(run())
