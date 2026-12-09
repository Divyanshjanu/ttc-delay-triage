"""Train the baseline + quantile model, evaluate on the LAST 3 MONTHS, save everything the API needs.
  python train.py --demo                      (fake data, runs anywhere)
  python train.py                             (real data: data/delays.csv from get_data.py, data/boardings_2025.csv, data/trips.csv if present)"""
import argparse, json, platform, sys
from datetime import datetime, timezone
from pathlib import Path
import numpy as np
import pandas as pd
import sklearn
from checks import MAX_BAD_SHARE, DataCheckError, check_delays
from features import attach_nia, attach_rpm, build_rpm_table, clean_delays, default_trips, make_landmark_rows
from metrics import evaluate, nia_share_top3, precision_at_3
from model import MedianBaseline, RemainingTimeModel


def quality_gate(results, overall):
    """A new model only ships if it beats the simple rule and its ranges are honest. Returns a list of problems."""
    problems = []
    first = results.get("elapsed_0", {})
    if first and first["mae_p50"] >= first["baseline_mae"]:
        problems.append(f"new delays: model error {first['mae_p50']:.2f} is not better than the simple rule {first['baseline_mae']:.2f}")
    worse = [k for k, m in results.items() if m["mae_p50"] > 1.05 * m["baseline_mae"]]
    if worse:
        problems.append(f"model is more than 5% worse than the simple rule at: {', '.join(worse)}")
    if not 0.70 <= overall["coverage_p10_p90"] <= 0.90:
        problems.append(f"range coverage {overall['coverage_p10_p90']:.0%} is outside 70-90%")
    return problems


