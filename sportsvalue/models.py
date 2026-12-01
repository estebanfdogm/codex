"""Online models. Call predict before update; context must be known at decision time."""
import math
from collections import defaultdict


class Elo:
    def __init__(self, k=20, home_advantage=60):
        self.ratings = defaultdict(lambda: 1500.0)
        self.k, self.home_advantage = k, home_advantage

    def predict(self, home, away, context=None):
        c = context or {}
        # Offsets are externally validated Elo units, never inferred from future results.
        offset = sum(c.get(key, 0.0) for key in
                     ("rest_elo", "injury_elo", "surface_elo"))
        advantage = c.get("home_advantage", self.home_advantage)
        p = 1 / (1 + 10 ** (-(self.ratings[home]-self.ratings[away]+advantage+offset)/400))
        return [p, 1-p]

    def update(self, home, away, home_score, away_score, context=None):
        p = self.predict(home, away, context)[0]
        y = 1.0 if home_score > away_score else 0.0 if home_score < away_score else 0.5
        shift = self.k * (y-p)
        self.ratings[home] += shift
        self.ratings[away] -= shift


class Football:
    def __init__(self):
        self.elo = Elo()
        self.scored = defaultdict(float)
        self.conceded = defaultdict(float)
        self.games = defaultdict(int)
        self.goals, self.count = 0, 0

    def predict(self, home, away):
        base = (self.goals + 28) / (2*self.count + 20)
        def rate(team, stats):
            return (stats[team] + 10*base) / (self.games[team]+10) / base
        elo_p = self.elo.predict(home,away)[0]
        strength = (elo_p/(1-elo_p)) ** 0.15
        lh = min(5, max(.15, base*rate(home,self.scored)*rate(away,self.conceded)*1.10*strength))
        la = min(5, max(.15, base*rate(away,self.scored)*rate(home,self.conceded)/1.10/strength))
        def poisson(lam):
            return [math.exp(-lam)*lam**k/math.factorial(k) for k in range(30)]
        p = [0.,0.,0.]
        for h, ph in enumerate(poisson(lh)):
            for a, pa in enumerate(poisson(la)):
                p[0 if h>a else 1 if h==a else 2] += ph*pa
        return [v/sum(p) for v in p]

    def update(self, home, away, hg, ag):
        self.elo.update(home,away,hg,ag)
        for team, scored, conceded in ((home,hg,ag),(away,ag,hg)):
            self.games[team] += 1
            self.scored[team] += scored
            self.conceded[team] += conceded
        self.goals += hg+ag
        self.count += 1
