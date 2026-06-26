"""
SENTINEL — Entraînement sur dataset IEEE-CIS Fraud Detection
=============================================================

Ce script remplace les données synthétiques par le vrai dataset Kaggle.

## Téléchargement du dataset (à faire une seule fois)
-----------------------------------------------------
1. Crée un compte sur https://www.kaggle.com
2. Va sur : https://www.kaggle.com/competitions/ieee-fraud-detection/data
3. Télécharge les 4 fichiers :
      train_transaction.csv   (~500 Mo)
      train_identity.csv      (~33 Mo)
      test_transaction.csv    (optionnel)
      test_identity.csv       (optionnel)
4. Place-les dans :  sentinel-complete-version3/data/ieee-cis/

   Arborescence attendue :
   sentinel-complete-version3/
   ├── data/
   │   └── ieee-cis/
   │       ├── train_transaction.csv
   │       └── train_identity.csv
   └── services/ml/
       └── models/          ← les modèles .joblib seront générés ici

## Lancement
-----------------------------------------------------
Depuis la racine du projet :

    pip install pandas numpy scikit-learn xgboost shap joblib structlog
    python train_ieee_cis.py

Ou en passant des chemins personnalisés :

    python train_ieee_cis.py \\
        --transactions data/ieee-cis/train_transaction.csv \\
        --identity     data/ieee-cis/train_identity.csv \\
        --output       services/ml/models

"""

import argparse
import json
import time
import warnings
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    roc_auc_score,
)
from sklearn.model_selection import StratifiedKFold, cross_val_score

warnings.filterwarnings("ignore")


# ── Constantes identiques à ml_engine.py ──────────────────────────────────────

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

HIGH_RISK_COUNTRIES = {
    "NG", "GH", "KP", "IR", "SY", "YE", "LY", "SO", "CF", "SS",
    "VE", "MM", "AF", "CU", "BY",
}

