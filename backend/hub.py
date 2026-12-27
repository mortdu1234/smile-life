"""
Logique métier du hub.
Gère le cycle de vie des salles d'attente (Room) :
  créer → rejoindre → quitter → démarrer → supprimer.

Aucune dépendance Flask ici.
"""
from __future__ import annotations

import random
import string

from .store import (
    room_save, room_get, room_delete, rooms_open, game_get,
)
from .core.cards.LoaderCard import is_known_card_id


# Plafond de sécurité : évite qu'un deck personnalisé géant épuise la mémoire
# lors de l'instanciation des cartes (2000 cartes couvrent largement les presets).
MAX_CUSTOM_DECK_CARDS = 2000


# ── Helpers ────────────────────────────────────────────────────────────────────

def _generate_code(length: int = 5) -> str:
    chars = string.ascii_uppercase + string.digits
    while True:
        code = "".join(random.choices(chars, k=length))
        if not room_get(code):
            return code


# ── API publique ───────────────────────────────────────────────────────────────

def create_room(host: str, max_players: int) -> dict:
    """
    Crée une nouvelle salle d'attente et la persiste.
    Retourne le dict room.
    """
    room = {
        "id": _generate_code(),
        "host": host,
        "players": [host],
        "max_players": max_players,
        "status": "waiting",    # waiting | playing | finished
        "preset_id": None,      # sélectionné depuis le lobby
        "custom_deck": None,    # dict {card_id: count} si deck personnalisé
    }
    room_save(room)
    return room


def get_room(game_id: str) -> dict | None:
    """Retourne la salle ou None."""
    return room_get(game_id)


def get_open_rooms() -> list[dict]:
    """Liste des salles où il reste de la place."""
    return rooms_open()


def join_room(game_id: str, pseudo: str) -> tuple[dict | None, str | None]:
    """
    Fait rejoindre `pseudo` à la salle `game_id`.
    Retourne (room, error). error est None en cas de succès.
    """
    room = room_get(game_id)
    if not room:
        return None, "Partie introuvable."
    # Partie déjà lancée : un joueur déjà inscrit peut reprendre sa place
    # (idempotent, sans doublon ni room_save, tant que la partie vit dans ce
    # processus). Un joueur inconnu est refusé.
    if room["status"] != "finished" and (
        room["status"] == "playing" or game_get(game_id) is not None
    ):
        if pseudo in room["players"]:
            return room, None
        return None, "Cette partie a déjà commencé."
    if room["status"] != "waiting":
        return None, "Cette partie a déjà commencé."
    if len(room["players"]) >= room["max_players"]:
        return None, "Cette partie est complète."
    if pseudo in room["players"]:
        return None, "Ce pseudo est déjà pris dans cette partie."

    room["players"].append(pseudo)
    room_save(room)
    return room, None


def leave_room(game_id: str, pseudo: str) -> None:
    """
    Retire `pseudo` de la salle.
    Supprime la salle si elle est vide ; transfère le host sinon.
    """
    room = room_get(game_id)
    if not room:
        return

    if pseudo in room["players"]:
        room["players"].remove(pseudo)

    if not room["players"]:
        room_delete(game_id)
        return

    if room["host"] == pseudo:
        room["host"] = room["players"][0]

    room_save(room)


def set_preset(game_id: str, pseudo: str, preset_id: str) -> tuple[dict | None, str | None]:
    """
    L'hôte sélectionne un preset pour la partie.
    Efface le deck personnalisé éventuel.
    Retourne (room, error).
    """
    room = room_get(game_id)
    if not room:
        return None, "Partie introuvable."
    if room["host"] != pseudo:
        return None, "Seul l'hôte peut choisir le preset."
    if room["status"] != "waiting":
        return None, "La partie a déjà commencé."

    room["preset_id"] = preset_id
    room["custom_deck"] = None   # preset prime sur le deck perso
    room_save(room)
    return room, None


def _validate_custom_deck(deck: object) -> tuple[dict[str, int] | None, str | None]:
    """Valide et nettoie un deck personnalisé {card_id: quantité}.

    - deck doit être un dictionnaire non vide ;
    - chaque clé doit être un identifiant de carte connu (catalogue ou registre) ;
    - chaque quantité doit être un entier (booléens refusés, flottants non
      entiers refusés, chaînes non numériques refusées) ; les valeurs
      numériques ≤ 0 sont ignorées comme dans le lobby ;
    - le total ne doit pas dépasser MAX_CUSTOM_DECK_CARDS.
    """
    if not isinstance(deck, dict):
        return None, "Le deck doit être un objet {carte: quantité}."
    if not deck:
        return None, "Le deck ne peut pas être vide."

    clean: dict[str, int] = {}
    unknown: list[str] = []
    for raw_key, raw_count in deck.items():
        if not isinstance(raw_key, str) or not is_known_card_id(raw_key):
            unknown.append(str(raw_key))
            continue

        if isinstance(raw_count, bool):
            return None, f"Quantité invalide pour « {raw_key} » : un entier positif est attendu."
        if isinstance(raw_count, int):
            count = raw_count
        elif isinstance(raw_count, float):
            if not raw_count.is_integer():
                return None, f"Quantité invalide pour « {raw_key} » : un entier positif est attendu."
            count = int(raw_count)
        elif isinstance(raw_count, str):
            try:
                count = int(raw_count.strip())
            except ValueError:
                return None, f"Quantité invalide pour « {raw_key} » : un entier positif est attendu."
        else:
            return None, f"Quantité invalide pour « {raw_key} » : un entier positif est attendu."

        if count <= 0:
            continue
        clean[raw_key] = count

    if unknown:
        shown = ", ".join(sorted(set(unknown))[:10])
        if len(unknown) > 10:
            shown += f", … (+{len(unknown) - 10})"
        return None, f"Carte(s) inconnue(s) : {shown}"
    if not clean:
        return None, "Le deck ne peut pas être vide."

    total = sum(clean.values())
    if total > MAX_CUSTOM_DECK_CARDS:
        return None, (
            f"Le deck personnalisé dépasse la limite de {MAX_CUSTOM_DECK_CARDS} cartes."
        )
    return clean, None


def set_custom_deck(
    game_id: str,
    pseudo: str,
    deck: dict[str, int],
) -> tuple[dict | None, str | None]:
    """
    L'hôte enregistre un deck personnalisé {card_id: count}.
    Efface le preset_id éventuel.
    Retourne (room, error).
    """
    room = room_get(game_id)
    if not room:
        return None, "Partie introuvable."
    if room["host"] != pseudo:
        return None, "Seul l'hôte peut composer le deck."
    if room["status"] != "waiting":
        return None, "La partie a déjà commencé."

    clean, error = _validate_custom_deck(deck)
    if error:
        return None, error

    room["custom_deck"] = clean
    room["preset_id"] = None    # deck perso prime sur le preset
    room_save(room)
    return room, None


def mark_playing(game_id: str) -> None:
    """Passe la salle en statut 'playing' (appelé quand Game() est créé)."""
    room = room_get(game_id)
    if room:
        room["status"] = "playing"
        room_save(room)