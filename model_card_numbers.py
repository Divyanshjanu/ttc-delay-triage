"""Print the deployed model's test results as Markdown tables for docs/model_card.md (Phase 6).

    python model_card_numbers.py                     # reads artifacts/metrics.json and artifacts/versions.json
    python model_card_numbers.py --artifacts path/to/artifacts

Run it on the machine that has the REAL trained model (not the demo model). It only copies numbers out of the
files training wrote; what the numbers mean, the fairness limit and the sign-off are for the team to write.
It also saves the tables to docs/model_card_results.md so they can be pasted into the model card."""
import argparse
import json
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--artifacts", default="artifacts")
a = ap.parse_args()
art = Path(a.artifacts)
m = json.loads((art / "metrics.json").read_text())
v = json.loads((art / "versions.json").read_text()) if (art / "versions.json").exists() else {}


def pct(x):
    return f"{100 * x:.1f}%"


out = [f"Trained at: {v.get('trained_at', 'unknown')} · Test period: {v.get('test_from', '?')} to {v.get('test_to', '?')} · "
       f"Train rows: {v.get('train_rows', '?')} · Test rows: {v.get('test_rows', '?')} · "
       f"Quality gate passed: {v.get('gate_passed', '?')}", ""]

out += ["Remaining-time error per landmark (minutes, lower is better)", "",
        "| Minutes already elapsed | Simple rule MAE | Model P50 MAE | P10-P90 coverage |", "|---|---|---|---|"]
for k, r in m["per_landmark"].items():
    out.append(f"| {k.replace('elapsed_', '')} | {r['baseline_mae']:.2f} | {r['mae_p50']:.2f} | {pct(r['coverage_p10_p90'])} |")
out += ["", f"Overall P10-P90 coverage: {pct(m['overall']['coverage_p10_p90'])} · Overall P50 MAE: {m['overall']['mae_p50']:.2f} min", ""]

out += ["Coverage per cause group", "", "| Cause group | Test rows | P10-P90 coverage | Simple rule MAE | Model P50 MAE |",
        "|---|---|---|---|---|"]
for c, r in sorted(m["per_cause"].items(), key=lambda kv: -kv[1]["rows"]):
    out.append(f"| {c} | {r['rows']} | {pct(r['coverage_p10_p90'])} | {r['baseline_mae']:.2f} | {r['mae_p50']:.2f} |")

rk = m["ranking"]
out += ["", "Ranking and fairness (new delays, minute 0)", "", "| Check | Value |", "|---|---|",
        f"| Precision@3, model (P50) | {rk['precision_at_3_model']:.3f} |",
        f"| Precision@3, model (P75) | {rk['precision_at_3_model_p75']:.3f} |",
        f"| Precision@3, simple rule | {rk['precision_at_3_baseline']:.3f} |"]
for key, name in [("nia_share_top3_rider_weighted", "NIA share of top 3, rider-weighted"),
                  ("nia_share_top3_equity_weighted", "NIA share of top 3, equity-weighted")]:
    val = rk.get(key)
    out.append(f"| {name} | {'not computed (no NIA data)' if val is None or val != val else pct(val)} |")
out.append(f"| Better ranking setting on the test data (the app uses RANK_BY, default p50) | {m.get('best_rank_by', '?')} |")

text = "\n".join(out) + "\n"
print(text)
Path("docs").mkdir(exist_ok=True)
Path("docs/model_card_results.md").write_text("# Model card: numbers from the deployed model\n\n" + text)
print("saved docs/model_card_results.md")
