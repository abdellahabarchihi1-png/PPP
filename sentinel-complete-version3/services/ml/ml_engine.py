"""
ML Engine — Random Forest + XGBoost + SHAP
Entraînement, prédiction, explicabilité
"""
import os
import json
import time
import joblib
import numpy as np
import pandas as pd
from pathlib import Path
from datetime import datetime, timezone
from typing import Optional

import structlog

log = structlog.get_logger()

# Features utilisées par les modèles
FEATURES = [
    "amount_log",
    "amount_zscore",
    "hour_sin",
    "hour_cos",
    "is_international",
    "is_same_account",
    "is_night",
    "is_high_risk_country",
    "merchant_category_encoded",
    "biometric_score",
]

FEATURE_DESCRIPTIONS = {
    "amount_log": "Montant (log)",
    "amount_zscore": "Écart montant vs moyenne client",
    "hour_sin": "Heure cyclique (sin)",
    "hour_cos": "Heure cyclique (cos)",
    "is_international": "Transaction internationale",
    "is_same_account": "Compte source = destination",
    "is_night": "Heure inhabituelle (2h-5h UTC)",
    "is_high_risk_country": "Pays à risque élevé",
    "merchant_category_encoded": "Catégorie marchande",
    "biometric_score": "Score biométrique bot-detection",
}

HIGH_RISK_COUNTRIES = {
    "NG", "GH", "KP", "IR", "SY", "YE", "LY", "SO", "CF", "SS",
    "VE", "MM", "AF", "CU", "BY",
}

MERCHANT_CATEGORY_MAP = {
    "gambling": 0.8,
    "crypto": 0.7,
    "wire_transfer": 0.6,
    "jewelry": 0.5,
    "electronics": 0.4,
    "retail": 0.2,
    "food": 0.1,
    "utility": 0.05,
    None: 0.3,
}

# Calibration sur IEEE-CIS Fraud Detection (590 540 transactions réelles)
# Ces valeurs remplacent les constantes arbitraires (500 / 800) des données synthétiques.
# À affiner avec les valeurs exactes affichées par train_ieee_cis.py après le 1er run.
AMOUNT_MEAN = 135.0   # montant moyen réel en $
AMOUNT_STD  = 213.0   # écart-type réel en $


