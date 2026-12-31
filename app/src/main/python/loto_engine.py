"""LOTO AI motoru: 6/90, yalnızca standart kütüphane.
Kullanım: python loto_engine.py loto.csv
Tüm modeller çekilişleri ESKİDEN YENİYE alır."""
import csv, math, random, sys
from collections import Counter
from datetime import datetime

N, K = 90, 6
COLS = [f"T{i}" for i in range(1, 7)]
BINS = [1, 10, 20, 30, 40, 50, 60, 70, 80, 91]

def _date(s):
    for f in ("%d.%m.%Y", "%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y"):
        try:
            return datetime.strptime(s.strip(), f)
        except ValueError:
            pass
    raise ValueError("tarih okunamadı")

def load_csv(path):
    """(eskiden yeniye çekilişler, hata listesi) döndürür."""
    with open(path, encoding="utf-8-sig", newline="") as f:
        head = f.readline()
        f.seek(0)
        rows = list(csv.DictReader(f, delimiter=";" if ";" in head else ","))
    good, errors, seen = [], [], set()
    for line, r in enumerate(rows, 2):
        try:
            d = _date(r["Tarih"])
            nums = sorted(int(r[c]) for c in COLS)
            if len(set(nums)) != K or nums[0] < 1 or nums[-1] > N:
                raise ValueError("sayılar 1-90 arasında ve farklı olmalı")
            if d in seen:
                raise ValueError("tekrarlanan tarih")
        except (KeyError, ValueError, TypeError, AttributeError) as e:
            errors.append(f"Satır {line}: {e}")
            continue
        seen.add(d)
        good.append((d, nums))
    return [n for _, n in sorted(good)], errors

# Her model {sayı: puan} döndürür; puan kazanma olasılığı DEĞİLDİR.
def frequency(h, window=None):
    c = Counter(n for d in h[-window if window else 0:] for n in d)
    return {n: c[n] for n in range(1, N + 1)}

def ewma(h, alpha=0.05):
    s = dict.fromkeys(range(1, N + 1), K / N)
    for d in h:
        hit = set(d)
        for n in s:
            s[n] = (1 - alpha) * s[n] + alpha * (n in hit)
    return s

def bayesian(h, prior=100):
    """Beta-Binom: az veride 6/90'a doğru büzer."""
    f = frequency(h)
    return {n: (f[n] + prior * K / N) / (len(h) + prior) for n in f}

def markov(h):
    """Önceki çekiliş (t) -> sonraki (t+1); Laplace düzeltmeli."""
    last = set(h[-1])
    trans, total = {m: Counter() for m in last}, Counter()
    for prev, nxt in zip(h, h[1:]):
        for m in last.intersection(prev):
            trans[m].update(nxt)
            total[m] += 1
    return {n: sum((trans[m][n] + 1) / (total[m] + N / K) for m in last) / K
            for n in range(1, N + 1)}

def region(n):
    return next(i for i in range(9) if BINS[i] <= n < BINS[i + 1])

def spread(h):
    """Eski v38.5 sezgiselinin düzeltilmiş hali: blok dizilişi Markov'u,
    pozisyon frekansı, birliktelik ve aralık kuralı."""
    pats = [tuple(sum(region(n) == i for n in d) for i in range(9)) for d in h]
    succ = Counter(b for a, b in zip(pats, pats[1:]) if a == pats[-1])
    pattern = (succ or Counter(pats)).most_common(1)[0][0]
    pos = [Counter(d[i] for d in h) for i in range(K)]
    pair = Counter((a, b) for d in h for i, a in enumerate(d) for b in d[i + 1:])
    res = []
    for p, reg in enumerate(r for r in range(9) for _ in range(pattern[r])):
        def score(n):
            s = pos[p][n] / len(h)
            if res:
                s += pair[(res[-1], n)] / len(h)
                gap = n - res[-1]
                s += 0.05 if 8 <= gap <= 22 else -0.05 if gap < 5 else 0
            return s
        cands = [n for n in range(BINS[reg], BINS[reg + 1]) if n not in res]
        res.append(max(cands, key=score))
        res.sort()
    return {n: float(n in res) for n in range(1, N + 1)}