def run(raw, boardings, trips, out="artifacts", days_test_months=3, log_mlflow=False, route_nia=None, code_key=None, force=False,
        max_bad_share=MAX_BAD_SHARE):
    check = check_delays(raw, max_bad_share)  # raises DataCheckError (and stops training) on a broken file
    print(f"data check passed: {check['broken_rows']:,} of {check['rows']:,} rows broken ({check['broken_share']:.1%}, "
          f"limit {max_bad_share:.0%}); filtered on purpose: {check['filtered_by_reason'] or 'none'}")
    df = clean_delays(raw, code_key)
    rpm = build_rpm_table(boardings, trips)
    n = len(df)  # keep only routes we have ridership for (also drops junk route numbers in old files)
    df = df[df.route.isin(set(rpm.route))].reset_index(drop=True)
    print(f"kept {len(df):,} of {n:,} delays on routes with boardings data")
    other = df[df.cause.isin(["other", "unknown"])]
    print(f"cause groups: {len(other) / max(len(df), 1):.0%} of delays are 'other'/'unknown'")
    if len(other) / max(len(df), 1) > 0.25:
        print("  WARNING: too many unmapped causes. Most common ones:\n", other.incident_text.value_counts().head(15).to_string())
    if route_nia is not None:
        df = attach_nia(df, route_nia)
        print(f"{df.nia.mean():.0%} of delays are on NIA-serving routes")
    rows = attach_rpm(make_landmark_rows(df), rpm)
    cutoff = df.start.max() - pd.DateOffset(months=days_test_months)
    train, test = rows[rows.start <= cutoff], rows[rows.start > cutoff].copy()
    print(f"train rows: {len(train):,}   test rows (last {days_test_months} months): {len(test):,}")

    base, model = MedianBaseline().fit(train), RemainingTimeModel().fit(train)
    pred = model.predict(test)
    test["base_p50"] = base.predict(test)
    results = {}
    for L, g in test.groupby("elapsed"):
        m = evaluate(g, pred.loc[g.index])
        m["baseline_mae"] = float((g.remaining - g.base_p50).abs().mean())
        results[f"elapsed_{L}"] = m
    overall = evaluate(test, pred)

    # ranking quality: delays that start in the same 30-min window, ranked at minute 0
    t0 = test[test.elapsed == 0].copy()
    t0["actual_impact"] = t0.minutes * t0.riders_per_min
    t0["model_impact"] = pred.loc[t0.index, "p50"] * t0.riders_per_min
    t0["model75_impact"] = pred.loc[t0.index, "p75"] * t0.riders_per_min
    t0["base_impact"] = t0.base_p50 * t0.weekday_boardings
    ranking = {"precision_at_3_model": precision_at_3(t0, "model_impact", "actual_impact"),
               "precision_at_3_model_p75": precision_at_3(t0, "model75_impact", "actual_impact"),
               "precision_at_3_baseline": precision_at_3(t0, "base_impact", "actual_impact"),
               "nia_share_top3_rider_weighted": nia_share_top3(t0, "model_impact"),
               "nia_share_top3_equity_weighted": nia_share_top3(t0, "model_impact", equity_boost=1.5)}

    # honesty check per cause group: is the P10-P90 range right for crashes, detours, breakdowns... separately?
    per_cause = {}
    for c, g in test.groupby("cause"):
        if len(g) < 200:
            continue
        p = pred.loc[g.index]
        per_cause[c] = {"rows": int(len(g)), "coverage_p10_p90": float(((g.remaining >= p.p10) & (g.remaining <= p.p90)).mean()),
                        "mae_p50": float((g.remaining - p.p50).abs().mean()), "baseline_mae": float((g.remaining - g.base_p50).abs().mean())}

    print(pd.DataFrame(results).T[["baseline_mae", "mae_p50", "pinball_50", "coverage_p10_p90"]].round(3).to_string())
    print("\ncoverage per cause group (target 0.75-0.85):")
    print(pd.DataFrame(per_cause).T[["rows", "coverage_p10_p90", "baseline_mae", "mae_p50"]].round(3).to_string())
    off = [c for c, v in per_cause.items() if not 0.70 <= v["coverage_p10_p90"] <= 0.90]
    if off:
        print("  NOTE: range is less honest for:", ", ".join(off), "(reported, not a gate failure)")
    print("overall coverage (target 0.75-0.85):", round(overall["coverage_p10_p90"], 3))
    print(json.dumps({k: round(v, 3) for k, v in ranking.items()}, indent=2))
    better = "p75" if ranking["precision_at_3_model_p75"] > ranking["precision_at_3_model"] else "p50"
    print(f"ranking check: P50 top-3 {ranking['precision_at_3_model']:.3f} vs P75 top-3 {ranking['precision_at_3_model_p75']:.3f} "
          f"-> best setting: RANK_BY={better}")

    problems = quality_gate(results, overall)
    if problems and not force:
        print("QUALITY GATE FAILED, so this model was NOT saved to", out)
        for p in problems:
            print("  -", p)
        out = Path(str(out) + "_rejected")
        print("It was saved to", out, "for inspection. Use --force to ship it anyway.")
    elif problems:
        print("Quality gate problems ignored because of --force:", problems)
    else:
        print("QUALITY GATE PASSED: model beats the simple rule and its ranges are honest.")
    out = Path(out); out.mkdir(exist_ok=True)
    versions = {"trained_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "python": platform.python_version(),
                "data_check": check,
                "sklearn": sklearn.__version__, "pandas": pd.__version__, "numpy": np.__version__,
                "train_rows": int(len(train)), "test_rows": int(len(test)), "test_months": days_test_months,
                "test_from": str(cutoff.date()), "test_to": str(df.start.max().date()), "gate_passed": not problems}
    (out / "versions.json").write_text(json.dumps(versions, indent=2))
    model.save(out / "model.joblib")
    rpm.to_csv(out / "rpm.csv", index=False)
    (out / "metrics.json").write_text(json.dumps({"per_landmark": results, "overall": overall, "ranking": ranking, "per_cause": per_cause,
                                                  "best_rank_by": better}, indent=2, default=float))
    if log_mlflow:  # python -m pip install mlflow, then: python train.py --mlflow, then: mlflow ui
        import mlflow
        mlflow.set_experiment("ttc-delay-triage")
        with mlflow.start_run(run_name=f"train {versions['trained_at'][:10]}"):
            mlflow.log_params({"quantiles": "0.1,0.5,0.75,0.9", "max_iter": 150, "learning_rate": 0.1, "test_months": days_test_months,
                               "train_rows": len(train), "test_rows": len(test), "test_from": versions["test_from"], "test_to": versions["test_to"],
                               "sklearn": sklearn.__version__, "gate_passed": not problems})
            mlflow.log_metrics({k: float(v) for k, v in {**overall, **ranking}.items()})
            for L, m in results.items():
                mlflow.log_metrics({f"{L}_{k}": float(v) for k, v in m.items()})
            for c, m in per_cause.items():
                mlflow.log_metrics({f"cause_{c}_coverage": m["coverage_p10_p90"], f"cause_{c}_mae_p50": m["mae_p50"]})
            mlflow.log_artifacts(str(out))
        print("logged to MLflow: run 'mlflow ui' and open http://127.0.0.1:5000")
    return results, overall, ranking, problems


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--demo", action="store_true"); ap.add_argument("--delays", default="data/delays.csv"); ap.add_argument("--boardings", default="data/boardings_2025.csv")
    ap.add_argument("--trips", default="data/trips.csv"); ap.add_argument("--out", default="artifacts"); ap.add_argument("--mlflow", action="store_true")
    ap.add_argument("--force", action="store_true", help="save even if the quality gate fails")
    ap.add_argument("--max-bad-share", type=float, default=MAX_BAD_SHARE, help="stop if more than this share of rows is broken")
    a = ap.parse_args()
    if a.demo:
        from demo_data import make_demo
        raw, b, t = make_demo()
    else:
        raw, b = pd.read_csv(a.delays), pd.read_csv(a.boardings)
        if Path(a.trips).exists():
            t = pd.read_csv(a.trips)
        else:
            print("no trips file -> using a rough hourly shape (run get_data.py gtfs for the real schedule)"); t = default_trips(b)
    nia = pd.read_csv("data/route_nia.csv") if (not a.demo and Path("data/route_nia.csv").exists()) else None
    ck = pd.read_csv("data/code_key.csv") if (not a.demo and Path("data/code_key.csv").exists()) else None
    try:
        *_, problems = run(raw, b, t, a.out, log_mlflow=a.mlflow, route_nia=nia, code_key=ck, force=a.force,
                           max_bad_share=a.max_bad_share)
    except DataCheckError as e:
        print(e)
        print("Nothing was trained or saved.")
        sys.exit(2)
    sys.exit(1 if problems and not a.force else 0)
