"""Development-only date-grouped cards walk-forward."""
import csv,json,math
from datetime import date
from pathlib import Path
from model import Online,estimate_r,nb_over
HERE=Path(__file__).resolve().parent; DATA=HERE.parents[1]/"data"/"sco_league_one_matches.csv"
SEASONS=("2021/2022","2022/2023","2023/2024","2024/2025"); SCORED=SEASONS[1:]; FUTURE={"2025/2026","2026/2027"}
def load():
    out=[]
    with DATA.open(newline="",encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["season"] in FUTURE: continue
            if r["season"] not in SEASONS: continue
            key=(r["date"],r["match_id"]); yh=int(float(r["yellow_home"])); ya=int(float(r["yellow_away"]))
            out.append({"match_id":r["match_id"],"season":r["season"],"date":r["date"],"key":key,"day":date.fromisoformat(r["date"]).toordinal(),"home_id":int(r["home_team_id"]),"away_id":int(r["away_team_id"]),"home":r["home_team"],"away":r["away_team"],"yh":yh,"ya":ya,"y":yh+ya,"referee":r["referee"]})
    out.sort(key=lambda x:x["key"]); assert all(sum(x["season"]==s for x in out)==180 for s in SEASONS); assert all(not x["referee"] for x in out); return out
def metric(pairs,r,line=3.5):
    ps=[nb_over(x["pred"],r,line) for x in pairs]; ys=[int(x["row"]["y"]>line) for x in pairs]; return {"n":len(ps),"ll":sum(-(y*math.log(max(p,1e-12))+(1-y)*math.log(max(1-p,1e-12))) for p,y in zip(ps,ys))/len(ps),"mean_p":sum(ps)/len(ps),"actual_rate":sum(ys)/len(ys)}
def run_dev():
    rows=load(); online=Online(); warm=[]; scored=[]
    i=0
    while i<len(rows):
        j=i
        while j<len(rows) and rows[j]["date"]==rows[i]["date"]: j+=1
        group=rows[i:j]; preds=[online.prediction(x) for x in group]
        for row,p in zip(group,preds):
            rec={"row":row,"pred":p}; (warm if row["season"]==SEASONS[0] else scored).append(rec)
        for row in group: online.update(row)
        i=j
    rm={m:estimate_r([{"y":x["row"]["y"],m:x["pred"][m]} for x in warm],m) for m in ("model","base","naive")}
    seasons={};
    for s in SCORED+ ("pooled",):
        pairs=scored if s=="pooled" else [x for x in scored if x["row"]["season"]==s]
        seasons[s]={m:metric([{ "row":x["row"],"pred":x["pred"][m]} for x in pairs],rm[m]) for m in ("model","base","naive")}
    gate=seasons["pooled"]["model"]["ll"]<seasons["pooled"]["base"]["ll"] and seasons["pooled"]["model"]["ll"]<seasons["pooled"]["naive"]["ll"]
    result={"protocol":{"league":"SCO-LeagueOne","dev_seasons_loaded":list(SEASONS),"scored_n":540,"primary_line":3.5,"target":"yellow_home + yellow_away","sign_convention":"actual_minus_predicted"},"arms":{"gate_zero":{"r":rm,"seasons":seasons,"dev_gate_pass":gate}},"baselines":{"base":seasons["pooled"]["base"],"naive":seasons["pooled"]["naive"]}}
    (HERE/"results_dev.json").write_text(json.dumps(result,indent=2)+"\n")
    fields=["match_id","season","date","home","away","actual_target","arm","predicted_mean","p_over_2_5","p_over_3_5","p_over_4_5","baseline_base_p_over_3_5","baseline_naive_p_over_3_5"]
    with (HERE/"results_dev.csv").open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=fields); w.writeheader()
        for x in scored:
            p=x["pred"]; w.writerow({"match_id":x["row"]["match_id"],"season":x["row"]["season"],"date":x["row"]["date"],"home":x["row"]["home"],"away":x["row"]["away"],"actual_target":x["row"]["y"],"arm":"gate_zero","predicted_mean":p["model"],"p_over_2_5":nb_over(p["model"],rm["model"],2.5),"p_over_3_5":nb_over(p["model"],rm["model"],3.5),"p_over_4_5":nb_over(p["model"],rm["model"],4.5),"baseline_base_p_over_3_5":nb_over(p["base"],rm["base"],3.5),"baseline_naive_p_over_3_5":nb_over(p["naive"],rm["naive"],3.5)})
    print(json.dumps({"dev_gate_pass":gate,"pooled":seasons["pooled"]},indent=2)); return result
