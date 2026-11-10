import csv, json, math, os
from collections import defaultdict
from model import Engine, load_matches, NB_R, ERA, LINES, nb_over

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))
DATA = os.path.join(ROOT, "league", "IS-BestaDeildin", "data", "is_matches.csv")
OUT = os.path.dirname(__file__)
ARMS = ("GZ", "RS")

def ll(p, y):
    p = min(max(p, 1e-12), 1-1e-12); return -(y*math.log(p)+(1-y)*math.log(1-p))
def actual(m, line): return 1.0 if m["sot_h"] + m["sot_a"] > line else 0.0

def run_dev():
    ms = load_matches(DATA, {"2023", "2024", "2025"})
    scored = [m for m in ms if m["season"] in {"2024", "2025"}]
    out = {"protocol": "S-IS frozen prereg", "n": len(scored), "arms": {}, "baselines": {}}
    results = {}
    for arm in ARMS:
        eng = Engine(ms, arm); rows=[]
        for m in ms:
            if m["season"] in {"2024", "2025"}:
                pred=eng.predict(m); rows.append((m,pred))
            eng.update(m)
        results[arm]=rows
        out["arms"][arm] = metrics(rows)
    # Baseline league rate and naive are scored on each arm's chronological rows; identical across arms.
    out["baselines"] = baseline_metrics(results["GZ"], ms)
    with open(os.path.join(OUT,"results_dev.json"),"w") as f: json.dump(out,f,indent=2,default=str)
    with open(os.path.join(OUT,"results_dev.csv"),"w",newline="") as f:
        w=csv.writer(f); w.writerow(["scope","arm_or_baseline","season","ll_8.5","ll_9.5","ll_10.5","n"])
        for kind, block in [("arm",out["arms"]),("baseline",out["baselines"])]:
            for name, item in block.items():
                pooled = item["pooled"]
                w.writerow(["pooled",kind+":"+name,"pooled",pooled.get("ll_8.5"),pooled.get("ll_9.5"),pooled.get("ll_10.5"),item["n"]])
                for season,val in item.get("seasons",{}).items():
                    w.writerow(["season",kind+":"+name,season,val.get("ll_8.5"),val.get("ll_9.5"),val.get("ll_10.5"),val["n"]])
    return out, results, ms

def metrics(rows):
    ans={"pooled":{},"seasons":{}}
    for L in LINES:
        vals=[ll(x[1]["probs"][L],actual(x[0],L)) for x in rows]; ans["pooled"][f"ll_{L}"]=sum(vals)/len(vals) if vals else None
        for s in sorted({x[0]["season"] for x in rows}):
            z=[ll(x[1]["probs"][L],actual(x[0],L)) for x in rows if x[0]["season"]==s]; ans["seasons"].setdefault(s,{})[f"ll_{L}"]=sum(z)/len(z) if z else None; ans["seasons"][s]["n"]=len(z)
    ans["n"]=len(rows); return ans

def baseline_metrics(rows, all_ms, season=None):
    # League base rate is strictly prior to the scored season; naive is captured from each prediction.
    by={}
    seasons=sorted({x[0]["season"] for x in rows})
    for s in seasons:
        cutoff = min(m["date"] for m in all_ms if m["season"] == s)
        prior=[m for m in all_ms if m["date"] < cutoff]; rate=sum(actual(m,9.5) for m in prior)/len(prior)
        rs=[x for x in rows if x[0]["season"]==s]; by.setdefault("league_base_rate",[]).extend([(m,rate,None) for m,_ in rs])
    def block(which):
        vals=[]
        for m,p in rows:
            prob=p["naive_probs"][9.5] if which=="naive" else next(z[1] for z in by["league_base_rate"] if z[0] is m)
            vals.append((m,p,prob))
        ans={"pooled":{},"seasons":{},"n":len(vals)}
        for L in LINES:
            vv=[]
            for m,p,base in vals:
                prob=base if which=="league_base_rate" else p["naive_probs"][L]; vv.append(ll(prob,actual(m,L)))
            ans["pooled"][f"ll_{L}"]=sum(vv)/len(vv)
            for s in sorted({m["season"] for m,_,_ in vals}):
                    z=[ll((base if which=="league_base_rate" else p["naive_probs"][L]),actual(m,L)) for m,p,base in vals if m["season"]==s]; ans["seasons"].setdefault(s,{})[f"ll_{L}"]=sum(z)/len(z); ans["seasons"][s]["n"]=len(z)
        return ans
    return {k:block(k) for k in ("league_base_rate","naive")}


