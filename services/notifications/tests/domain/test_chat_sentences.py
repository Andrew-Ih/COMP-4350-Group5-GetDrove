"""System messages in words, for whoever reads them (#62)."""

from uuid import uuid4

import pytest

from notifications.domain.chat import ChatEvent, system_sentence

MAYA, NOAH, PRIYA = uuid4(), uuid4(), uuid4()  # Maya drives; Noah and Priya ride


def said(event: ChatEvent, reader: object, subject: object = None) -> str:
    return system_sentence(
        event,
        reader_id=reader,  # type: ignore[arg-type]
        driver_id=MAYA,
        driver_name="Maya",
        subject_id=subject,  # type: ignore[arg-type]
        subject_name="Noah" if subject == NOAH else "A rider",
    )


@pytest.mark.parametrize(
    ("reader", "expected"),
    [(NOAH, "Maya accepted you"), (MAYA, "You accepted Noah"), (PRIYA, "Maya accepted Noah")],
    ids=["the-rider", "the-driver", "another-rider"],
)
def test_a_rider_joining_reads_right_for_everyone(reader: object, expected: str) -> None:
    assert said(ChatEvent.RIDER_JOINED, reader, NOAH) == expected


def test_a_rider_leaving_never_says_why() -> None:
    assert said(ChatEvent.RIDER_LEFT, PRIYA, NOAH) == "Noah is no longer on this trip"
    assert said(ChatEvent.RIDER_LEFT, MAYA, NOAH) == "Noah is no longer on this trip"


def test_a_cancelled_trip_names_the_driver_except_to_the_driver() -> None:
    assert said(ChatEvent.TRIP_CANCELLED, NOAH) == "Maya cancelled the trip"
    assert said(ChatEvent.TRIP_CANCELLED, MAYA) == "You cancelled the trip"


def test_a_completed_trip_says_the_chat_is_read_only() -> None:
    assert said(ChatEvent.TRIP_COMPLETED, NOAH) == (
        "The trip is complete, so this chat is now read-only"
    )
