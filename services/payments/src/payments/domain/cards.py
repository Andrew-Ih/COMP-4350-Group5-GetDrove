"""Customer references and safe card display information; never raw card details."""

from dataclasses import dataclass
from datetime import timedelta
from uuid import UUID


@dataclass(frozen=True)
class Customer:
    user_id: UUID
    stripe_customer_id: str | None
    default_payment_method_id: str | None = None


@dataclass(frozen=True)
class SavedCard:
    id: str
    brand: str
    last4: str
    exp_month: int
    exp_year: int
    created: int


@dataclass(frozen=True)
class CardView:
    card: SavedCard
    is_default: bool


# ---------------------------------------------------------------- removing a card (#464)
#
# The newest card is the one holds use. A card stays attached while an active hold is
# placed on it (or being placed): that payment must still be charged or released.

# A hold due to be placed this soon may already be taking the rider's newest card: the
# worker looks the card up, then saves it on the hold. While one is, no card is removed, so
# the worker can't save a card that's just been removed. It's placed within seconds.
PLACING_SOON = timedelta(minutes=5)


def newest(cards: list[SavedCard]) -> SavedCard | None:
    """The default card: the most recently added. Stripe timestamps have second precision,
    so IDs break ties consistently."""
    return max(cards, key=lambda card: (card.created, card.id), default=None)


@dataclass(frozen=True)
class HoldsNeedingCards:
    """What the rider's active holds need from their cards (see ``CardUsage``)."""

    held: frozenset[str] = frozenset()  # cards a hold is placed on, or being placed on
    unplaced: bool = False  # a hold will take their newest card when it's placed
    placing_soon: bool = False  # ...and is due within PLACING_SOON


def removable(card_id: str, cards: list[SavedCard], holds: HoldsNeedingCards) -> bool:
    """Whether removing the card leaves every active hold a card to use."""
    if card_id in holds.held or holds.placing_soon:
        return False
    return not holds.unplaced or any(card.id != card_id for card in cards)
