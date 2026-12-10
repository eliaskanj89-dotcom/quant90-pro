"""Second-stage models fitted only on earlier out-of-sample predictions.

For prediction month t, the stacker is trained on the first-stage predictions and outcomes of
months < t (which were themselves out of sample). Nothing from month t or later is used. Fixed
design, no tuning on the test period:

* dc_calibrated   (independent):     multinomial logistic on log Dixon-Coles probabilities
* ensemble_indep  (independent):     multinomial logistic on log Dixon-Coles + log Elo probabilities
* blend_market    (market_informed): multinomial logistic on log Dixon-Coles + log Pinnacle pre-match
                                     probabilities. Compared against the market, not presented as
                                     independent.
"""
from __future__ import annotations

import numpy as np
from sklearn.linear_model import LogisticRegression

STACKS = {
    "dc_calibrated": (("dixon_coles",), "independent"),
    "ensemble_indep": (("dixon_coles", "elo_logit"), "independent"),
    "blend_market": (("dixon_coles", "market_pre"), "market_informed"),
}
MIN_TRAIN = 1000


def _features(preds: dict, names, idx) -> np.ndarray:
    return np.hstack([np.log(np.clip(preds[n][idx], 1e-6, 1.0)) for n in names])


def stack(preds: dict[str, np.ndarray], y: np.ndarray, months: np.ndarray) -> dict[str, np.ndarray]:
    out = {}
    order = sorted(set(months))
    for name, (inputs, _family) in STACKS.items():
        if not all(n in preds for n in inputs):
            continue
        P = np.full((len(y), 3), np.nan)
        ok = np.all([np.isfinite(preds[n]).all(axis=1) for n in inputs], axis=0)
        for mth in order:
            tr = np.flatnonzero(ok & (months < mth))
            te = np.flatnonzero(ok & (months == mth))
            if len(tr) < MIN_TRAIN or not len(te):
                continue
            m = LogisticRegression(max_iter=2000).fit(_features(preds, inputs, tr), y[tr])
            Q = np.zeros((len(te), 3))
            Q[:, m.classes_] = m.predict_proba(_features(preds, inputs, te))
            P[te] = Q
        out[name] = P
    return out
