"""
Biometric Engine — Analyse comportementale passive
Détecte les bots via l'analyse de :
  - Cadence de frappe (dwell time, flight time)
  - Mouvements de souris (vitesse, régularité, courbes)
  - Clics (timing, position)
  - Scroll (vélocité, patterns)
"""
import numpy as np
from datetime import datetime, timezone
from typing import Optional
import structlog

log = structlog.get_logger()


# ── Extracteur de features ────────────────────────────────────────────────────

class BiometricFeatureExtractor:
    """
    Extrait 15 features comportementales à partir des événements bruts.
    Ces features alimentent le modèle de détection de bot.
    """

    def extract(self, keystrokes: list, mouse_moves: list,
                mouse_clicks: list, scrolls: list) -> Optional[np.ndarray]:
        features = {}

        # ── Features clavier ─────────────────────────────────────────────────
        if len(keystrokes) >= 3:
            dwell_times = [k["dwell_ms"] for k in keystrokes if k.get("dwell_ms") is not None]
            flight_times = [k["flight_ms"] for k in keystrokes
                            if k.get("flight_ms") is not None]

            features["keystroke_dwell_mean"] = float(np.mean(dwell_times)) if dwell_times else 80.0
            features["keystroke_dwell_std"] = float(np.std(dwell_times)) if len(dwell_times) > 1 else 0.0
            features["keystroke_flight_mean"] = float(np.mean(flight_times)) if flight_times else 120.0
            features["keystroke_flight_std"] = float(np.std(flight_times)) if len(flight_times) > 1 else 0.0
            # Régularité : un bot a une std très faible (frappe parfaitement régulière)
            features["keystroke_regularity"] = (
                1.0 / (1.0 + features["keystroke_dwell_std"])
            )
        else:
            features["keystroke_dwell_mean"] = 80.0
            features["keystroke_dwell_std"] = 20.0
            features["keystroke_flight_mean"] = 120.0
            features["keystroke_flight_std"] = 30.0
            features["keystroke_regularity"] = 0.5

        # ── Features souris — mouvements ─────────────────────────────────────
        if len(mouse_moves) >= 5:
            speeds = [m["speed_px_ms"] for m in mouse_moves if m.get("speed_px_ms") is not None]
            angles = [m["angle_deg"] for m in mouse_moves if m.get("angle_deg") is not None]

            features["mouse_speed_mean"] = float(np.mean(speeds)) if speeds else 1.0
            features["mouse_speed_std"] = float(np.std(speeds)) if len(speeds) > 1 else 0.0

            # Linéarité : un bot se déplace en ligne droite (changements d'angle faibles)
            if len(angles) > 1:
                angle_changes = np.abs(np.diff(angles))
                features["mouse_linearity"] = float(np.mean(angle_changes))
            else:
                features["mouse_linearity"] = 45.0

            # Accélération — un humain a des variations d'accélération naturelles
            if len(speeds) > 2:
                accels = np.abs(np.diff(speeds))
                features["mouse_accel_std"] = float(np.std(accels))
            else:
                features["mouse_accel_std"] = 0.5
        else:
            features["mouse_speed_mean"] = 1.0
            features["mouse_speed_std"] = 0.5
            features["mouse_linearity"] = 45.0
            features["mouse_accel_std"] = 0.5

        # ── Features souris — clics ───────────────────────────────────────────
        if len(mouse_clicks) >= 2:
            inter_click_times = [
                c["time_since_last_click_ms"] for c in mouse_clicks
                if c.get("time_since_last_click_ms") is not None
            ]
            features["click_interval_mean"] = float(np.mean(inter_click_times)) if inter_click_times else 500.0
            features["click_interval_std"] = float(np.std(inter_click_times)) if len(inter_click_times) > 1 else 0.0

            # Précision des clics : un bot clique exactement au même point
            xs = [c["x"] for c in mouse_clicks]
            ys = [c["y"] for c in mouse_clicks]
            features["click_position_variance"] = float(np.var(xs) + np.var(ys))
        else:
            features["click_interval_mean"] = 500.0
            features["click_interval_std"] = 100.0
            features["click_position_variance"] = 1000.0

        # ── Features scroll ───────────────────────────────────────────────────
        if len(scrolls) >= 3:
            scroll_speeds = [s["speed"] for s in scrolls if s.get("speed") is not None]
            features["scroll_speed_mean"] = float(np.mean(scroll_speeds)) if scroll_speeds else 2.0
            features["scroll_speed_std"] = float(np.std(scroll_speeds)) if len(scroll_speeds) > 1 else 0.0
            # Un bot scroll à vitesse parfaitement constante
            features["scroll_regularity"] = 1.0 / (1.0 + features["scroll_speed_std"])
        else:
            features["scroll_speed_mean"] = 2.0
            features["scroll_speed_std"] = 1.0
            features["scroll_regularity"] = 0.5

        # Retourner le vecteur dans un ordre fixe
        feature_order = [
            "keystroke_dwell_mean", "keystroke_dwell_std",
            "keystroke_flight_mean", "keystroke_flight_std",
            "keystroke_regularity",
            "mouse_speed_mean", "mouse_speed_std",
            "mouse_linearity", "mouse_accel_std",
            "click_interval_mean", "click_interval_std",
            "click_position_variance",
            "scroll_speed_mean", "scroll_speed_std",
            "scroll_regularity",
        ]
        return np.array([[features[f] for f in feature_order]]), features


