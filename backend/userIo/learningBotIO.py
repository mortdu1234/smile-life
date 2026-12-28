"""
Interface de bot IA par renforcement léger.
 
Étend `BotIO` : les actions légales (pioche, pose/défausse, séquences multiples,
questions) sont énumérées puis choisies par une politique epsilon-greedy sur
les prédictions d'un `LearningModel` linéaire. Les traits n'utilisent que des
informations publiques / propres au joueur (jamais les mains adverses ni
l'ordre de la pioche).
 
Hooks d'apprentissage appelés par l'appelant après chaque tour / en fin de
partie : `observe_turn_end(player, game)` et `finish_episode(player, game)`.
Toutes les erreurs du modèle sont journalisées et avalées pour ne jamais
bloquer le scheduler web.
"""
from __future__ import annotations
 
import logging
import random
import time
from typing import TYPE_CHECKING
 
from .botIO import BotIO, MAX_MULTI_ACTIONS
from .interface import IOType
from .learningModel import LearningModel, get_shared_model
 
if TYPE_CHECKING:
    from ..core.Player import Player
    from ..core.Game import Game
    from ..core.cards.Card import Card
    from ..core.cards.CardAttributes import CanBeUseOnAcquisition
    from ..core.cards.acquisitions.Acquisition import Acquisition
    from ..core.roles.PlayerRole import PlayerRole
 
logger = logging.getLogger(__name__)
 
DEFAULT_ALPHA = 0.05
FINAL_GAMMA = 0.97
SAVE_INTERVAL_SECONDS = 30.0
MAX_EPISODE_TRANSITIONS = 4000
 
 
# ── Helpers de traits (stables, sans id d'instance) ────────────────────────────
 
def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))
 
 
def _bucket(value: int, step: int, cap: int) -> int:
    if step <= 0:
        return 0
    try:
        bucket = int(value) // step
    except Exception:
        return 0
    return max(0, min(cap, bucket))
 
 
def _safe_int(value, default: int = 0) -> int:
    try:
        return int(value)
    except Exception:
        return default
 
 
def _card_id(card) -> int | None:
    try:
        return int(card.get_id())
    except Exception:
        return None
 
 
def _card_identity(card) -> str:
    """Identité stable d'une carte : classe/MRO observée + image_path (pas d'id)."""
    try:
        cls_name = type(card).__name__
    except Exception:
        cls_name = "unknown"
    try:
        image_path = getattr(card, "image_path", "") or ""
    except Exception:
        image_path = ""
    return f"{cls_name}|{image_path}"
 
 
def _card_smiles(card) -> int:
    return _safe_int(getattr(card, "smiles", 0), 0)
 
 
def _optional_salary_value(card) -> int | None:
    fn = getattr(card, "get_value", None)
    if not callable(fn):
        return None
    try:
        return int(fn())
    except Exception:
        return None
 
 
def _makes_free(card) -> bool:
    fn = getattr(card, "makes_acquisition_free", None)
    if not callable(fn):
        return False
    try:
        return bool(fn())
    except Exception:
        return False
 
 
def _card_group_value(card) -> str | None:
    try:
        from ..core.PlayerCardGroup import PlayedCardGroup
        group = PlayedCardGroup.get_card_on_play_group(card)
        return getattr(group, "value", str(group))
    except Exception:
        return None
 
 
def _card_sort_key(card) -> tuple:
    cid = _card_id(card)
    return (cid if cid is not None else -1, _card_identity(card))
 
 
def _choice_label(choice) -> str:
    if isinstance(choice, bool):
        return str(choice)
    if isinstance(choice, (int, float, str)):
        return str(choice)[:60]
    value = getattr(choice, "value", None)
    if isinstance(value, (int, float, str)) and not isinstance(value, bool):
        return str(value)[:60]
    if hasattr(choice, "get_id") and hasattr(choice, "image_path"):
        return _card_identity(choice)
    return type(choice).__name__
 
 
def _split_pool(pool: list, sizes: list[int]) -> list[list]:
    result: list[list] = []
    offset = 0
    for size in sizes:
        result.append(pool[offset:offset + size])
        offset += size
    return result
 
 
