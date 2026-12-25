from backend.userIo.interface import UserIO
from backend.userIo.botIO import BotIO

from .Player import Player


class BotPlayer(Player):
    is_bot = True
    bot_type = "random"

    def __init__(self, name: str, id: int, interface: UserIO | None = None):
        if interface is None:
            interface = BotIO()
        super().__init__(name, id, interface)
        self.is_bot = True
        self.bot_type = "random"
