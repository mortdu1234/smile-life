"""Régressions T7 : nettoyage legacy (rooms_open, IOType)."""
from __future__ import annotations

from backend.hub import create_room, get_open_rooms
from backend.store import rooms_open
from backend.userIo.interface import IOType


def test_rooms_open_only_lists_waiting_rooms_with_space():
    open_room = create_room("Host1", 4)
    assert any(room["id"] == open_room["id"] for room in rooms_open())
    assert any(room["id"] == open_room["id"] for room in get_open_rooms())

    full_room = create_room("Host2", 1)
    assert all(room["id"] != full_room["id"] for room in rooms_open())

    playing_room = create_room("Host3", 4)
    playing_room["status"] = "playing"
    assert all(room["id"] != playing_room["id"] for room in rooms_open())

    finished_room = create_room("Host4", 4)
    finished_room["status"] = "finished"
    assert all(room["id"] != finished_room["id"] for room in rooms_open())


def test_dead_hardship_target_io_type_removed():
    assert not hasattr(IOType, "HARDSHIP_TARGET")
    values = {io_type.value for io_type in IOType}
    assert "hardship-target" not in values
    assert len(list(IOType)) == 9