class LearningBotIO(BotIO):
    """Bot IA epsilon-greedy sur modèle linéaire partagé."""
 
    def __init__(self, epsilon: float = 0.12, bot_type: str = "learning_medium"):
        super().__init__()
        self.bot_type = bot_type
        try:
            epsilon_value = float(epsilon)
        except (TypeError, ValueError):
            epsilon_value = 0.12
        self.epsilon = _clamp(epsilon_value, 0.0, 1.0)
        self.training = True  # False : évaluation, le modèle est figé
        self.model: LearningModel = get_shared_model()
 
        self._context_player: "Player | None" = None
        self._context_game: "Game | None" = None
        self._failed_actions: set = set()
        self._episode: list[dict] = []
        self._episode_turn: int = 0
        self._last_save_attempt: float = 0.0
        self._turn_snapshot: dict | None = None
 
    # ── Cycle de vie de tour ───────────────────────────────────────────────────
 
    def play_turn(self, player: "Player", game: "Game") -> None:
        self._context_player = player
        self._context_game = game
        self._failed_actions = set()
        try:
            self._turn_snapshot = {
                "player_id": player.get_id(),
                "smiles_before": _safe_int(player.get_smiles(), 0),
                "best_other_before": self._best_other_smiles(player, game),
            }
        except Exception as exc:
            self._turn_snapshot = None
            logger.warning("[learningBot] snapshot de tour impossible : %s", exc)
        try:
            super().play_turn(player, game)
        finally:
            self._context_player = None
            self._context_game = None
 
    # ── Politique ──────────────────────────────────────────────────────────────
 
    def _safe_predict(self, features: dict[str, float]) -> float:
        try:
            return float(self.model.predict(features))
        except Exception as exc:
            logger.warning("[learningBot] prédiction modèle ignorée : %s", exc)
            return 0.0
 
    def _safe_state_features(self, player: "Player", game: "Game") -> dict[str, float]:
        try:
            return self.state_features(player, game)
        except Exception as exc:
            logger.warning("[learningBot] traits d'état ignorés : %s", exc)
            return {"state:unknown": 1.0}
 
    def _join_features(
        self, state: dict[str, float], action: dict[str, float]
    ) -> dict[str, float]:
        """Jointure triée des traits d'état et d'action (clés de poids stables)."""
        state_items = sorted((k, v) for k, v in state.items() if v)
        action_items = sorted((k, v) for k, v in action.items() if v)
        joined: dict[str, float] = {}
        for state_key, state_value in state_items:
            for action_key, action_value in action_items:
                joined[f"{state_key}|{action_key}"] = float(state_value) * float(action_value)
        return joined
 
    def _record_transition(self, features: dict[str, float], action_key) -> None:
        if not self.training:
            return
        try:
            self._episode.append({
                "features": features,
                "action_key": action_key,
                "turn": int(self._episode_turn),
                "turn_rewarded": False,
            })
            if len(self._episode) > MAX_EPISODE_TRANSITIONS:
                del self._episode[:-MAX_EPISODE_TRANSITIONS]
        except Exception as exc:
            logger.warning("[learningBot] transition non enregistrée : %s", exc)
 
    def _discard_failed_transition(self, mark: int) -> None:
        """Retire la transition d'un coup refusé par le moteur (rien à apprendre)."""
        if len(self._episode) > mark:
            del self._episode[mark]
 
    def _choose_candidate(
        self,
        player: "Player",
        game: "Game",
        candidates: list[tuple],
        epsilon: float | None = None,
    ) -> tuple:
        """Choisit parmi `(item, action_key, action_features)` en epsilon-greedy.
 
        Tie-break déterministe sur la clé d'action (puis ordre de la liste).
        Retourne `(item, action_key)` ou `(None, None)`.
        """
        if not candidates:
            return None, None
        state = self._safe_state_features(player, game)
        eps = self.epsilon if epsilon is None else _clamp(epsilon, 0.0, 1.0)
 
        if random.random() < eps:
            index = random.randrange(len(candidates))
        else:
            index = 0
            best_score: float | None = None
            best_key_str: str | None = None
            for idx, (_item, key, action_features) in enumerate(candidates):
                features = self._join_features(state, action_features)
                score = self._safe_predict(features)
                key_str = str(key)
                if (
                    best_score is None
                    or score > best_score + 1e-9
                    or (abs(score - best_score) <= 1e-9 and (best_key_str is None or key_str < best_key_str))
                ):
                    index = idx
                    best_score = score
                    best_key_str = key_str
 
        item, key, action_features = candidates[index]
        features = self._join_features(state, action_features)
        self._record_transition(features, key)
        return item, key
 
    # ── Traits d'état ──────────────────────────────────────────────────────────
 
    def _best_other_smiles(self, player: "Player", game: "Game") -> int:
        values: list[int] = []
        for other in getattr(game, "players", []) or []:
            if other is player:
                continue
            try:
                values.append(_safe_int(other.get_smiles(), 0))
            except Exception:
                continue
        return max(values) if values else 0
 
    def state_features(self, player: "Player", game: "Game") -> dict[str, float]:
        """Traits d'état stables (publics + propres au joueur uniquement)."""
        features: dict[str, float] = {}
 
        try:
            turn_state = game.turn_state
            features[f"state:phase={getattr(turn_state, 'value', str(turn_state))}"] = 1.0
        except Exception:
            features["state:phase=unknown"] = 1.0
 
        try:
            game_mode = getattr(game, "game_mode", None)
            features[f"state:mode={getattr(game_mode, 'value', str(game_mode))}"] = 1.0
        except Exception:
            pass
 
        try:
            hand_len = len(player.get_hand())
        except Exception:
            hand_len = 0
        features[f"state:hand_bucket={_bucket(hand_len, 2, 5)}"] = 1.0
 
        try:
            deck_len = len(game.deck)
        except Exception:
            deck_len = 0
        features[f"state:deck_bucket={_bucket(deck_len, 10, 5)}"] = 1.0
 
        try:
            discard_len = len(game.discard)
        except Exception:
            discard_len = 0
        features[f"state:discard_bucket={_bucket(discard_len, 10, 5)}"] = 1.0
 
        try:
            own_smiles = _safe_int(player.get_smiles(), 0)
        except Exception:
            own_smiles = 0
        features[f"state:own_smiles_bucket={_bucket(own_smiles, 10, 10)}"] = 1.0
        features["state:own_smiles_scaled"] = max(0.0, min(1.0, own_smiles / 200.0))
 
        best_other = self._best_other_smiles(player, game)
        gap = own_smiles - best_other
        gap_bucket = max(-5, min(5, int(gap) // 10))
        features[f"state:smiles_gap_bucket={gap_bucket}"] = 1.0
        features["state:smiles_gap_scaled"] = _clamp(gap / 100.0, -1.0, 1.0)
 
        try:
            rank = 1 + sum(
                1
                for other in game.players
                if other is not player and _safe_int(other.get_smiles(), 0) > own_smiles
            )
        except Exception:
            rank = 1
        features[f"state:rank={min(rank, 6)}"] = 1.0
 
        skip_turn = _safe_int(getattr(player, "skip_turn", 0), 0)
        features[f"state:skip={max(0, min(skip_turn, 3))}"] = 1.0
        return features
 
    # ── Traits d'action ────────────────────────────────────────────────────────
 
    def _is_playable(self, card, player: "Player", game: "Game") -> bool:
        if player is None or game is None:
            return False
        fn = getattr(card, "can_be_played", None)
        if not callable(fn):
            return False
        try:
            ok, _reason = fn(player, game)
            return bool(ok)
        except Exception:
            return False
 
    def _card_action_features(
        self,
        action_type: str,
        card,
        player: "Player | None" = None,
        game: "Game | None" = None,
        playable: bool | None = None,
    ) -> dict[str, float]:
        features: dict[str, float] = {f"act:type={action_type}": 1.0}
        features[f"act:card={_card_identity(card)}"] = 1.0
        features[f"act:class={type(card).__name__}"] = 1.0
        features[f"act:card_smiles={_card_smiles(card)}"] = 1.0
        features[f"act:card_protected={int(bool(getattr(card, 'is_protected', False)))}"] = 1.0
        salary_value = _optional_salary_value(card)
        if salary_value is not None:
            features[f"act:salary_value={salary_value}"] = 1.0
        group_value = _card_group_value(card)
        if group_value:
            features[f"act:group={group_value}"] = 1.0
        if player is not None and game is not None:
            if playable is None:
                playable = self._is_playable(card, player, game)
            features[f"act:card_playable={int(bool(playable))}"] = 1.0
        # Traits croisés carte x type d'action : permettent d'apprendre que poser
        # une carte et la défausser n'ont pas la même valeur.
        features.update({
            f"{key}|type={action_type}": value
            for key, value in list(features.items())
            if not key.startswith("act:type=")
        })
        return features
 
    def _public_player_features(
        self, action_type: str, target: "Player", viewer: "Player", game: "Game"
    ) -> dict[str, float]:
        """Traits d'un joueur cible : uniquement compteurs publics."""
        features: dict[str, float] = {f"act:type={action_type}": 1.0}
        try:
            is_self = target is viewer or target.get_id() == viewer.get_id()
        except Exception:
            is_self = target is viewer
        features[f"act:target_self={int(bool(is_self))}"] = 1.0
 
        try:
            target_smiles = _safe_int(target.get_smiles(), 0)
        except Exception:
            target_smiles = 0
        features[f"act:target_smiles_bucket={_bucket(target_smiles, 10, 10)}"] = 1.0
 
        try:
            hand_len = len(target.get_hand())
        except Exception:
            hand_len = 0
        features[f"act:target_hand_bucket={_bucket(hand_len, 2, 5)}"] = 1.0
 
        skip_turn = _safe_int(getattr(target, "skip_turn", 0), 0)
        features[f"act:target_skip={max(0, min(skip_turn, 3))}"] = 1.0
 
        try:
            rank = 1 + sum(
                1
                for other in game.players
                if other is not target and _safe_int(other.get_smiles(), 0) > target_smiles
            )
            features[f"act:target_rank={min(rank, 6)}"] = 1.0
        except Exception:
            pass
        return features
 
    def _subset_features(
        self,
        action_type: str,
        selected: list,
        player: "Player",
        game: "Game",
    ) -> dict[str, float]:
        total_smiles = sum(_card_smiles(card) for card in selected)
        protected = sum(1 for card in selected if bool(getattr(card, "is_protected", False)))
        playable_count = sum(1 for card in selected if self._is_playable(card, player, game))
        return {
            f"act:type={action_type}": 1.0,
            f"act:count={len(selected)}": 1.0,
            f"act:smiles_sum={total_smiles}": 1.0,
            f"act:smiles_sum_bucket={_bucket(total_smiles, 5, 10)}": 1.0,
            f"act:protected_count={protected}": 1.0,
            f"act:playable_count={playable_count}": 1.0,
        }
 
    def _salary_subset_features(
        self,
        selected: list,
        cost: int,
        acquisition: "Acquisition | None" = None,
    ) -> dict[str, float]:
        total = sum(_safe_int(_optional_salary_value(card), 0) for card in selected)
        protected = sum(1 for card in selected if bool(getattr(card, "is_protected", False)))
        free = 1 if any(_makes_free(card) for card in selected) else 0
        gap = total - _safe_int(cost, 0)
        features: dict[str, float] = {
            "act:type=ask_salaries": 1.0,
            f"act:salary_count={len(selected)}": 1.0,
            f"act:salary_sum={total}": 1.0,
            f"act:salary_gap={gap}": 1.0,
            f"act:salary_gap_bucket={_bucket(abs(gap), 5, 5)}": 1.0,
            f"act:salary_gap_exact={int(gap == 0)}": 1.0,
            f"act:salary_protected={protected}": 1.0,
            f"act:salary_free={free}": 1.0,
        }
        if acquisition is not None:
            features[f"act:acquisition={_card_identity(acquisition)}"] = 1.0
        return features
 
    # ── Boucle de tour : pioche ────────────────────────────────────────────────
 
    def _do_draw(self, player: "Player", game: "Game") -> bool:
        from ..core.Game import GameModes
 
        pid = player.get_id()
        failed = self._failed_actions
        while True:
            last_discard = None
            try:
                last_discard = game.get_last_discard()
            except Exception:
                last_discard = None
            last_playable = (
                self._is_playable(last_discard, player, game)
                if last_discard is not None
                else False
            )
            try:
                deck_len = len(game.deck)
            except Exception:
                deck_len = 0
 
            candidates: list[tuple] = []
 
            # Piocher la dernière carte de la défausse (si jouable et pioche non vide).
            if last_discard is not None and last_playable and deck_len > 0:
                key = ("draw_discard",)
                if key not in failed:
                    action_features = self._card_action_features(
                        "draw_discard", last_discard, player, game, playable=True
                    )
                    action_features["act:last_discard_playable=1"] = 1.0
                    candidates.append((("draw_discard", None), key, action_features))
 
            # Piocher dans la rivière (cartes visibles).
            try:
                river_deck = list(game.river_deck)
            except Exception:
                river_deck = []
            if getattr(game, "game_mode", None) == GameModes.RIVER and river_deck and deck_len > 0:
                for card in sorted(river_deck, key=_card_sort_key):
                    cid = _card_id(card)
                    if cid is None:
                        continue
                    key = ("draw_river", cid)
                    if key in failed:
                        continue
                    action_features = self._card_action_features(
                        "draw_river", card, player, game
                    )
                    action_features[f"act:last_discard_playable={int(last_playable)}"] = 1.0
                    candidates.append((("draw_river", cid), key, action_features))
 
            # Pioche classique (contenu de la pioche caché : jamais inspecté).
            if deck_len > 0:
                key = ("draw_deck",)
                if key not in failed:
                    action_features = {
                        "act:type=draw_deck": 1.0,
                        f"act:last_discard_playable={int(last_playable)}": 1.0,
                    }
                    candidates.append((("draw_deck", None), key, action_features))
 
            if not candidates:
                return False
 
            mark = len(self._episode)
            action, key = self._choose_candidate(player, game, candidates)
            if action is None:
                return False
            kind, payload = action
            try:
                if kind == "draw_discard":
                    ok, _ = game.draw_card_from_discard(pid)
                elif kind == "draw_river":
                    ok, _ = game.draw_card_from_river(pid, payload)
                else:
                    ok, _ = game.draw_card_from_deck(pid)
            except Exception as exc:
                logger.warning("[learningBot] pioche en erreur (%s) : %s", kind, exc)
                ok = False
            if ok:
                return True
            self._discard_failed_transition(mark)
            failed.add(key)
 
    # ── Boucle de tour : pose / défausse ───────────────────────────────────────
 
    def _do_place_or_discard(self, player: "Player", game: "Game") -> bool:
        pid = player.get_id()
        failed = self._failed_actions
        while True:
            try:
                hand = list(player.get_hand())
            except Exception:
                return False
            if not hand:
                return False
 
            candidates: list[tuple] = []
            for card in sorted(hand, key=_card_sort_key):
                cid = _card_id(card)
                if cid is None:
                    continue
                playable = self._is_playable(card, player, game)
                place_key = ("place", cid)
                if playable and place_key not in failed:
                    action_features = self._card_action_features(
                        "place", card, player, game, playable=True
                    )
                    candidates.append((("place", cid), place_key, action_features))
                discard_key = ("discard", cid)
                if discard_key not in failed:
                    action_features = self._card_action_features(
                        "discard", card, player, game, playable=playable
                    )
                    candidates.append((("discard", cid), discard_key, action_features))
 
            if not candidates:
                return False
 
            mark = len(self._episode)
            action, key = self._choose_candidate(player, game, candidates)
            if action is None:
                return False
            kind, cid = action
            try:
                if kind == "place":
                    ok, _ = game.place_card(pid, cid)
                else:
                    ok, _ = game.discard_card_from_hand(pid, cid)
            except Exception as exc:
                logger.warning("[learningBot] pose/défausse en erreur (%s) : %s", kind, exc)
                ok = False
            if ok:
                return True
            self._discard_failed_transition(mark)
            failed.add(key)
 
    # ── Boucle de tour : poses / défausses multiples ───────────────────────────
 
    def _do_multi(self, player: "Player", game: "Game") -> None:
        from ..core.Game import TurnState
 
        pid = player.get_id()
        failed = self._failed_actions
        try:
            deck_len = len(game.deck)
        except Exception:
            deck_len = 0
        max_actions = min(MAX_MULTI_ACTIONS, deck_len)
 
        for _ in range(max_actions):
            if game.player_turn != pid or game.turn_state not in (
                TurnState.IN_PLACING,
                TurnState.IN_DISCARDING,
            ):
                break
            try:
                hand = player.get_hand()
            except Exception:
                break
            if not hand:
                break
 
            turn_state = game.turn_state
            candidates: list[tuple] = []
            for card in sorted(hand, key=_card_sort_key):
                cid = _card_id(card)
                if cid is None:
                    continue
                if turn_state == TurnState.IN_PLACING:
                    playable = self._is_playable(card, player, game)
                    key = ("multi_place", cid)
                    if playable and key not in failed:
                        action_features = self._card_action_features(
                            "multi_place", card, player, game, playable=True
                        )
                        candidates.append((("place", cid), key, action_features))
                else:
                    key = ("multi_discard", cid)
                    if key not in failed:
                        action_features = self._card_action_features(
                            "multi_discard", card, player, game
                        )
                        candidates.append((("discard", cid), key, action_features))
 
            finish_key = ("multi_finish",)
            if finish_key not in failed:
                action_features = {
                    "act:type=finish_turn": 1.0,
                    f"act:phase={getattr(turn_state, 'value', str(turn_state))}": 1.0,
                    f"act:hand_bucket={_bucket(len(hand), 2, 5)}": 1.0,
                }
                candidates.append((("finish", None), finish_key, action_features))
 
            if not candidates:
                break
 
            mark = len(self._episode)
            action, key = self._choose_candidate(player, game, candidates)
            if action is None:
                break
            kind, cid = action
            if kind == "finish":
                try:
                    ok, _ = game.finish_turn(pid)
                except Exception as exc:
                    logger.warning("[learningBot] finish_turn en erreur : %s", exc)
                    ok = False
                if not ok:
                    self._discard_failed_transition(mark)
                    failed.add(key)
                break
            try:
                if kind == "place":
                    ok, _ = game.place_card(pid, cid)
                else:
                    ok, _ = game.discard_card_from_hand(pid, cid)
            except Exception as exc:
                logger.warning("[learningBot] action multiple en erreur (%s) : %s", kind, exc)
                ok = False
            if not ok:
                self._discard_failed_transition(mark)
                failed.add(key)
 
        if game.player_turn == pid and game.turn_state in (
            TurnState.IN_PLACING,
            TurnState.IN_DISCARDING,
        ):
            try:
                game.finish_turn(pid)
            except Exception as exc:
                logger.warning("[learningBot] finish_turn final en erreur : %s", exc)
 
    # ── Questions (politique epsilon-greedy, repli BotIO sans contexte) ────────
 
    def _context(self) -> tuple["Player | None", "Game | None"]:
        if self._context_player is None or self._context_game is None:
            return None, None
        return self._context_player, self._context_game
 
    def choice(self, prompt: str, choices: list) -> "object | None":
        if not choices:
            return None
        player, game = self._context()
        if player is None:
            return super().choice(prompt, choices)
        candidates: list[tuple] = []
        for idx, choice in enumerate(choices):
            label = _choice_label(choice)
            action_features = {
                "act:type=choice": 1.0,
                f"act:choice={label}": 1.0,
            }
            candidates.append((choice, ("choice", idx, label), action_features))
        chosen, _ = self._choose_candidate(player, game, candidates)
        return chosen if chosen is not None else super().choice(prompt, choices)
 
    def ask_role(
        self, prompt: str, cards: "list[PlayerRole]", kind: IOType
    ) -> "PlayerRole | None":
        if not cards:
            return None
        player, game = self._context()
        if player is None:
            return super().ask_role(prompt, cards, kind)
        candidates: list[tuple] = []
        for idx, card in enumerate(cards):
            action_features = self._card_action_features("ask_role", card, player, game)
            candidates.append((card, ("ask_role", idx, _card_identity(card)), action_features))
        chosen, _ = self._choose_candidate(player, game, candidates)
        return chosen if chosen is not None else super().ask_role(prompt, cards, kind)
 
    def ask_card(
        self, prompt: str, cards: "list[Card]", kind: IOType
    ) -> "Card | None":
        if not cards:
            return None
        player, game = self._context()
        if player is None:
            return super().ask_card(prompt, cards, kind)
        candidates: list[tuple] = []
        for idx, card in enumerate(cards):
            action_features = self._card_action_features("ask_card", card, player, game)
            candidates.append((card, ("ask_card", idx, _card_identity(card)), action_features))
        chosen, _ = self._choose_candidate(player, game, candidates)
        return chosen if chosen is not None else super().ask_card(prompt, cards, kind)
 
    def ask_player(
        self, prompt: str, players: list["Player"], kind: IOType
    ) -> "Player | None":
        if not players:
            return None
        player, game = self._context()
        if player is None:
            return super().ask_player(prompt, players, kind)
        candidates: list[tuple] = []
        for idx, target in enumerate(players):
            action_features = self._public_player_features("ask_player", target, player, game)
            candidates.append((target, ("ask_player", idx), action_features))
        chosen, _ = self._choose_candidate(player, game, candidates)
        return chosen if chosen is not None else super().ask_player(prompt, players, kind)
 
    def ask_cards(
        self, prompt: str, cards: "list[Card]", kind: IOType, nb: int
    ) -> "list[Card]":
        if not cards:
            return []
        player, game = self._context()
        if player is None:
            return super().ask_cards(prompt, cards, kind, nb)
        count = max(0, min(nb, len(cards)))
        if count == 0:
            return []
        if count >= len(cards):
            return list(cards)
 
        candidates: list[tuple] = []
        seen: set = set()
 
        def add(indices: list[int], label: str) -> None:
            indices = list(indices[:count])
            signature = tuple(sorted(indices))
            if signature in seen or len(indices) < count:
                return
            seen.add(signature)
            selected = [cards[idx] for idx in indices]
            action_features = self._subset_features("ask_cards", selected, player, game)
            candidates.append((selected, ("ask_cards", label, signature), action_features))
 
        all_indices = list(range(len(cards)))
        add(all_indices, "first")
        random_indices = random.sample(all_indices, count)
        add(random_indices, "random")
        add(
            sorted(
                all_indices,
                key=lambda i: (-_card_smiles(cards[i]), _card_identity(cards[i])),
            ),
            "smiles_desc",
        )
        add(
            sorted(
                all_indices,
                key=lambda i: (_card_smiles(cards[i]), _card_identity(cards[i])),
            ),
            "smiles_asc",
        )
        add(
            sorted(
                all_indices,
                key=lambda i: (
                    -int(bool(getattr(cards[i], "is_protected", False))),
                    -_card_smiles(cards[i]),
                    _card_identity(cards[i]),
                ),
            ),
            "protected_desc",
        )
        add(
            sorted(
                all_indices,
                key=lambda i: (
                    -int(self._is_playable(cards[i], player, game)),
                    -_card_smiles(cards[i]),
                    _card_identity(cards[i]),
                ),
            ),
            "playable_desc",
        )
 
        if not candidates:
            return super().ask_cards(prompt, cards, kind, nb)
        chosen, _ = self._choose_candidate(player, game, candidates)
        if chosen is None:
            return super().ask_cards(prompt, cards, kind, nb)
        return list(chosen)
 
    def ask_troc(self, card: "Card") -> bool:
        player, game = self._context()
        if player is None:
            return super().ask_troc(card)
        candidates: list[tuple] = []
        for value, label in ((False, "keep"), (True, "swap")):
            action_features = self._card_action_features(
                f"ask_troc_{label}", card, player, game
            )
            candidates.append(
                (value, ("ask_troc", label, _card_identity(card)), action_features)
            )
        chosen, _ = self._choose_candidate(player, game, candidates)
        if chosen is None:
            return super().ask_troc(card)
        return bool(chosen)
 
    def ask_salaries(
        self,
        acquisition: "Acquisition",
        salaries: "list[CanBeUseOnAcquisition]",
        cost: int,
    ) -> "list[CanBeUseOnAcquisition]":
        player, game = self._context()
        if player is None:
            return super().ask_salaries(acquisition, salaries, cost)
 
        salaries = list(salaries)
        if not salaries:
            return []
 
        cost_int = _safe_int(cost, 0)
        candidates: list[tuple] = []
        seen: set = set()
 
        def add(selected, label: str) -> None:
            if selected is None:
                return
            selected = list(selected)
            signature = tuple(
                sorted(
                    (
                        _safe_int(_card_id(card), -1),
                        _card_identity(card),
                    )
                    for card in selected
                )
            )
            if signature in seen:
                return
            seen.add(signature)
            action_features = self._salary_subset_features(
                selected, cost_int, acquisition=acquisition
            )
            candidates.append((selected, ("ask_salaries", label, signature), action_features))
 
        # Carte rendant l'acquisition gratuite.
        for card in salaries:
            if _makes_free(card):
                add([card], "free")
 
        # Sous-ensemble exact via la stratégie de BotIO.
        try:
            exact = self._pick_exact_salaries(salaries, cost_int)
        except Exception:
            exact = None
        add(exact, "exact")
 
        def greedy(order: list) -> list:
            if cost_int <= 0:
                return []
            selected = []
            total = 0
            for card in order:
                selected.append(card)
                total += _safe_int(_optional_salary_value(card), 0)
                if total >= cost_int:
                    break
            return selected
 
        descending = sorted(
            salaries,
            key=lambda c: (
                -_safe_int(_optional_salary_value(c), 0),
                _card_identity(c),
            ),
        )
        ascending = sorted(
            salaries,
            key=lambda c: (
                _safe_int(_optional_salary_value(c), 0),
                _card_identity(c),
            ),
        )
        add(greedy(descending), "greedy_desc")
        add(greedy(ascending), "greedy_asc")
 
        shuffled = list(salaries)
        random.shuffle(shuffled)
        add(greedy(shuffled), "random")
 
        if not candidates:
            return super().ask_salaries(acquisition, salaries, cost)
        chosen, _ = self._choose_candidate(player, game, candidates)
        if chosen is None:
            return super().ask_salaries(acquisition, salaries, cost)
        return list(chosen)
 
    def reorder_hands(
        self, players: list["Player"], hands: "list[list[Card]]"
    ) -> "list[list[Card]]":
        player, game = self._context()
        if player is None:
            return super().reorder_hands(players, hands)
 
        hands_lists = [list(hand) for hand in hands]
        sizes = [len(hand) for hand in hands_lists]
        identity = [list(hand) for hand in hands_lists]
 
        pool = [card for hand in hands_lists for card in hand]
        shuffled_pool = list(pool)
        random.shuffle(shuffled_pool)
        shuffle_hands = _split_pool(shuffled_pool, sizes)
 
        sorted_pool = sorted(
            pool,
            key=lambda card: (-_card_smiles(card), _card_identity(card)),
        )
        sorted_hands = _split_pool(sorted_pool, sizes)
 
        candidates: list[tuple] = []
        for strategy, result in (
            ("identity", identity),
            ("shuffle", shuffle_hands),
            ("smiles_desc", sorted_hands),
        ):
            action_features = {
                "act:type=reorder_hands": 1.0,
                f"act:strategy={strategy}": 1.0,
                f"act:pool_size={len(pool)}": 1.0,
            }
            candidates.append((result, ("reorder_hands", strategy), action_features))
 
        chosen, _ = self._choose_candidate(player, game, candidates)
        if chosen is None:
            return super().reorder_hands(players, hands)
        return chosen
 
    # ── Hooks d'apprentissage ──────────────────────────────────────────────────
 
    def _apply_reward_to_pending(self, reward: float) -> None:
        """Mémorise la récompense du tour ; l'apprentissage a lieu en fin de partie."""
        for transition in self._episode:
            if not transition.get("turn_rewarded"):
                transition["turn_reward"] = reward
                transition["turn_rewarded"] = True
 
    def _maybe_save_throttled(self) -> None:
        try:
            if not getattr(self.model, "dirty", False):
                return
            now = time.time()
            if now - self._last_save_attempt < SAVE_INTERVAL_SECONDS:
                return
            self._last_save_attempt = now
            self.model.save()
        except Exception as exc:
            logger.warning("[learningBot] sauvegarde throttlée ignorée : %s", exc)
 
    def observe_turn_end(self, player: "Player", game: "Game") -> float | None:
        """Récompense de façonnage du tour, appliquée aux transitions du tour.
 
        `clamp((smiles propres après - avant)/20, -1, 1)
          - clamp((meilleur adversaire après - avant)/20, -1, 1)`
        """
        try:
            current_smiles = _safe_int(player.get_smiles(), 0)
            current_best_other = self._best_other_smiles(player, game)
 
            snapshot = self._turn_snapshot
            player_id = _safe_int(player.get_id(), -1)
            if snapshot is not None and snapshot.get("player_id") == player_id:
                smiles_before = _safe_int(snapshot.get("smiles_before"), 0)
                best_other_before = _safe_int(snapshot.get("best_other_before"), 0)
            else:
                smiles_before = current_smiles
                best_other_before = current_best_other
            self._turn_snapshot = None
 
            delta_own = _clamp((current_smiles - smiles_before) / 20.0, -1.0, 1.0)
            delta_other = _clamp((current_best_other - best_other_before) / 20.0, -1.0, 1.0)
            reward = delta_own - delta_other
 
            if not self.training:
                return reward
            self._apply_reward_to_pending(reward)
            self.model.record_turn(1)
            self._episode_turn += 1
            self._maybe_save_throttled()
            return reward
        except Exception as exc:
            logger.warning("[learningBot] observe_turn_end ignoré : %s", exc, exc_info=True)
            return None
 
    def _compute_final_reward(self, player: "Player", game: "Game") -> float:
        own_smiles = _safe_int(player.get_smiles(), 0)
        others: list[int] = []
        for other in getattr(game, "players", []) or []:
            if other is player:
                continue
            try:
                others.append(_safe_int(other.get_smiles(), 0))
            except Exception:
                continue
        if not others:
            return 1.0
        best_other = max(others)
        if own_smiles > best_other:
            return 1.0
        if own_smiles == best_other:
            return 0.25
        gap = best_other - own_smiles
        return -0.5 - 0.5 * _clamp(gap / 50.0, 0.0, 1.0)
 
    def finish_episode(
        self, player: "Player", game: "Game", final_reward: float | None = None
    ) -> float | None:
        """Correction finale de l'épisode avec décote gamma puis vidage/sauvegarde."""
        if not self.training:
            return None
        reward: float | None = None
        try:
            if final_reward is None:
                reward = self._compute_final_reward(player, game)
            else:
                try:
                    reward = float(final_reward)
                except (TypeError, ValueError):
                    reward = self._compute_final_reward(player, game)
 
            last_turn_index = max(0, self._episode_turn - 1)
            for transition in list(self._episode):
                emitted_turn = _safe_int(transition.get("turn"), 0)
                elapsed = max(0, last_turn_index - emitted_turn)
                # Une seule cible par action : récompense du tour + résultat final décoté.
                target = transition.get("turn_reward", 0.0) + reward * (FINAL_GAMMA ** elapsed)
                features = transition.get("features") or {}
                try:
                    self.model.update(features, target, DEFAULT_ALPHA)
                except Exception as exc:
                    logger.warning("[learningBot] update final ignoré : %s", exc)
            try:
                self.model.record_episode(1)
            except Exception as exc:
                logger.warning("[learningBot] statistique épisode ignorée : %s", exc)
        except Exception as exc:
            logger.warning("[learningBot] finish_episode ignoré : %s", exc, exc_info=True)
        finally:
            try:
                self._episode.clear()
                self._episode_turn = 0
                self._turn_snapshot = None
                self._last_save_attempt = time.time()
                self.force_save()
            except Exception as exc:
                logger.warning("[learningBot] nettoyage/sauvegarde épisode ignoré : %s", exc)
        return reward
 
    # ── Outils pour T3 / tests ─────────────────────────────────────────────────
 
    def bind_model(self, model: LearningModel | None = None) -> LearningModel:
        """Réassocie le bot au modèle partagé courant (ou à un modèle fourni)."""
        if model is None:
            self.model = get_shared_model()
        else:
            self.model = model
        return self.model
 
    def force_save(self) -> bool:
        """Sauvegarde forcée du modèle (appelable hors tour par T3)."""
        try:
            return bool(self.model.flush())
        except Exception as exc:
            logger.warning("[learningBot] sauvegarde forcée ignorée : %s", exc)
            return False