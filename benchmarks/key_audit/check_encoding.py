"""Keep zero, missing answers and ambiguous numbering conventions distinct."""

from evaluate import candidates, require


def check():
    row = {"choices": ["alpha", "beta", "gamma", "delta"], "answer": 1}
    tests = [
        (None, False, [0, 2, 3]),
        (0, False, [0]),
        ("0", False, [0]),
        (0.0, False, [0, 2, 3]),
        (0.0, True, [0]),
        ("3", False, [2, 3]),
        ("D", False, [3]),
        ("B", False, [0, 2, 3]),
        (" GAMMA ", False, [2]),
        ("", False, [0, 2, 3]),
        ("A or C", False, [0, 2, 3]),
    ]
    for value, floats, expected in tests:
        actual = candidates({**row, "correct_answer": value}, floats)
        require(actual == expected, "unexpected suggestion decoding")
    print("PASS", len(tests), "suggestion encoding tests")


if __name__ == "__main__":
    check()
