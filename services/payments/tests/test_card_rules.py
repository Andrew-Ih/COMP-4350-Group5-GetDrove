"""Which card is current, which a new one replaces, and which can be removed (#464)."""

from payments.domain.cards import SavedCard, newest, removable, replaced

OLD = SavedCard("pm_old", "visa", "4242", 12, 2030, 1)
NEW = SavedCard("pm_new", "mastercard", "4444", 1, 2031, 2)
SAME_SECOND = SavedCard("pm_zzz", "visa", "1111", 1, 2031, 2)


def test_the_newest_card_is_current_and_ids_break_ties() -> None:
    assert newest([OLD, NEW]) == NEW
    assert newest([NEW, SAME_SECOND]) == SAME_SECOND
    assert newest([]) is None


def test_a_new_card_replaces_every_older_one_a_hold_isnt_placed_on() -> None:
    older = SavedCard("pm_older", "amex", "0005", 1, 2029, 0)

    assert replaced([OLD, NEW], held=set()) == ["pm_old"]
    assert replaced([older, OLD, NEW], held={"pm_old"}) == ["pm_older"]
    assert replaced([NEW], held=set()) == []


def test_a_card_a_hold_is_placed_on_is_never_removable() -> None:
    assert removable("pm_old", [OLD, NEW], held={"pm_old"}, unplaced_hold=False) is False


def test_the_last_card_stays_only_while_a_hold_still_has_to_be_placed() -> None:
    assert removable("pm_new", [NEW], held=set(), unplaced_hold=True) is False
    assert removable("pm_new", [NEW], held=set(), unplaced_hold=False) is True
    # Another card is left for the hold to use.
    assert removable("pm_new", [OLD, NEW], held=set(), unplaced_hold=True) is True
