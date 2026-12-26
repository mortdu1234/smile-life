from backend.userIo.interface import UserIO
from backend.userIo.botIO import BotIO

from .Player import Player


class BotPlayer(Player):
    is_bot = True
    bot_type = "random"

    def __init__(
        self,
        name: str,
        id: int,
        interface: UserIO | None = None,
        bot_type: str | None = None,
    ):
        if interface is None:
            interface = BotIO()
        super().__init__(name, id, interface)
        self.is_bot = True
        if bot_type is None:
            bot_type = getattr(interface, "bot_type", "random")
        self.bot_type = bot_type

    def to_dict(self, reveal_hand: bool = False) -> dict:
        data = super().to_dict(reveal_hand=reveal_hand)
        data["is_bot"] = True
        data["bot_type"] = self.bot_type
        return data
