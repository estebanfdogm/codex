"""No-vig per complete bookmaker market, then weighted probability pooling."""
import math


def no_vig(odds):
    if len(odds) < 2 or any(not math.isfinite(x) or x <= 1 for x in odds):
        raise ValueError("Complete market with finite decimal odds > 1 required")
    inv = [1 / x for x in odds]
    return [x / sum(inv) for x in inv]


def consensus(markets, weights=None):
    if not markets:
        raise ValueError("No complete markets")
    weights = weights or {"pinnacle": 3.0}
    sizes = {len(x) for x in markets.values()}
    if len(sizes) != 1:
        raise ValueError("Outcome sets must match")
    total = [0.0] * sizes.pop()
    denominator = 0.0
    for book, odds in markets.items():
        weight = weights.get(book, 1.0)
        if not math.isfinite(weight) or weight <= 0:
            raise ValueError("Positive finite weight required")
        denominator += weight
        for i, p in enumerate(no_vig(odds)):
            total[i] += weight * p
    return [p / denominator for p in total]


def blend(own, market, weight=0.5):
    if len(own) != len(market) or not 0 <= weight <= 1:
        raise ValueError("Invalid blend")
    disagreement = max(abs(a - b) for a, b in zip(own, market))
    # Fixed before evaluation: retain a smaller independent signal under disagreement.
    own_weight = weight if disagreement <= 0.15 else weight / 2
    return ([own_weight * a + (1-own_weight) * b for a,b in zip(own,market)],
            "bajo" if disagreement > 0.15 else "medio")