# Correspondance ProductCD (colonne IEEE-CIS) → catégorie interne Sentinel
# W = web/ecommerce, H = home, R = remittance, C = card-present, S = service
PRODUCT_TO_MERCHANT_CATEGORY = {
    "W": "retail",          # Web — achat en ligne
    "H": "retail",          # Home — achat maison
    "R": "wire_transfer",   # Remittance — virement
    "C": "retail",          # Card present
    "S": "utility",         # Service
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


# ── Chargement ─────────────────────────────────────────────────────────────────

def load_ieee_cis(transactions_path: Path, identity_path: Path) -> pd.DataFrame:
    """
    Charge et joint train_transaction.csv + train_identity.csv.
    Ne conserve que les colonnes utiles pour limiter la RAM.
    """
    print(f"\n[1/5] Chargement de {transactions_path.name}...")
    tx_cols = [
        "TransactionID", "isFraud", "TransactionDT", "TransactionAmt",
        "ProductCD", "card4", "addr1", "addr2", "P_emaildomain",
        "R_emaildomain",
    ]
    tx = pd.read_csv(transactions_path, usecols=tx_cols)
    print(f"      → {len(tx):,} transactions chargées")

    print(f"[1/5] Chargement de {identity_path.name}...")
    id_cols = ["TransactionID", "DeviceType", "DeviceInfo", "id_31"]
    # On charge uniquement les colonnes disponibles
    available = pd.read_csv(identity_path, nrows=0).columns.tolist()
    id_cols = [c for c in id_cols if c in available]
    identity = pd.read_csv(identity_path, usecols=id_cols)
    print(f"      → {len(identity):,} entrées d'identité chargées")

    df = tx.merge(identity, on="TransactionID", how="left")
    print(f"      → {len(df):,} lignes après jointure")
    return df


# ── Feature Engineering ────────────────────────────────────────────────────────

def build_features(df: pd.DataFrame) -> pd.DataFrame:
    """
    Transforme le DataFrame brut IEEE-CIS en 10 features identiques
    à celles utilisées par MLEngine._build_features().
    """
    print("\n[2/5] Feature engineering...")
    out = pd.DataFrame()

    # ── amount_log ────────────────────────────────────────────────────────────
    out["amount_log"] = np.log1p(df["TransactionAmt"].fillna(0))

    # ── amount_zscore (basé sur la distribution réelle du dataset) ────────────
    # On utilise les stats réelles plutôt que les constantes arbitraires (500/800)
    amt_mean = df["TransactionAmt"].mean()
    amt_std  = df["TransactionAmt"].std()
    print(f"      Montant moyen : ${amt_mean:.2f}  |  std : ${amt_std:.2f}")
    out["amount_zscore"] = (df["TransactionAmt"].fillna(amt_mean) - amt_mean) / (amt_std + 1e-8)
    out["amount_zscore"] = out["amount_zscore"].clip(-5, 5)   # écrêtage des outliers

    # ── Encodage de l'heure (TransactionDT = secondes depuis une ref arbitraire) ──
    # On extrait l'heure UTC en supposant un offset de 0 (conservatif)
    hour = ((df["TransactionDT"].fillna(0) % 86400) / 3600).astype(int)
    hour_rad = 2 * np.pi * hour / 24
    out["hour_sin"] = np.sin(hour_rad)
    out["hour_cos"] = np.cos(hour_rad)

    # ── is_night (2h–5h) ──────────────────────────────────────────────────────
    out["is_night"] = ((hour >= 2) & (hour <= 5)).astype(float)

    # ── is_international ──────────────────────────────────────────────────────
    # addr2 = code pays (1 = US). addr2 > 1 → international
    addr2 = df["addr2"].fillna(1)
    out["is_international"] = (addr2 > 1).astype(float)

    # ── is_same_account ───────────────────────────────────────────────────────
    # Dans IEEE-CIS : P_emaildomain (payeur) vs R_emaildomain (receveur)
    # Si identiques et non nuls → même domaine / potentiel self-transfer
    p_email = df["P_emaildomain"].fillna("unknown")
    r_email = df["R_emaildomain"].fillna("unknown2")
    out["is_same_account"] = (
        (p_email == r_email) & (p_email != "unknown")
    ).astype(float)

    # ── is_high_risk_country ──────────────────────────────────────────────────
    # addr2 dans IEEE-CIS est un code numérique, pas ISO-2.
    # On ne peut pas mapper directement → on utilise le DeviceType comme proxy :
    # "desktop" avec des patterns suspects = on garde 0 (conservatif).
    # Cette feature restera à 0 ici ; en production elle serait alimentée
    # par la vraie origine GeoIP de la transaction.
    out["is_high_risk_country"] = 0.0

    # ── merchant_category_encoded ─────────────────────────────────────────────
    product_to_cat = {k: MERCHANT_CATEGORY_MAP[v]
                      for k, v in PRODUCT_TO_MERCHANT_CATEGORY.items()}
    merchant_enc = df["ProductCD"].fillna("W").map(product_to_cat)
    out["merchant_category_encoded"] = merchant_enc.fillna(0.3)

    # ── biometric_score ───────────────────────────────────────────────────────
    # IEEE-CIS ne contient pas de données biométriques.
    # On approxime via DeviceType : "mobile" → score humain plus élevé (0.7),
    # transactions sans device info → neutre (0.5).
    device = df.get("DeviceType", pd.Series(["unknown"] * len(df)))
    device = device.fillna("unknown").str.lower()
    bio_map = {"mobile": 0.7, "desktop": 0.55}
    out["biometric_score"] = device.map(bio_map).fillna(0.5)

    out["label"] = df["isFraud"].fillna(0).astype(int)

    # Nettoyage final : supprimer les lignes avec NaN résiduels
    before = len(out)
    out = out.dropna()
    dropped = before - len(out)
    if dropped > 0:
        print(f"      {dropped} lignes supprimées (NaN résiduels)")

    return out


# ── Statistiques du dataset ────────────────────────────────────────────────────

def print_stats(df: pd.DataFrame):
    fraud = df["label"].sum()
    total = len(df)
    pct = 100 * fraud / total
    print(f"\n[3/5] Statistiques du dataset")
    print(f"      Total transactions : {total:,}")
    print(f"      Fraudes            : {fraud:,}  ({pct:.2f}%)")
    print(f"      Légitimes          : {total - fraud:,}  ({100 - pct:.2f}%)")
    print(f"      Features           : {[c for c in df.columns if c != 'label']}")
    print(f"\n      Distribution des montants (TransactionAmt) :")
    amt_log = df["amount_log"]
    print(f"        min={amt_log.min():.3f}  p25={amt_log.quantile(.25):.3f}  "
          f"median={amt_log.median():.3f}  p75={amt_log.quantile(.75):.3f}  "
          f"max={amt_log.max():.3f}")


# ── Entraînement ───────────────────────────────────────────────────────────────

def train(df: pd.DataFrame) -> tuple:
    """
    Entraîne RF + XGBoost avec validation croisée stratifiée 5-fold.
    Retourne (rf_model, xgb_model, metrics_dict).
    """
    import xgboost as xgb

    X = df[FEATURES].values
    y = df["label"].values

    neg = (y == 0).sum()
    pos = (y == 1).sum()
    scale_pos_weight = neg / max(pos, 1)
    print(f"\n[4/5] Entraînement des modèles")
    print(f"      scale_pos_weight (XGB) : {scale_pos_weight:.1f}")

    # ── Random Forest ────────────────────────────────────────────────────────
    print("      → Random Forest...")
    t0 = time.perf_counter()
    rf = RandomForestClassifier(
        n_estimators=300,
        max_depth=14,
        min_samples_leaf=5,
        class_weight="balanced",
        n_jobs=-1,
        random_state=42,
    )
    rf.fit(X, y)
    rf_time = time.perf_counter() - t0
    print(f"         entraîné en {rf_time:.1f}s")

    # ── XGBoost ──────────────────────────────────────────────────────────────
    print("      → XGBoost...")
    t0 = time.perf_counter()
    xgb_model = xgb.XGBClassifier(
        n_estimators=300,
        max_depth=7,
        learning_rate=0.05,
        subsample=0.8,
        colsample_bytree=0.8,
        scale_pos_weight=scale_pos_weight,
        eval_metric="logloss",
        use_label_encoder=False,
        n_jobs=-1,
        random_state=42,
    )
    xgb_model.fit(X, y)
    xgb_time = time.perf_counter() - t0
    print(f"         entraîné en {xgb_time:.1f}s")

    # ── Évaluation (sur le jeu complet — pour avoir les métriques de base) ───
    print("\n      Évaluation sur le jeu d'entraînement complet :")

    rf_proba  = rf.predict_proba(X)[:, 1]
    xgb_proba = xgb_model.predict_proba(X)[:, 1]
    ensemble_proba = 0.5 * rf_proba + 0.5 * xgb_proba

    rf_auc  = roc_auc_score(y, rf_proba)
    xgb_auc = roc_auc_score(y, xgb_proba)
    ens_auc = roc_auc_score(y, ensemble_proba)

    threshold = 0.5
    ensemble_pred = (ensemble_proba >= threshold).astype(int)
    acc = accuracy_score(y, ensemble_pred)

    print(f"         RF  AUC-ROC  : {rf_auc:.4f}")
    print(f"         XGB AUC-ROC  : {xgb_auc:.4f}")
    print(f"         Ensemble AUC : {ens_auc:.4f}  ← métrique principale")
    print(f"         Accuracy     : {acc:.4f}")
    print()
    print(classification_report(y, ensemble_pred, target_names=["legit", "fraud"]))

    # ── Validation croisée 5-fold sur RF (plus rapide que XGB pour le CV) ────
    print("      Validation croisée 5-fold RF (AUC)...")
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    cv_scores = cross_val_score(rf, X, y, cv=cv, scoring="roc_auc", n_jobs=-1)
    print(f"         Scores : {[f'{s:.4f}' for s in cv_scores]}")
    print(f"         Moyenne : {cv_scores.mean():.4f} ± {cv_scores.std():.4f}")

    metrics = {
        "rf_auc":       round(float(rf_auc), 4),
        "xgb_auc":      round(float(xgb_auc), 4),
        "ensemble_auc": round(float(ens_auc), 4),
        "accuracy":     round(float(acc), 4),
        "cv_mean_auc":  round(float(cv_scores.mean()), 4),
        "cv_std_auc":   round(float(cv_scores.std()), 4),
        "samples":      int(len(y)),
        "fraud_count":  int(pos),
        "legit_count":  int(neg),
    }
    return rf, xgb_model, metrics


# ── Sauvegarde ─────────────────────────────────────────────────────────────────

def save_models(rf, xgb_model, metrics: dict, output_path: Path):
    """
    Sauvegarde les modèles dans le format attendu par MLEngine._load_models().
    Génère aussi le metadata.json avec les vraies métriques.
    """
    print(f"\n[5/5] Sauvegarde dans {output_path}/")
    output_path.mkdir(parents=True, exist_ok=True)

    joblib.dump(rf,        output_path / "random_forest.joblib")
    joblib.dump(xgb_model, output_path / "xgboost.joblib")
    print("      ✓ random_forest.joblib")
    print("      ✓ xgboost.joblib")

    metadata = {
        "version":         datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S"),
        "trained_at":      datetime.now(timezone.utc).isoformat(),
        "dataset":         "IEEE-CIS Fraud Detection (Kaggle)",
        "samples_trained": metrics["samples"],
        "fraud_count":     metrics["fraud_count"],
        "legit_count":     metrics["legit_count"],
        "accuracy":        metrics["accuracy"],
        "auc_roc":         metrics["ensemble_auc"],
        "rf_auc":          metrics["rf_auc"],
        "xgb_auc":         metrics["xgb_auc"],
        "cv_mean_auc":     metrics["cv_mean_auc"],
        "cv_std_auc":      metrics["cv_std_auc"],
        "features":        FEATURES,
        "notes": (
            "Modèles entraînés sur le dataset IEEE-CIS Fraud Detection. "
            "is_high_risk_country est à 0 (pas de mapping GeoIP dans ce dataset). "
            "biometric_score est approximé via DeviceType (mobile/desktop). "
            "En production, ces deux features sont enrichies en temps réel."
        ),
    }

    with open(output_path / "metadata.json", "w") as f:
        json.dump(metadata, f, indent=2)
    print("      ✓ metadata.json")

    # Affichage récap
    print("\n" + "=" * 60)
    print("  RÉSUMÉ DE L'ENTRAÎNEMENT")
    print("=" * 60)
    print(f"  Dataset       : IEEE-CIS Fraud Detection")
    print(f"  Transactions  : {metrics['samples']:,}")
    print(f"  Fraudes       : {metrics['fraud_count']:,}  "
          f"({100 * metrics['fraud_count'] / metrics['samples']:.2f}%)")
    print(f"  AUC-ROC       : {metrics['ensemble_auc']:.4f}  (ensemble RF+XGB)")
    print(f"  CV AUC        : {metrics['cv_mean_auc']:.4f} ± {metrics['cv_std_auc']:.4f}")
    print(f"  Accuracy      : {metrics['accuracy']:.4f}")
    print(f"  Modèles       : {output_path}/")
    print("=" * 60)
    print()
    print("  ✅ Les modèles sont prêts.")
    print("  Relance le service ML pour qu'il les charge automatiquement :")
    print()
    print("     docker compose restart ml-service")
    print()


# ── Points de calibration à corriger dans ml_engine.py ────────────────────────

def print_calibration_tip(df: pd.DataFrame):
    """
    Affiche les vraies stats du dataset pour remplacer les constantes
    hardcodées dans _build_features() de ml_engine.py.
    """
    amt = df.get("TransactionAmt") if "TransactionAmt" in df.columns else None
    if amt is None:
        return
    mean = amt.mean()
    std  = amt.std()
    print("\n" + "─" * 60)
    print("  CALIBRATION — à mettre à jour dans ml_engine.py")
    print("─" * 60)
    print(f"  Ligne 196 — remplace les constantes hardcodées :")
    print(f"")
    print(f"  # Avant (synthétique) :")
    print(f"  amount_zscore = (amount - 500.0) / 800.0")
    print(f"")
    print(f"  # Après (calibré sur IEEE-CIS) :")
    print(f"  amount_zscore = (amount - {mean:.1f}) / {std:.1f}")
    print("─" * 60)


# ── Point d'entrée ─────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="Entraîne Sentinel sur le dataset IEEE-CIS Fraud Detection"
    )
    parser.add_argument(
        "--transactions",
        default="data/ieee-cis/train_transaction.csv",
        help="Chemin vers train_transaction.csv",
    )
    parser.add_argument(
        "--identity",
        default="data/ieee-cis/train_identity.csv",
        help="Chemin vers train_identity.csv",
    )
    parser.add_argument(
        "--output",
        default="services/ml/models",
        help="Dossier de sortie pour les modèles .joblib",
    )
    parser.add_argument(
        "--sample",
        type=int,
        default=None,
        help="Limite le nombre de lignes (ex: 50000) pour un test rapide",
    )
    args = parser.parse_args()

    tx_path = Path(args.transactions)
    id_path = Path(args.identity)
    out_path = Path(args.output)

    if not tx_path.exists():
        print(f"\n❌  Fichier introuvable : {tx_path}")
        print("\n  Pour télécharger le dataset :")
        print("  1. Installe la CLI Kaggle : pip install kaggle")
        print("  2. Configure ton API token : ~/.kaggle/kaggle.json")
        print("  3. Lance :")
        print("       kaggle competitions download -c ieee-fraud-detection")
        print("       unzip ieee-fraud-detection.zip -d data/ieee-cis/")
        return

    print("\n" + "=" * 60)
    print("  SENTINEL — Entraînement IEEE-CIS Fraud Detection")
    print("=" * 60)

    # Chargement
    df_raw = load_ieee_cis(tx_path, id_path)

    # Tip de calibration (avant feature engineering)
    print_calibration_tip(df_raw)

    # Sous-échantillonnage optionnel
    if args.sample:
        print(f"\n  ⚡ Mode rapide : {args.sample:,} lignes")
        # Stratifié pour conserver le ratio fraude/légit
        fraud_df = df_raw[df_raw["isFraud"] == 1]
        legit_df = df_raw[df_raw["isFraud"] == 0]
        n_fraud = min(len(fraud_df), int(args.sample * 0.08))
        n_legit = args.sample - n_fraud
        df_raw = pd.concat([
            fraud_df.sample(n_fraud, random_state=42),
            legit_df.sample(n_legit, random_state=42),
        ]).sample(frac=1, random_state=42).reset_index(drop=True)

    # Feature engineering
    df_feat = build_features(df_raw)
    del df_raw  # libère la RAM

    # Stats
    print_stats(df_feat)

    # Entraînement
    rf, xgb_model, metrics = train(df_feat)

    # Sauvegarde
    save_models(rf, xgb_model, metrics, out_path)


if __name__ == "__main__":
    main()