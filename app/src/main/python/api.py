import csv, io, json, math, os, random, sqlite3, cmath
from collections import Counter
from datetime import date
import loto_engine as E

def temporal(h):
    parts = [E.ewma(h, .05)] + [{n: v / len(h[-w:]) for n, v in E.frequency(h, w).items()} for w in (10, 25, 100)]
    return {n: sum(p[n] for p in parts) / 4 for n in parts[0]}
def entropy(h):
    a, b = E.frequency(h, 30), E.frequency(h)
    return {n: (a[n] + .1) / 180 * math.log((a[n] + .1) / 180 / ((b[n] + .1) / (len(h) * 6))) for n in a}
def montecarlo(h):
    w, r, c = E.bayesian(h), random.Random(len(h)), Counter()
    for _ in range(300):
        c.update(r.choices(list(w), list(w.values()), k=6))
    return {n: c[n] for n in w}
def pattern(h):
    last, c = set(h[-1]), Counter()
    for a, b in zip(h, h[1:]):
        if len(last & set(a)) >= 2:
            c.update(b)
    return {n: c[n] for n in range(1, 91)}
E.MODELS.update({"Temporal": temporal, "Entropy": entropy, "Monte Carlo": montecarlo, "Pattern": pattern})

db = None
def q(sql, *a):
    with db:
        return db.execute(sql, a).fetchall()
def init(folder, seed):
    global db
    db = sqlite3.connect(os.path.join(folder, "loto.db"), check_same_thread=False)
    q("create table if not exists draws(d text primary key,nums text,joker int,super int)")
    q("create table if not exists saved(id integer primary key,created text,model text,nums text,info text,note text default '',fav int default 0)")
    q("create table if not exists meta(k text primary key,v text)")
    if not q("select 1 from draws limit 1"):
        import_csv(seed)
def put(r):
    d = E._date(r["Tarih"]).date().isoformat()
    n = sorted(int(r[c]) for c in E.COLS)
    if len(set(n)) != 6 or n[0] < 1 or n[-1] > 90:
        raise ValueError("Sayılar 1-90 arasında ve farklı olmalı")
    j, s = (int(r.get(k) or 0) for k in ("Joker", "Super"))
    if not (0 <= j <= 90 and 0 <= s <= 90):
        raise ValueError("Joker/Super 0-90 olmalı")
    if q("select 1 from draws where d=?", d):
        raise ValueError("Bu tarih zaten kayıtlı")
    q("insert into draws values(?,?,?,?)", d, json.dumps(n), j, s)
def import_csv(text):
    text = text.lstrip("\ufeff")
    ok, bad = 0, []
    for i, r in enumerate(csv.DictReader(io.StringIO(text), delimiter=";" if ";" in text.split("\n")[0] else ","), 2):
        try:
            put(r); ok += 1
        except Exception as e:
            bad.append(f"{i}: {e}")
    return {"eklenen": ok, "atlanan": len(bad), "örnek": bad[:5]}
def data():
    return [(d, json.loads(n), j, s) for d, n, j, s in q("select * from draws order by d")]
def draws():
    return [r[1] for r in data()]
def weights():
    r = q("select v from meta where k='w'")
    w = json.loads(r[0][0]) if r else {}
    return {m: w.get(m, .05) for m in E.MODELS}
def generate(model="Ensemble", count=3):
    D = data(); h = [r[1] for r in D]
    s = E.combine({m: f(h) for m, f in E.MODELS.items()}, weights()) if model == "Ensemble" else E.MODELS[model](h)
    lo, hi = min(s.values()), max(s.values()) or 1
    z = {n: (v - lo) / (hi - lo or 1) for n, v in s.items()}
    rng, out = random.Random(), [E.top6(z, random.Random())]
    while len(out) < max(1, min(10, int(count))):
        c = sorted(sorted(z, key=lambda n: rng.random() ** (1 / (.2 + z[n])), reverse=True)[:6])
        if c not in out:
            out.append(c)
    return [{"model": model, "nums": c, "info": {
        "veri": f"{D[0][0]} – {D[-1][0]} ({len(D)})", "puan": round(100 * sum(z[n] for n in c) / 6),
        "tek/çift": f"{sum(n % 2 for n in c)}/{sum(1 - n % 2 for n in c)}",
        "bölgeler": "-".join(str(sum(E.region(n) == i for n in c)) for i in range(9)),
        "toplam": sum(c), "aralık": c[-1] - c[0]}} for c in out]
def save(model, nums, info):
    q("insert into saved(created,model,nums,info) values(?,?,?,?)", date.today().isoformat(), model, json.dumps(nums), json.dumps(info))
def saved():
    D, out = data(), []
    for i, c, m, n, info, note, fav in q("select * from saved order by id desc"):
        n = json.loads(n)
        res = [{"d": d, "hit": sorted(set(n) & set(x)), "joker": j in n} for d, x, j, s in D if d > c]
        out.append({"id": i, "created": c, "model": m, "nums": n, "info": json.loads(info), "note": note, "fav": fav, "res": res})
    return out
def edit(id, what, value=None):
    if what == "delete":
        q("delete from saved where id=?", id)
    elif what in ("note", "fav"):
        q(f"update saved set {what}=? where id=?", value, id)
