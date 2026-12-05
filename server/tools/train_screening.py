"""Train + evaluate the gait-screening model on PhysioNet gaitpdb.

    .venv\\Scripts\\python tools\\train_screening.py data\\gaitpdb
    .venv\\Scripts\\python tools\\train_screening.py data\\gaitpdb --saturate 50   # mimic our 5 kg sensors

Evaluation is subject-wise (GroupKFold): nobody's walking is in both train and test.
Saves models/screening.joblib + models/screening_report.txt.
"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import joblib  # noqa: E402
import numpy as np  # noqa: E402
from sklearn.ensemble import RandomForestClassifier  # noqa: E402
from sklearn.impute import SimpleImputer  # noqa: E402
from sklearn.metrics import balanced_accuracy_score, confusion_matrix, roc_auc_score  # noqa: E402
from sklearn.model_selection import GroupKFold  # noqa: E402
from sklearn.pipeline import make_pipeline  # noqa: E402

from ml.screening import build_dataset, subject_scores  # noqa: E402


def make_model():
    return make_pipeline(SimpleImputer(strategy="median"),
                         RandomForestClassifier(n_estimators=300, min_samples_leaf=3, class_weight="balanced",
                                                random_state=0, n_jobs=-1))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("data_dir", type=Path)
    ap.add_argument("--saturate", type=float, default=None, help="clip each channel at N newtons")
    ap.add_argument("--folds", type=int, default=5)
    args = ap.parse_args()

    print("extracting features ...")
    X, y, groups = build_dataset(args.data_dir, args.saturate)
    n_sub = len(np.unique(groups))
    print(f"{len(X)} windows, {X.shape[1]} features, {n_sub} subjects "
          f"({len(np.unique(groups[y == 1]))} Parkinson's / {len(np.unique(groups[y == 0]))} control)")

    proba = np.zeros(len(y))
    for train, test in GroupKFold(n_splits=args.folds).split(X, y, groups):
        m = make_model().fit(X.iloc[train], y[train])
        proba[test] = m.predict_proba(X.iloc[test])[:, 1]

    s_p, s_y = subject_scores(proba, groups, y)
    lines = [
        f"trained {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC, saturate={args.saturate}",
        f"windows: {len(X)}  subjects: {n_sub}  features: {X.shape[1]}",
        f"per window : balanced acc {balanced_accuracy_score(y, proba > 0.5):.3f}  ROC AUC {roc_auc_score(y, proba):.3f}",
        f"per subject: balanced acc {balanced_accuracy_score(s_y, s_p > 0.5):.3f}  ROC AUC {roc_auc_score(s_y, s_p):.3f}",
        "subject confusion matrix [[TN FP] [FN TP]]:",
        str(confusion_matrix(s_y, s_p > 0.5)),
    ]

    final = make_model().fit(X, y)
    imp = final[-1].feature_importances_
    lines.append("top features: " + ", ".join(f"{X.columns[i]} {imp[i]:.3f}" for i in np.argsort(imp)[::-1][:8]))
    report = "\n".join(lines)
    print(report)

    out = ROOT / "models"
    out.mkdir(exist_ok=True)
    joblib.dump({"model": final, "features": list(X.columns), "medians": X.median().to_dict(),
                 "meta": {"name": "gait_screening", "dataset": "physionet gaitpdb", "saturate": args.saturate,
                          "report": report}}, out / "screening.joblib")
    (out / "screening_report.txt").write_text(report + "\n", encoding="utf-8")
    print(f"saved {out / 'screening.joblib'}")


if __name__ == "__main__":
    main()