class MLEngine:
    def __init__(self, model_path: str, shap_enabled: bool = True):
        self.model_path = Path(model_path)
        self.model_path.mkdir(parents=True, exist_ok=True)
        self.shap_enabled = shap_enabled

        self.rf_model = None
        self.xgb_model = None
        self.rf_explainer = None
        self.xgb_explainer = None

        self.metadata = {
            "version": "0.0.0",
            "trained_at": None,
            "samples_trained": 0,
            "accuracy": 0.0,
            "auc_roc": 0.0,
            "features": FEATURES,
        }

        self._load_models()

    # ── Chargement ────────────────────────────────────────────────────────────

    def _load_models(self):
        rf_path = self.model_path / "random_forest.joblib"
        xgb_path = self.model_path / "xgboost.joblib"
        meta_path = self.model_path / "metadata.json"

        if rf_path.exists():
            self.rf_model = joblib.load(rf_path)
            log.info("random_forest_loaded")
        if xgb_path.exists():
            self.xgb_model = joblib.load(xgb_path)
            log.info("xgboost_loaded")
        if meta_path.exists():
            with open(meta_path) as f:
                self.metadata = json.load(f)

        # Créer modèles par défaut si absents
        if self.rf_model is None or self.xgb_model is None:
            log.warning("models_not_found_creating_defaults")
            self._create_default_models()

        # Initilaiser les explainers SHAP
        if self.shap_enabled and self.rf_model is not None:
            self._init_shap_explainers()

    def _create_default_models(self):
        """Crée et entraîne des modèles avec des données synthétiques."""
        from sklearn.ensemble import RandomForestClassifier
        import xgboost as xgb

        log.info("generating_synthetic_training_data")
        X, y = self._generate_synthetic_data(n_samples=5000)

        self.rf_model = RandomForestClassifier(
            n_estimators=200,
            max_depth=12,
            min_samples_leaf=5,
            class_weight="balanced",
            n_jobs=-1,
            random_state=42,
        )
        self.rf_model.fit(X, y)

        self.xgb_model = xgb.XGBClassifier(
            n_estimators=200,
            max_depth=6,
            learning_rate=0.05,
            subsample=0.8,
            colsample_bytree=0.8,
            scale_pos_weight=10,
            use_label_encoder=False,
            eval_metric="logloss",
            random_state=42,
        )
        self.xgb_model.fit(X, y)

        self._save_models(X, y)
        if self.shap_enabled:
            self._init_shap_explainers()

        log.info("default_models_created")

    def _init_shap_explainers(self):
        try:
            import shap
            self.rf_explainer = shap.TreeExplainer(self.rf_model)
            self.xgb_explainer = shap.TreeExplainer(self.xgb_model)
            log.info("shap_explainers_ready")
        except Exception as e:
            log.warning("shap_init_failed", error=str(e))
            self.shap_enabled = False

    def _save_models(self, X=None, y=None):
        from sklearn.metrics import accuracy_score, roc_auc_score

        joblib.dump(self.rf_model, self.model_path / "random_forest.joblib")
        joblib.dump(self.xgb_model, self.model_path / "xgboost.joblib")

        accuracy, auc = 0.0, 0.0
        if X is not None and y is not None:
            preds = self.rf_model.predict(X)
            proba = self.rf_model.predict_proba(X)[:, 1]
            accuracy = float(accuracy_score(y, preds))
            auc = float(roc_auc_score(y, proba))

        self.metadata.update({
            "version": datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S"),
            "trained_at": datetime.now(timezone.utc).isoformat(),
            "samples_trained": len(X) if X is not None else 0,
            "accuracy": round(accuracy, 4),
            "auc_roc": round(auc, 4),
            "features": FEATURES,
        })
        with open(self.model_path / "metadata.json", "w") as f:
            json.dump(self.metadata, f, indent=2)

    # ── Feature engineering ───────────────────────────────────────────────────

    def _build_features(self, amount: float, hour: int, country: str,
                        source: str, dest: str, merchant_cat: Optional[str],
                        biometric_score: Optional[float],
                        profile_mean: Optional[float] = None,
                        profile_std: Optional[float] = None) -> np.ndarray:
        amount_log = float(np.log1p(amount))

        # z-score : profil client (Redis, rolling 30j) si disponible,
        # sinon constantes globales calibrées sur IEEE-CIS.
        mean = profile_mean if profile_mean is not None else AMOUNT_MEAN
        std  = profile_std if (profile_std is not None and profile_std > 0) else AMOUNT_STD
        amount_zscore = float(np.clip((amount - mean) / std, -5.0, 5.0))

        hour_rad = 2 * np.pi * hour / 24
        hour_sin = float(np.sin(hour_rad))
        hour_cos = float(np.cos(hour_rad))

        is_international = 1.0 if country not in {"FR", "MA", "DZ", "TN"} else 0.0
        is_same_account = 1.0 if source == dest else 0.0
        is_night = 1.0 if 2 <= hour <= 5 else 0.0
        is_high_risk = 1.0 if country.upper() in HIGH_RISK_COUNTRIES else 0.0
        merchant_enc = float(MERCHANT_CATEGORY_MAP.get(merchant_cat, 0.3))
        bio = float(biometric_score) if biometric_score is not None else 0.5

        return np.array([[
            amount_log, amount_zscore, hour_sin, hour_cos,
            is_international, is_same_account, is_night,
            is_high_risk, merchant_enc, bio,
        ]])

    # ── Prédiction ────────────────────────────────────────────────────────────

    def predict(self, transaction_id: str, amount: float, hour: int,
                country: str, source: str, dest: str,
                merchant_cat: Optional[str] = None,
                biometric_score: Optional[float] = None,
                profile_mean: Optional[float] = None,
                profile_std: Optional[float] = None) -> dict:
        t0 = time.perf_counter()

        X = self._build_features(amount, hour, country, source, dest,
                                  merchant_cat, biometric_score,
                                  profile_mean, profile_std)

        # Ensemble RF + XGB (moyenne pondérée)
        rf_proba = float(self.rf_model.predict_proba(X)[0, 1])
        xgb_proba = float(self.xgb_model.predict_proba(X)[0, 1])
        fraud_score = round(0.5 * rf_proba + 0.5 * xgb_proba, 4)

        risk_level = self._score_to_risk(fraud_score)

        # SHAP
        shap_explanations = []
        if self.shap_enabled and self.rf_explainer is not None:
            shap_explanations = self._explain(X, fraud_score)

        elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)

        return {
            "transaction_id": transaction_id,
            "fraud_score": fraud_score,
            "risk_level": risk_level,
            "model_used": "ensemble",
            "shap_explanations": shap_explanations,
            "prediction_ms": elapsed_ms,
            "predicted_at": datetime.now(timezone.utc).isoformat(),
        }

    def _score_to_risk(self, score: float) -> str:
        if score >= 0.90:
            return "critical"
        if score >= 0.75:
            return "high"
        if score >= 0.40:
            return "medium"
        return "low"

    def _explain(self, X: np.ndarray, score: float) -> list[dict]:
        try:
            shap_values = self.rf_explainer.shap_values(X)
            # shap_values[1] = contributions pour la classe fraude
            contribs = shap_values[1][0] if isinstance(shap_values, list) else shap_values[0]
            explanations = []
            for i, feat in enumerate(FEATURES):
                contrib = float(contribs[i])
                explanations.append({
                    "feature": feat,
                    "value": float(X[0, i]),
                    "contribution": round(contrib, 4),
                    "description": FEATURE_DESCRIPTIONS.get(feat, feat),
                })
            # Trier par contribution absolue décroissante
            explanations.sort(key=lambda e: abs(e["contribution"]), reverse=True)
            return explanations[:5]  # Top 5 facteurs
        except Exception as e:
            log.warning("shap_explain_failed", error=str(e))
            return []

    # ── Réentraînement ────────────────────────────────────────────────────────

    async def retrain(self, db_session, min_samples: int = 1000) -> dict:
        """Réentraîne les modèles sur les transactions stockées en base."""
        from sklearn.ensemble import RandomForestClassifier
        from sklearn.model_selection import cross_val_score
        from sklearn.metrics import roc_auc_score
        import xgboost as xgb

        log.info("retrain_started")

        # Récupérer les transactions labellisées depuis PG
        result = await db_session.execute(
            """SELECT amount, hour_utc, country, source_account, destination_account,
                      merchant_category, biometric_score,
                      CASE WHEN status = 'blocked' THEN 1 ELSE 0 END as label
               FROM transactions
               WHERE status IN ('blocked', 'validated')
               LIMIT 50000"""
        )
        rows = result.fetchall()

        if len(rows) < min_samples:
            log.warning("retrain_not_enough_data", count=len(rows), min=min_samples)
            return {"status": "skipped", "reason": f"Only {len(rows)} samples (min: {min_samples})"}

        df = pd.DataFrame(rows, columns=[
            "amount", "hour_utc", "country", "source_account",
            "destination_account", "merchant_category", "biometric_score", "label"
        ])

        X_list, y_list = [], []
        for _, row in df.iterrows():
            feats = self._build_features(
                row["amount"], row["hour_utc"], row["country"],
                row["source_account"], row["destination_account"],
                row["merchant_category"], row["biometric_score"]
            )
            X_list.append(feats[0])
            y_list.append(row["label"])

        X = np.array(X_list)
        y = np.array(y_list)

        self.rf_model = RandomForestClassifier(
            n_estimators=300, max_depth=14,
            class_weight="balanced", n_jobs=-1, random_state=42
        )
        self.rf_model.fit(X, y)

        self.xgb_model = xgb.XGBClassifier(
            n_estimators=300, max_depth=7,
            learning_rate=0.03, subsample=0.8,
            scale_pos_weight=int(sum(y == 0) / max(1, sum(y == 1))),
            eval_metric="logloss", random_state=42
        )
        self.xgb_model.fit(X, y)

        self._save_models(X, y)
        if self.shap_enabled:
            self._init_shap_explainers()

        log.info("retrain_completed", samples=len(rows),
                 auc=self.metadata["auc_roc"])

        return {
            "status": "success",
            "samples_used": len(rows),
            "accuracy": self.metadata["accuracy"],
            "auc_roc": self.metadata["auc_roc"],
            "trained_at": self.metadata["trained_at"],
        }

    # ── Données synthétiques ──────────────────────────────────────────────────

    @staticmethod
    def _generate_synthetic_data(n_samples: int = 5000):
        """
        Génère un dataset synthétique pour l'entraînement des modèles ML.

        Args:
            n_samples (int): Le nombre total d'échantillons à générer.

        Returns:
            tuple[np.ndarray, np.ndarray]: Un tuple contenant X (features) et y (labels).
        """
        log.info("synthetic_data_generation_started", n_samples=n_samples)
        try:
            rng = np.random.default_rng(42)
            fraud_ratio = 0.08

            if n_samples <= 0:
                log.warning("synthetic_data_invalid_n_samples", n_samples=n_samples)
                return np.array([]).reshape(0, len(FEATURES)), np.array([])

            n_fraud = int(n_samples * fraud_ratio)
            n_legit = n_samples - n_fraud

            # Assurer au moins un échantillon par classe
            if n_fraud == 0 and n_samples > 0:
                n_fraud = 1
                n_legit = n_samples - 1
            if n_legit == 0 and n_samples > 0:
                n_legit = 1
                n_fraud = n_samples - 1

            def make_samples(n, fraud):
                if n <= 0:
                    return np.array([]).reshape(0, len(FEATURES)), np.array([])

                amounts = rng.lognormal(mean=5.5 if not fraud else 8.0, sigma=1.2, size=n)
                amount_z = np.clip((amounts - AMOUNT_MEAN) / AMOUNT_STD, -5.0, 5.0)

                hours = rng.integers(0, 24, size=n) if not fraud else rng.integers(1, 6, size=n)
                hour_sin = np.sin(2 * np.pi * hours / 24)
                hour_cos = np.cos(2 * np.pi * hours / 24)
                is_night = ((hours >= 2) & (hours <= 5)).astype(float) * (
                    rng.binomial(1, 0.3 if not fraud else 0.8, size=n)
                )

                is_intl = rng.binomial(1, 0.05 if not fraud else 0.6, size=n).astype(float)
                is_same = rng.binomial(1, 0.001 if not fraud else 0.15, size=n).astype(float)
                is_hrc  = rng.binomial(1, 0.02 if not fraud else 0.35, size=n).astype(float)
                merchant = rng.uniform(0.05, 0.4 if not fraud else 0.8, size=n)
                bio = rng.beta(8, 2, size=n) if not fraud else rng.beta(2, 8, size=n)

                X = np.column_stack([
                    np.log1p(amounts), amount_z,
                    hour_sin, hour_cos,
                    is_intl, is_same, is_night, is_hrc, merchant, bio
                ])
                y = np.full(n, int(fraud))
                return X, y

            X_legit, y_legit = make_samples(n_legit, fraud=False)
            X_fraud, y_fraud = make_samples(n_fraud, fraud=True)

            X = np.vstack([X_legit, X_fraud])
            y = np.concatenate([y_legit, y_fraud])

            if len(y) == 0:
                log.warning("synthetic_data_no_samples_generated", n_samples=n_samples)
                return np.array([]).reshape(0, len(FEATURES)), np.array([])

            idx = rng.permutation(len(y))
            X_final, y_final = X[idx], y[idx]

            log.info("synthetic_data_generation_completed",
                     n_samples=n_samples, n_fraud=n_fraud,
                     n_legit=n_legit, actual_total=len(y_final))
            return X_final, y_final

        except ValueError as ve:
            log.error("synthetic_data_value_error", n_samples=n_samples, error=str(ve))
            raise
        except TypeError as te:
            log.error("synthetic_data_type_error", n_samples=n_samples, error=str(te))
            raise
        except Exception as e:
            log.error("synthetic_data_unexpected_error", n_samples=n_samples, error=str(e))
            raise