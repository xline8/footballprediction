import csv,json,math
from datetime import date
from pathlib import Path
from core import FeatureBuilder,attach_naive,load,fit_params,model_prediction,over_prob
HERE=Path(__file__).resolve().parent; DATA=HERE.parents[1]/"data"/"ma_botola_matches.csv"; LINES=(7.5,8.5,9.5)
def dev():
    rows=attach_naive(FeatureBuilder(load(DATA,{"2024/2025"})).build()); rows=[r for r in rows if date(2024,11,1)<=r["date"]<=date(2025,5,12)]
    warm=[r for r in rows if r["date"]<date(2025,1,1)]; target=[r for r in rows if r["date"]>=date(2025,1,1)]; assert len(warm)==55 and len(target)==109
    params=fit_params(warm,"gate_zero")
    def mp(r):
        mu,rr=model_prediction(r,params,"gate_zero"); return mu,rr,{L:over_prob(mu,rr,L) for L in LINES}
    base_mu=sum(r["y"] for r in warm)/len(warm); base_r=max(1.02,min(5.0,sum((r["y"]-base_mu)**2 for r in warm)/max(sum(base_mu for _ in warm),1e-12)))
    hist={}; preds=[]
    for r in target:
        mu,rr,pp=mp(r); naive=(r["naive_home"]+r["naive_away"])/2; preds.append((r,mu,rr,pp,naive))
    def metric(kind):
        vals=[]
        for r,mu,rr,pp,n in preds:
            x=mu if kind=="model" else (base_mu if kind=="league_base_rate" else n); q=rr if kind=="model" else (base_r if kind=="league_base_rate" else r["season_r_base"]); vals.append((r,x,q))
        return {"n":len(vals),**{f"ll_{L}":sum(-(int(r["y"]>L)*math.log(max(over_prob(x,q,L),1e-12))+(1-int(r["y"]>L))*math.log(max(1-over_prob(x,q,L),1e-12))) for r,x,q in vals)/len(vals) for L in LINES},"mean_mu":sum(x for _,x,_ in vals)/len(vals),"actual_mean_total":sum(r["y"] for r,_,_ in vals)/len(vals),"mean_p_8.5":sum(over_prob(x,q,8.5) for _,x,q in vals)/len(vals),"actual_over_8.5":sum(r["y"]>8.5 for r,_,_ in vals)/len(vals)}
    out={"protocol":{"league":"MA-BotolaPro","warmup":"2024-11-01..2024-12-31","window":"2025-01-01..2025-05-12","scored_n":109,"primary_line":8.5,"sign_convention":"actual_minus_predicted","beta_grid":[-0.01,-0.0075,-0.005,-0.0025,0,0.0025,0.005,0.0075,0.01]},"arms":{"gate_zero":metric("model")},"baselines":{"league_base_rate":metric("league_base_rate"),"naive":metric("naive_trailing_10")},"fitted_params":params}
    (HERE/"results_dev.json").write_text(json.dumps(out,indent=2)+"\n")
    with (HERE/"predictions_dev.csv").open("w",newline="") as f:
        fs=["match_id","date","season","arm","actual_target","predicted_mean"]+[f"p_over_{str(L).replace('.','_')}" for L in LINES]; w=csv.DictWriter(f,fieldnames=fs); w.writeheader()
        for r,mu,rr,pp,n in preds: w.writerow({"match_id":r["match_id"],"date":r["date"].isoformat(),"season":r["season"],"arm":"gate_zero","actual_target":r["y"],"predicted_mean":mu,**{f"p_over_{str(L).replace('.','_')}":pp[L] for L in LINES}})
    print(json.dumps(out,indent=2)); return out
