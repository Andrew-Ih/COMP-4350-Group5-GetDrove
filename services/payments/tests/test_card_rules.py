"""Which card is current, and which can be removed (#464)."""

from payments.domain.cards import HoldsNeedingCards, SavedCard, newest, removable

OLD = SavedCard("pm_old", "visa", "4242", 12, 2030, 1)
NEW = SavedCard("pm_new", "mastercard", "4444", 1, 2031, 2)
SAME_SECOND = SavedCard("pm_zzz", "visa", "1111", 1, 2031, 2)


def test_the_newest_card_is_current_and_ids_break_ties() -> None:
    assert newest([OLD, NEW]) == NEW
    assert newest([NEW, SAME_SECOND]) == SAME_SECOND
    assert newest([]) is None


def test_any_card_can_go_when_no_hold_needs_one() -> None:
    assert removable("pm_new", [NEW], HoldsNeedingCards()) is True


def test_a_card_a_hold_is_placed_on_is_never_removable() -> None:
    holds = HoldsNeedingCards(held=frozenset({"pm_old"}))

    assert removable("pm_old", [OLD, NEW], holds) is False
    assert removable("pm_new", [OLD, NEW], holds) is True


def test_the_last_card_stays_while_a_hold_still_has_to_be_placed() -> None:
    holds = HoldsNeedingCards(unplaced=True)

    assert removable("pm_new", [NEW], holds) is False
    # Another card is left for the hold to use.
    assert removable("pm_new", [OLD, NEW], holds) is True


def test_no_card_goes_while_a_hold_is_about_to_be_placed() -> None:
    """The worker may be saving the rider's newest card on it right now."""
    holds = HoldsNeedingCards(unplaced=True, placing_soon=True)

    assert removable("pm_old", [OLD, NEW], holds) is False
    assert removable("pm_new", [OLD, NEW], holds) is False
