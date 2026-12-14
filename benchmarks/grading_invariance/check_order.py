"""Compare all three query planners with brute force on every three-bit predicate."""

from itertools import permutations, product

from review_order import plan


def brute(codes):
    def tree(candidates, free):
        if len({codes[i] for i in candidates}) == 1:
            return 0, 0
        choices = []
        for bit in free:
            left = [i for i in candidates if not bit & i]
            right = [i for i in candidates if bit & i]
            a, aw = tree(left, free - {bit})
            b, bw = tree(right, free - {bit})
            choices.append((len(candidates) + a + b, 1 + max(aw, bw)))
        return tuple(min(column) for column in zip(*choices))

    def charge(order, skip):
        cost = 0
        for true in range(8):
            alive = list(range(8))
            for bit in order:
                if len({codes[x] for x in alive}) == 1:
                    break
                if skip and all(codes[x ^ bit] == codes[x] for x in alive):
                    continue
                cost += 1
                alive = [x for x in alive if (x ^ true) & bit == 0]
            if {codes[x] for x in alive} != {codes[true]}:
                raise ValueError("Premature stop")
        return cost

    variables = {1, 2, 4}
    return (
        *tree(list(range(8)), variables),
        min(charge(p, False) for p in permutations(variables)),
        min(charge(p, True) for p in permutations(variables)),
    )


if __name__ == "__main__":
    count = 0
    for test in [*product(range(2), repeat=8), tuple(range(8)), (0, 1, 2, 0, 1, 2, 1, 0)]:
        result = plan(test)
        observed = (
            result["adaptive"]["sum"],
            result["minimum_worst"],
            result["fixed"]["sum"],
            result["skip"]["sum"],
        )
        expected = brute(test)
        if observed != expected:
            raise ValueError((test, observed, expected))
        count += 1
    print("PASS all 256 Boolean and two vector examples over three bits", count)
