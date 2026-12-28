"""
Modèle d'apprentissage léger (bandit linéaire) pour le bot IA par renforcement.
 
Python pur : aucun import Flask / Game. Les poids associent une clé de trait
stable à une valeur flottante. Persistance JSON versionnée et atomique dans
`saves/learning_bot_model.json` (racine du projet), surchargeable par chemin
pour les tests / l'entraînement hors ligne.
"""
from __future__ import annotations
 
import json
import logging
import os
import tempfile
import threading
import time
from pathlib import Path
 
logger = logging.getLogger(__name__)
 
MODEL_VERSION = 1
MAX_WEIGHT = 10.0  # garde-fou contre la divergence
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_MODEL_PATH = PROJECT_ROOT / "saves" / "learning_bot_model.json"
 
 
class LearningModel:
    """Modèle linéaire à dictionnaire de poids + statistiques d'entraînement."""
 
    def __init__(self, path: str | Path | None = None):
        self.path: Path = Path(path) if path is not None else DEFAULT_MODEL_PATH
        self._lock = threading.Lock()
        self.weights: dict[str, float] = {}
        self.episodes: int = 0
        self.turns: int = 0
        self.updates: int = 0
        self.last_saved: float = 0.0
        self.dirty: bool = False
        self._revision: int = 0
 
    # ── Inférence / mise à jour ────────────────────────────────────────────────
 
    def predict(self, features: dict[str, float]) -> float:
        """Somme linéaire des poids pour les traits fournis."""
        with self._lock:
            total = 0.0
            for key, value in features.items():
                weight = self.weights.get(key)
                if weight:
                    total += weight * value
            return total
 
    def update(self, features: dict[str, float], reward: float, alpha: float = 0.05) -> float:
        """Règle normalisée : w += alpha * (reward - prediction) * x / ||x||².
 
        Retourne l'erreur de prédiction (reward - prediction) avant mise à jour.
        """
        with self._lock:
            prediction = 0.0
            for key, value in features.items():
                weight = self.weights.get(key)
                if weight:
                    prediction += weight * value
            error = float(reward) - prediction
            norm = sum(value * value for value in features.values())
            if alpha and error and norm:
                step = alpha * error / norm
                for key, value in features.items():
                    if not value:
                        continue
                    weight = self.weights.get(key, 0.0) + step * value
                    self.weights[key] = max(-MAX_WEIGHT, min(MAX_WEIGHT, weight))
            self.updates += 1
            self.dirty = True
            self._revision += 1
            return error
 
    # ── Statistiques ───────────────────────────────────────────────────────────
 
    def record_turn(self, count: int = 1) -> None:
        with self._lock:
            self.turns += int(count)
            self.dirty = True
            self._revision += 1
 
    def record_episode(self, count: int = 1) -> None:
        with self._lock:
            self.episodes += int(count)
            self.dirty = True
            self._revision += 1
 
    # ── Persistance ────────────────────────────────────────────────────────────
 
    def _payload(self) -> dict:
        return {
            "version": MODEL_VERSION,
            "weights": {str(k): float(v) for k, v in self.weights.items() if v},
            "stats": {
                "episodes": int(self.episodes),
                "turns": int(self.turns),
                "updates": int(self.updates),
                "last_saved": float(self.last_saved),
            },
        }
 
    def save(self) -> bool:
        """Sauvegarde atomique (fichier temporaire dans le même dossier puis os.replace)."""
        with self._lock:
            payload = self._payload()
            revision = self._revision
            path = self.path
        tmp_path: str | None = None
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp_path = tempfile.mkstemp(
                dir=str(path.parent),
                prefix=f".{path.name}.",
                suffix=".tmp",
            )
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False, sort_keys=True)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_path, path)
            tmp_path = None
            now = time.time()
            with self._lock:
                self.last_saved = now
                if revision == self._revision:
                    self.dirty = False
            return True
        except Exception as exc:
            logger.warning("[learningModel] sauvegarde impossible (%s) : %s", self.path, exc)
            return False
        finally:
            if tmp_path:
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass
 
    def flush(self) -> bool:
        """Sauvegarde forcée (entraînement / fin de partie)."""
        return self.save()
 
    def load(self) -> bool:
        """Chargement tolérant : absent/corrompu → poids vides, jamais d'exception."""
        path = self.path
        if not path.exists():
            logger.info("[learningModel] aucun modèle existant (%s), démarrage à vide", path)
            with self._lock:
                self.weights = {}
            return False
        try:
            raw = path.read_text(encoding="utf-8")
            data = json.loads(raw)
            if not isinstance(data, dict):
                raise ValueError("racine JSON non-objet")
            version = data.get("version")
            if version != MODEL_VERSION:
                raise ValueError(f"version de modèle non supportée : {version!r}")
            raw_weights = data.get("weights", {})
            if not isinstance(raw_weights, dict):
                raise ValueError("champ weights invalide")
            weights: dict[str, float] = {}
            for key, value in raw_weights.items():
                try:
                    number = float(value)
                except (TypeError, ValueError):
                    continue
                if number:
                    weights[str(key)] = number
            raw_stats = data.get("stats", {})
            if not isinstance(raw_stats, dict):
                raw_stats = {}
            stats = {
                "episodes": int(raw_stats.get("episodes", 0) or 0),
                "turns": int(raw_stats.get("turns", 0) or 0),
                "updates": int(raw_stats.get("updates", 0) or 0),
                "last_saved": float(raw_stats.get("last_saved", 0.0) or 0.0),
            }
            with self._lock:
                self.weights = weights
                self.episodes = stats["episodes"]
                self.turns = stats["turns"]
                self.updates = stats["updates"]
                self.last_saved = stats["last_saved"]
                self.dirty = False
            return True
        except Exception as exc:
            logger.warning(
                "[learningModel] modèle illisible (%s) : %s — poids vides", path, exc
            )
            with self._lock:
                self.weights = {}
                self.dirty = False
            return False
 
 
# ── Singleton partagé par processus ────────────────────────────────────────────
 
_shared_model: LearningModel | None = None
_shared_lock = threading.Lock()
 
 
def get_shared_model(path: str | Path | None = None) -> LearningModel:
    """Retourne le modèle partagé du processus.
 
    - `path=None` : crée (au premier appel) le modèle par défaut et le charge.
    - `path` fourni : si différent du chemin courant, réinitialise le singleton
      sur ce chemin (utile pour les tests et l'entraînement hors ligne).
    """
    global _shared_model
    with _shared_lock:
        if _shared_model is None:
            _shared_model = LearningModel(path=path)
            _shared_model.load()
        elif path is not None and Path(path).resolve() != _shared_model.path.resolve():
            _shared_model = LearningModel(path=path)
            _shared_model.load()
        return _shared_model
 
 
def reset_shared_model(model: LearningModel | None = None) -> None:
    """Réinitialise le singleton (ou injecte un modèle existant) pour les tests."""
    global _shared_model
    with _shared_lock:
        _shared_model = model
 