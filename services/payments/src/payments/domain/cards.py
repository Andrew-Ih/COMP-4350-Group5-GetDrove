"""Customer references and safe card display information; never raw card details."""

from dataclasses import dataclass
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


# ---------------------------------------------------------------- one card per rider (#464)
#
# The newest card is the one holds use. A card stays attached while an active hold is
# placed on it (or being placed): that payment must still be charged or released.


def newest(cards: list[SavedCard]) -> SavedCard | None:
    """The default card: the most recently added. Stripe timestamps have second precision,
    so IDs break ties consistently."""
    return max(cards, key=lambda card: (card.created, card.id), default=None)


def replaced(cards: list[SavedCard], held: set[str]) -> list[str]:
    """Older cards a newer one has replaced, except any a hold is placed on."""
    current = newest(cards)
    return [card.id for card in cards if card != current and card.id not in held]


def removable(card_id: str, cards: list[SavedCard], held: set[str], unplaced_hold: bool) -> bool:
    """Whether removing the card leaves every active hold a card to use.

    ``held``: cards a hold is placed on (or being placed on). ``unplaced_hold``: the rider
    has a hold that will take their newest card when it's placed, so their last card stays.
    """
    if card_id in held:
        return False
    return not unplaced_hold or any(card.id != card_id for card in cards)