MODELS = {
    "Frekans": frequency,
    "Son 50": lambda h: frequency(h, 50),
    "EWMA 0.02": lambda h: ewma(h, 0.02),
    "EWMA 0.10": lambda h: ewma(h, 0.10),
    "Markov": markov,
    "Bayes": bayesian,
    "Yayılım v38": spread,
}

def top6(scores, rng):
    order = sorted(scores, key=lambda n: (scores[n], rng.random()), reverse=True)
    return sorted(order[:K])

def combine(all_scores, weights):
    out = dict.fromkeys(range(1, N + 1), 0.0)
    for name, s in all_scores.items():
        lo, hi = min(s.values()), max(s.values())
        for n in out:
            out[n] += weights[name] * ((s[n] - lo) / (hi - lo) if hi > lo else 0)
    return out

def weights_from(hits, count):
    """Yalnızca geçmiş test sonuçlarından ağırlık (rastgeleye büzülmüş)."""
    return {m: max(0.01, (hits[m] + 40) / (count + 100) - 0.35) for m in MODELS}

def backtest(draws, start=100, seed=1, cb=None):
    """Yürüyen test: t. çekiliş yalnızca draws[:t] ile tahmin edilir."""
    if len(draws) <= start:
        raise ValueError(f"En az {start + 1} geçerli çekiliş gerekli")
    rng = random.Random(seed)
    res = {m: [] for m in [*MODELS, "Ensemble", "Rastgele"]}
    hits = Counter()
    for t in range(start, len(draws)):
        if cb: cb.on(100 * (t - start) // (len(draws) - start))
        past, real = draws[:t], set(draws[t])
        scores = {m: f(past) for m, f in MODELS.items()}
        picks = {m: top6(s, rng) for m, s in scores.items()}
        picks["Ensemble"] = top6(combine(scores, weights_from(hits, t - start)), rng)
        picks["Rastgele"] = rng.sample(range(1, N + 1), K)
        for m, p in picks.items():
            res[m].append(len(real.intersection(p)))
        for m in MODELS:  # sonuç ancak tahminden SONRA öğrenilir
            hits[m] += res[m][-1]
    return res, weights_from(hits, len(draws) - start)

def report(res):
    """Teorik rastgele beklenti 0.4; p değeri Bonferroni düzeltmeli."""
    mu = K * K / N
    var = mu * (1 - K / N) * (N - K) / (N - 1)
    out = []
    for m, h in res.items():
        n, mean = len(h), sum(h) / len(h)
        half = 1.96 * math.sqrt(var / n)
        p = math.erfc(abs(mean - mu) / math.sqrt(var / n) / math.sqrt(2))
        out.append({"model": m, "n": n, "ort": mean,
                    "ci": (mean - half, mean + half),
                    "p": min(1, p * (len(res) - 1)),
                    "oran": {k: h.count(k) / n for k in range(2, 7)}})
    return sorted(out, key=lambda r: r["ort"], reverse=True)

def columns(draws, weights, count=3, seed=None):
    """Ensemble puanıyla ağırlıklı örnekleme; kolonlar birbirinden farklı."""
    rng = random.Random(seed)
    s = combine({m: f(draws) for m, f in MODELS.items()}, weights)
    top = max(s.values()) or 1
    out = []
    while len(out) < count:
        col = sorted(sorted(s, key=lambda n: rng.random() ** (1 / (0.2 + s[n] / top)),
                            reverse=True)[:K])
        if col not in out:
            out.append(col)
    return out

if __name__ == "__main__":
    draws, errors = load_csv(sys.argv[1])
    print(f"{len(draws)} geçerli çekiliş, {len(errors)} hatalı satır", *errors[:10], sep="\n")
    res, w = backtest(draws)
    print(f"Test: {len(draws) - 100} çekiliş | rastgele beklenti 0.400")
    for r in report(res):
        rates = " ".join(f"{k}:{v:.2%}" for k, v in r["oran"].items())
        print(f"{r['model']:12} {r['ort']:.3f} [{r['ci'][0]:.3f}-{r['ci'][1]:.3f}] p={r['p']:.2f} {rates}")
    print("Örnek kolonlar:", columns(draws, w))
