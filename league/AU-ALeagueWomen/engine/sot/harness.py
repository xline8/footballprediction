import csv,json,math
from datetime import date
from pathlib import Path
from model import Engine
HERE=Path(__file__).resolve().parent; DATA=HERE.parents[1]/"data"/"auw_matches.csv"; SEASONS=("2021/2022","2022/2023","2023/2024","2024/2025"); TARGETS=SEASONS[1:]; LINE=10.5
def load():
 out=[]
 with DATA.open(newline="",encoding="utf-8") as f:
  for r in csv.DictReader(f):
   if r["season"] not in SEASONS or r["phase"]!="regular" or r["home_ShotsOnTarget"]=="" or r["away_ShotsOnTarget"]=="": continue
   d=date.fromisoformat(r["date"]); out.append({"match_id":r["match_id"],"season":r["season"],"date":d,"day":d.toordinal(),"div":"AUW","home":r["home_team_id"],"away":r["away_team_id"],"home_name":r["home_team"],"away_name":r["away_team"],"shots_h":float(r["home_total_shots"]),"shots_a":float(r["away_total_shots"]),"sot_h":float(r["home_ShotsOnTarget"]),"sot_a":float(r["away_ShotsOnTarget"]),"xg_home":None,"xg_away":None})
 return sorted(out,key=lambda x:(x["date"],x["match_id"]))
def ll(p,y): return -(y*math.log(max(p,1e-12))+(1-y)*math.log(max(1-p,1e-12)))
def record(m,arm,p): return {"match_id":m["match_id"],"season":m["season"],"date":m["date"].isoformat(),"home":m["home_name"],"away":m["away_name"],"arm":arm,"p_over_primary":p,"actual_total":m["sot_h"]+m["sot_a"],"actual_over_primary":int(m["sot_h"]+m["sot_a"]>LINE)}
def run_dev():
 ms=load(); assert len(ms)==439 and not any(m["season"]>="2025/2026" for m in ms); pred=[]
 for s in TARGETS:
  cut=min(m["date"] for m in ms if m["season"]==s); train=[m for m in ms if m["date"]<cut]; target=[m for m in ms if m["season"]==s]
  for arm in ("GZ","RS"):
   eng=Engine(train,arm)
   for m in target:
    p=eng.predict(m); pred.append(record(m,arm,p["probs"][LINE])); eng.update(m)
  eng=Engine(train,"GZ")
  for m in target:
   p=eng.predict(m); pred.append(record(m,"baseline_naive",p["naive_probs"][LINE])); eng.update(m)
  base=sum(m["sot_h"]+m["sot_a"]>LINE for m in train)/len(train)
  for m in target: pred.append(record(m,"baseline_league",base))
 metrics=[]
 for a in ("GZ","RS","baseline_league","baseline_naive"):
  for s in TARGETS+("pooled",):
   q=[x for x in pred if x["arm"]==a and (s=="pooled" or x["season"]==s)]; metrics.append({"arm":a,"season":s,"n":len(q),"primary_ll":sum(ll(x["p_over_primary"],x["actual_over_primary"]) for x in q)/len(q)})
 payload={"protocol":{"regular_only":True,"loaded_seasons":list(SEASONS),"dev_n":369,"primary_line":LINE,"ladder":[8.5,9.5,10.5],"halves":[.469,.531]},"metrics":metrics,"calibration_inputs":pred}; (HERE/"results_dev.json").write_text(json.dumps(payload,indent=2)+"\n")
 with (HERE/"results_dev.csv").open("w",newline="") as f: w=csv.DictWriter(f,fieldnames=list(pred[0])); w.writeheader(); w.writerows(pred)
 return payload