# ── Modèle de détection bot ────────────────────────────────────────────────────

class BotDetector:
    """
    Détecteur de bot basé sur des règles heuristiques + isolation forest.
    Fonctionne sans entraînement préalable grâce aux règles, et s'améliore
    progressivement avec IsolationForest sur les données accumulées.
    """

    def __init__(self):
        self.extractor = BiometricFeatureExtractor()
        self.isolation_forest = None
        self._init_isolation_forest()

    def _init_isolation_forest(self):
        """Crée un IsolationForest entraîné sur des données synthétiques."""
        from sklearn.ensemble import IsolationForest

        # Données synthétiques : humains vs bots
        rng = np.random.default_rng(42)

        # Humains : dwell ~80ms ±25ms, flight ~120ms ±40ms, mouvements naturels
        n_human = 500
        human_data = np.column_stack([
            rng.normal(80, 25, n_human),    # keystroke_dwell_mean
            rng.normal(22, 8, n_human),     # keystroke_dwell_std
            rng.normal(120, 40, n_human),   # keystroke_flight_mean
            rng.normal(35, 12, n_human),    # keystroke_flight_std
            rng.beta(3, 5, n_human),        # keystroke_regularity (faible)
            rng.normal(2.5, 1.2, n_human),  # mouse_speed_mean
            rng.normal(1.0, 0.4, n_human),  # mouse_speed_std
            rng.normal(45, 20, n_human),    # mouse_linearity (angles variés)
            rng.normal(0.8, 0.3, n_human),  # mouse_accel_std
            rng.normal(500, 200, n_human),  # click_interval_mean
            rng.normal(150, 60, n_human),   # click_interval_std
            rng.normal(5000, 3000, n_human),# click_position_variance
            rng.normal(3.0, 1.5, n_human),  # scroll_speed_mean
            rng.normal(1.2, 0.5, n_human),  # scroll_speed_std
            rng.beta(2, 5, n_human),        # scroll_regularity (faible)
        ])

        # Bots : très réguliers, rapides, linéaires
        n_bot = 100
        bot_data = np.column_stack([
            rng.normal(50, 2, n_bot),       # dwell très court et régulier
            rng.normal(1, 0.5, n_bot),      # std très faible
            rng.normal(80, 3, n_bot),       # flight régulier
            rng.normal(1, 0.3, n_bot),      # std très faible
            rng.beta(8, 2, n_bot),          # régularité très haute
            rng.normal(10, 0.5, n_bot),     # vitesse souris constante élevée
            rng.normal(0.1, 0.05, n_bot),   # std très faible
            rng.normal(2, 1, n_bot),        # mouvements très linéaires
            rng.normal(0.05, 0.02, n_bot),  # accélération quasi nulle
            rng.normal(200, 5, n_bot),      # clics rapides et réguliers
            rng.normal(5, 2, n_bot),        # std très faible
            rng.normal(10, 5, n_bot),       # clics au même endroit
            rng.normal(20, 1, n_bot),       # scroll très rapide
            rng.normal(0.5, 0.1, n_bot),    # scroll régulier
            rng.beta(9, 1, n_bot),          # régularité maximale
        ])

        # IsolationForest entraîné principalement sur les humains
        training_data = np.vstack([human_data, bot_data])
        self.isolation_forest = IsolationForest(
            contamination=0.15,
            n_estimators=100,
            random_state=42,
        )
        self.isolation_forest.fit(training_data)
        log.info("bot_detector_isolation_forest_ready")

    def score(self, keystrokes: list, mouse_moves: list,
              mouse_clicks: list, scrolls: list) -> dict:
        """
        Calcule le score bot (0 = humain, 1 = bot).
        Combine règles heuristiques + IsolationForest.
        """
        total_events = len(keystrokes) + len(mouse_moves) + len(mouse_clicks) + len(scrolls)
        X, raw_features = self.extractor.extract(keystrokes, mouse_moves, mouse_clicks, scrolls)

        # ── Score heuristique ─────────────────────────────────────────────────
        heuristic_score = 0.0
        signals = {}

        # 1. Frappe trop régulière (std < 5ms)
        if raw_features["keystroke_dwell_std"] < 5.0 and len(keystrokes) >= 5:
            heuristic_score += 0.30
            signals["keystroke_too_regular"] = {
                "value": round(raw_features["keystroke_dwell_std"], 2),
                "threshold": 5.0,
                "weight": 0.30,
            }

        # 2. Vitesse souris irréelle (> 8 px/ms)
        if raw_features["mouse_speed_mean"] > 8.0 and len(mouse_moves) >= 5:
            heuristic_score += 0.25
            signals["mouse_speed_superhuman"] = {
                "value": round(raw_features["mouse_speed_mean"], 2),
                "threshold": 8.0,
                "weight": 0.25,
            }

        # 3. Souris trop linéaire (changements d'angle < 5°)
        if raw_features["mouse_linearity"] < 5.0 and len(mouse_moves) >= 10:
            heuristic_score += 0.20
            signals["mouse_too_linear"] = {
                "value": round(raw_features["mouse_linearity"], 2),
                "threshold": 5.0,
                "weight": 0.20,
            }

        # 4. Clics trop précis (variance position < 20)
        if raw_features["click_position_variance"] < 20.0 and len(mouse_clicks) >= 3:
            heuristic_score += 0.15
            signals["clicks_too_precise"] = {
                "value": round(raw_features["click_position_variance"], 2),
                "threshold": 20.0,
                "weight": 0.15,
            }

        # 5. Scroll parfaitement régulier
        if raw_features["scroll_regularity"] > 0.95 and len(scrolls) >= 5:
            heuristic_score += 0.15
            signals["scroll_robotic"] = {
                "value": round(raw_features["scroll_regularity"], 3),
                "threshold": 0.95,
                "weight": 0.15,
            }

        # 6. Aucune interaction souris (bot API pur)
        if len(mouse_moves) == 0 and len(mouse_clicks) == 0 and total_events > 20:
            heuristic_score += 0.35
            signals["no_mouse_activity"] = {
                "value": 0,
                "threshold": 1,
                "weight": 0.35,
            }

        heuristic_score = min(1.0, heuristic_score)

        # ── Score IsolationForest ─────────────────────────────────────────────
        if_score = 0.0
        if self.isolation_forest is not None:
            try:
                # decision_function : négatif = anomalie (bot)
                raw_score = self.isolation_forest.decision_function(X)[0]
                # Normaliser : [-0.5, 0.5] → [0, 1] inversé
                if_score = float(np.clip(0.5 - raw_score, 0.0, 1.0))
            except Exception as e:
                log.warning("isolation_forest_score_failed", error=str(e))

        # ── Score final : moyenne pondérée ────────────────────────────────────
        # Heuristique a plus de poids si assez d'événements
        if total_events >= 20:
            final_score = 0.6 * heuristic_score + 0.4 * if_score
        else:
            # Pas assez de données → score prudent, poids IF plus fort
            final_score = 0.3 * heuristic_score + 0.7 * if_score

        final_score = round(min(1.0, final_score), 4)
        confidence = min(1.0, total_events / 50.0)  # Confiance croît avec les events

        return {
            "bot_score": final_score,
            "heuristic_score": round(heuristic_score, 4),
            "isolation_forest_score": round(if_score, 4),
            "confidence": round(confidence, 3),
            "signals": signals,
            "events_analyzed": total_events,
        }