def export():
    f = io.StringIO(); w = csv.writer(f)
    w.writerow(["Tarih", "Algoritma", "S1", "S2", "S3", "S4", "S5", "S6", "Favori", "Not"])
    for r in saved():
        note = "'" + r["note"] if r["note"][:1] in "=+-@" else r["note"]
        w.writerow([r["created"], r["model"], *r["nums"], r["fav"], note])
    return "\ufeff" + f.getvalue()
def top(c, k=10):
    return [[str(a), round(b, 4)] for a, b in sorted(c.items(), key=lambda x: -x[1])[:k]]
def analyze(window=0):
    D = data()[-int(window):]; h = [r[1] for r in D]; f = E.frequency(h); t = len(h) * 6
    pairs = Counter(f"{a}-{b}" for d in h for i, a in enumerate(d) for b in d[i + 1:])
    trans = [[0] * 9 for _ in range(9)]
    for a, b in zip(h, h[1:]):
        for x in a:
            for y in b:
                trans[E.region(x)][E.region(y)] += 1
    b = E.bayesian(h)
    return {"son": D[-1], "adet": len(h), "Sayı frekansı": [[str(n), f[n]] for n in f],
        "Entropi (1 = tam dengeli)": round(-sum(v / t * math.log(v / t) for v in f.values() if v) / math.log(90), 4),
        "Bölgeler": [[f"{E.BINS[i]}-{E.BINS[i+1]-1}", sum(f[n] for n in range(E.BINS[i], E.BINS[i+1]))] for i in range(9)],
        "Tek sayı adedi dağılımı": [[str(k), v] for k, v in sorted(Counter(sum(n % 2 for n in d) for d in h).items())],
        "Birlikte çıkan ikililer": top(pairs),
        "Pozisyon liderleri": [[f"T{i+1}", ", ".join(str(n) for n, _ in Counter(d[i] for d in h).most_common(6))] for i in range(6)],
        "Joker": top(Counter(r[2] for r in D if r[2])), "Super": top(Counter(r[3] for r in D if r[3])),
        "Bayes olasılığı ±%95": [[str(n), f"{b[n]:.3f} ± {1.96*math.sqrt(b[n]*(1-b[n])/(len(h)+100)):.3f}"] for n, _ in sorted(b.items(), key=lambda x: -x[1])[:10]],
        "matris": [[v / (sum(row) or 1) for v in row] for row in trans]}
def lab(number=1, v=0.5):
    h = draws(); number = int(number)
    x = [number in d for d in h]; mu = sum(x) / len(x); n = len(x)
    P = [(abs(sum((x[t] - mu) * cmath.exp(-2j * math.pi * k * t / n) for t in range(n))) ** 2, k) for k in range(1, (n - 1) // 2 + 1)]
    best, k = max(P); g = best / sum(p for p, _ in P)
    g_p = min(1, len(P) * (1 - g) ** (len(P) - 1))
    gamma = 1 / math.sqrt(1 - min(float(v), .99) ** 2)
    w = round(50 * gamma)
    rng = random.Random(); odd = Counter(); reg = Counter(); seen = set(); span = 0
    for _ in range(10000):
        c = sorted(rng.sample(range(1, 91), 6)); seen.add(tuple(c)); span += c[-1] - c[0]
        odd[sum(i % 2 for i in c)] += 1; reg.update(E.region(i) for i in c)
    lines = {"A kısa dönem": E.frequency(h, 25), "B uzun dönem": E.frequency(h), "C dengeli": temporal(h),
             "D rastgele": {i: rng.random() for i in range(1, 91)}}
    return {"Fourier": f"{number} sayısı: en güçlü periyot {n/k:.1f} çekiliş, Fisher p={g_p:.3f}. " + ("90 sayı için düzeltince anlamlı değil." if g_p * 90 > .05 else "Araştırmaya değer, kanıt değil."),
        "Zaman penceresi": f"γ={gamma:.2f} → son {w} çekiliş (yalnızca benzetme)",
        "Pencerenin en sık sayıları": top(E.frequency(h, w)),
        "Zaman çizgileri": [[a, " ".join(map(str, E.top6(s, rng)))] for a, s in lines.items()],
        "Dönem karşılaştırma": [[str(w or "Tümü"), " ".join(a for a, _ in top(E.frequency(h, w), 6))] for w in (10, 25, 50, 100, 0)],
        "EWMA karşılaştırma": [[str(a), " ".join(k for k, _ in top(E.ewma(h, a), 6))] for a in (.01, .02, .05, .1)],
        "Monte Carlo tek sayı (10.000)": [[str(k), v] for k, v in sorted(odd.items())],
        "Monte Carlo bölge": [[str(k + 1), v] for k, v in sorted(reg.items())],
        "Monte Carlo özet": f"Farklı kolon: {len(seen)}, ortalama aralık: {span/10000:.1f}. Simülasyon çekiliş olasılığını değiştirmez."}
def test(limit=200, cb=None):
    h = draws(); limit = int(limit)
    res, w = E.backtest(h, max(100, len(h) - limit) if limit else 100, cb=cb)
    q("replace into meta values('w',?)", json.dumps(w))
    return E.report(res)
def add(row):
    put(row)
def call(fn, args, cb=None):
    try:
        f = {f.__name__: f for f in (generate, save, saved, edit, export, analyze, lab, test, add, import_csv)}[fn]
        a = json.loads(args)
        return json.dumps({"ok": f(*a, cb=cb) if fn == "test" else f(*a)})
    except Exception as e:
        return json.dumps({"err": str(e)})
