"""Seeds the local stack for the load test (#191): 500 users, 100 trips at the morning peak.

The numbers are our scalability baseline (docs/product/non-functional.md: "500 registered
users and 100 posted trips per day"), and the trips sit in the morning peak (7:00-8:30),
when real traffic comes. What it creates:

1. 500 verified accounts with the accounts seed (``accounts.infrastructure.seed``, the
   one the demo uses): 100 drivers with a car, approved, and 400 riders. Emails are
   ``getdrove.load.d001@myumanitoba.ca`` (drivers) and ``...r001...`` (riders).
2. One trip to campus per driver, on the next weekday, leaving between 7:20 and 8:15,
   from the driver's home: posted through the API, so Routing computes the real route.
3. A saved card for every rider: a Payments customer record. In the load-test stack
   Payments asks stripe-mock for the rider's cards (load-tests/compose.load.yml), which
   answers with a test card, so asking for a seat works without a real Stripe key.
4. About 150 pending seat requests, made the way the app does it (search, open the trip
   with the rider's location, ask at its best pickup point), so drivers have requests,
   and detour quotes, to review.
5. load-tests/data/riders.csv and drivers.csv, which the JMeter scenario reads.

Homes are in 20 Winnipeg neighbourhoods. Three in four riders live near a driver's home
(neighbours with the same commute, so they find rides), the rest anywhere in the city.
The same random seed gives the same people every time.

It's safe to run again: people, trips, cards and requests that exist are left alone. Local
stack only. Run it from the repo root with the load-test stack up (load-tests/README.md):

    LOAD_PASSWORD='<10+ characters>' uv run python load-tests/seed_load.py
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import random
import subprocess
import sys
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import httpx

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(__file__).resolve().parent / "data"
WINNIPEG = ZoneInfo("America/Winnipeg")
LOCAL_HOSTS = {"localhost", "127.0.0.1"}

DRIVERS, RIDERS, NEAR_A_DRIVER = 100, 400, 300
PENDING_REQUESTS = 150
EMAIL = "getdrove.load.{}@myumanitoba.ca"

# Neighbourhood centres (lat, lng). Homes are scattered up to about 800 m around them.
NEIGHBOURHOODS = {
    "Osborne Village": (49.8768, -97.1438),
    "Fort Rouge": (49.8650, -97.1500),
    "River Heights": (49.8600, -97.1700),
    "Wolseley": (49.8780, -97.1800),
    "St. Vital": (49.8456, -97.1069),
    "Southdale": (49.8550, -97.0800),
    "Island Lakes": (49.8280, -97.0750),
    "St. Boniface": (49.8890, -97.1180),
    "Transcona": (49.8957, -96.9978),
    "Garden City": (49.9440, -97.1410),
    "North End": (49.9200, -97.1450),
    "St. James": (49.8950, -97.2400),
    "Tuxedo": (49.8530, -97.2150),
    "Charleswood": (49.8550, -97.2700),
    "Linden Woods": (49.8230, -97.2050),
    "Waverley Heights": (49.8100, -97.1730),
    "Richmond West": (49.8000, -97.1600),
    "Fort Garry": (49.8200, -97.1550),
    "Crescentwood": (49.8640, -97.1600),
    "Norwood": (49.8780, -97.1150),
}
FIRST_NAMES = [
    "Alex",
    "Sam",
    "Jordan",
    "Taylor",
    "Morgan",
    "Casey",
    "Riley",
    "Jamie",
    "Avery",
    "Quinn",
    "Harper",
    "Rowan",
    "Emerson",
    "Hayden",
    "Parker",
    "Reese",
    "Skyler",
    "Dakota",
    "Kai",
    "Noor",
]
CARS = [
    ("Toyota", "Corolla"),
    ("Honda", "Civic"),
    ("Hyundai", "Elantra"),
    ("Mazda", "3"),
    ("Kia", "Forte"),
    ("Ford", "Escape"),
    ("Nissan", "Sentra"),
    ("Subaru", "Impreza"),
]
COLOURS = ["Blue", "Grey", "White", "Black", "Red", "Silver"]


@dataclass(frozen=True)
class Person:
    key: str  # "d001" or "r001"
    first_name: str
    lat: float
    lng: float
    area: str

    @property
    def email(self) -> str:
        return EMAIL.format(self.key)


# ------------------------------------------------------------------------------ the people


def people(rng: random.Random) -> tuple[list[Person], list[Person]]:
    areas = list(NEIGHBOURHOODS)
    drivers = []
    for n in range(1, DRIVERS + 1):
        area = areas[(n - 1) % len(areas)]
        lat, lng = _near(rng, NEIGHBOURHOODS[area], 800)
        drivers.append(Person(f"d{n:03}", rng.choice(FIRST_NAMES), lat, lng, area))
    riders = []
    for n in range(1, RIDERS + 1):
        if n <= NEAR_A_DRIVER:
            neighbour = drivers[(n - 1) % DRIVERS]
            lat, lng = _near(rng, (neighbour.lat, neighbour.lng), 350)
            area = neighbour.area
        else:
            area = rng.choice(areas)
            lat, lng = _near(rng, NEIGHBOURHOODS[area], 800)
        riders.append(Person(f"r{n:03}", rng.choice(FIRST_NAMES), lat, lng, area))
    return drivers, riders


def _near(rng: random.Random, centre: tuple[float, float], metres: float) -> tuple[float, float]:
    # About 111 km per degree of latitude, 72 km per degree of longitude at Winnipeg.
    return (
        round(centre[0] + rng.uniform(-metres, metres) / 111_000, 5),
        round(centre[1] + rng.uniform(-metres, metres) / 72_000, 5),
    )


def accounts_json(drivers: list[Person], riders: list[Person], rng: random.Random) -> str:
    def account(p: Person, last: str) -> dict[str, Any]:
        return {"email": p.email, "firstName": p.first_name, "lastName": last}

    return json.dumps(
        {
            "drivers": [
                {
                    **account(d, f"Driver {d.key[1:]}"),
                    "vehicle": {
                        "make": (car := rng.choice(CARS))[0],
                        "model": car[1],
                        "colour": rng.choice(COLOURS),
                        "plate": f"LOAD{d.key[1:]}",
                    },
                }
                for d in drivers
            ],
            "riders": [account(r, f"Rider {r.key[1:]}") for r in riders],
            "admin": {"email": EMAIL.format("admin"), "firstName": "Load", "lastName": "Admin"},
        }
    )


# ------------------------------------------------------------------------------ the steps


def seed_accounts(raw: str, password: str) -> None:
    print("1/5 accounts (hashing 501 passwords takes a minute or two)...")
    # Docker from the PATH, with fixed arguments: the same command the seed README gives.
    result = subprocess.run(
        [  # noqa: S607
            "docker",
            "compose",
            "exec",
            "-T",
            "-e",
            "SEED_PASSWORD",
            "accounts",
            "python",
            "-m",
            "accounts.infrastructure.seed",
        ],
        input=raw,
        text=True,
        capture_output=True,
        cwd=ROOT,
        env={**os.environ, "SEED_PASSWORD": password},
    )
    if result.returncode != 0:
        raise SystemExit(f"The accounts seed failed:\n{result.stderr or result.stdout}")
    print("    " + result.stdout.strip().splitlines()[-1])


class Api:
    def __init__(self, client: httpx.Client, password: str) -> None:
        self.client = client
        self.password = password
        self._headers: dict[str, dict[str, str]] = {}

    def auth(self, p: Person) -> dict[str, str]:
        if p.email not in self._headers:
            response = self.client.post(
                "/api/accounts/auth/login", json={"email": p.email, "password": self.password}
            )
            if response.status_code != 200:
                raise SystemExit(f"Couldn't log in as {p.email}: {response.status_code}")
            self._headers[p.email] = {"Authorization": f"Bearer {response.json()['accessToken']}"}
        return self._headers[p.email]


def trip_day(today: date) -> date:
    """The next weekday after today, so every trip is still ahead during the test."""
    day = today + timedelta(days=1)
    while day.weekday() >= 5:
        day += timedelta(days=1)
    return day


def seed_trips(api: Api, drivers: list[Person], day: date, rng: random.Random) -> None:
    print(f"2/5 trips: one per driver to campus on {day:%a %b %d}, leaving 7:20-8:15...")
    posted = existing = 0
    for d in drivers:
        mine = api.client.get("/api/trips/mine", headers=api.auth(d)).json()
        if any(t["status"] == "scheduled" and t["direction"] == "to_campus" for t in mine):
            existing += 1
            continue
        leave = datetime.combine(day, time(7, 20), WINNIPEG) + timedelta(
            minutes=5 * rng.randrange(12)
        )
        response = api.client.post(
            "/api/trips/",
            headers=api.auth(d),
            json={
                "direction": "to_campus",
                "place": {"label": f"Home, {d.area}", "lat": d.lat, "lng": d.lng},
                "departureAt": leave.isoformat(),
                "seatsTotal": rng.choice([2, 3, 3, 4]),
            },
        )
        if response.status_code != 201:
            raise SystemExit(
                f"{d.email} couldn't post a trip: {response.status_code} {response.text}"
            )
        posted += 1
    print(f"    {posted} posted, {existing} already there")


def seed_cards() -> None:
    print("3/5 saved cards for every rider (Payments customer records)...")
    # Built only from constants (EMAIL), never from input.
    sql = (
        "INSERT INTO payments.customers (user_id, stripe_customer_id) "  # noqa: S608
        "SELECT id, 'cus_load_' || replace(id::text, '-', '') FROM accounts.users "
        f"WHERE email LIKE '{EMAIL.format('r%')}' ON CONFLICT (user_id) DO NOTHING"
    )
    result = subprocess.run(  # noqa: S603
        [  # noqa: S607
            "docker",
            "compose",
            "exec",
            "-T",
            "postgres",
            "psql",
            "-U",
            "postgres",
            "-d",
            "getdrove",
            "-v",
            "ON_ERROR_STOP=1",
            "-c",
            sql,
        ],
        text=True,
        capture_output=True,
        cwd=ROOT,
    )
    if result.returncode != 0:
        raise SystemExit(f"Saving the cards failed:\n{result.stderr}")
    print(f"    {result.stdout.strip()} (INSERT 0 n: n new)")


def arrive_by(day: date, rider: Person) -> str:
    """When the rider wants to be on campus: 8:30 or 9:00, by rider."""
    minutes = 30 if int(rider.key[1:]) % 2 else 60
    at = datetime.combine(day, time(8, 0), WINNIPEG) + timedelta(minutes=minutes)
    return at.isoformat()


def seed_requests(api: Api, riders: list[Person], day: date) -> None:
    print(f"4/5 about {PENDING_REQUESTS} pending seat requests (search, trip, ask)...")
    made = existing = no_match = 0
    for r in riders[:NEAR_A_DRIVER]:
        if made + existing >= PENDING_REQUESTS:
            break
        headers = api.auth(r)
        if api.client.get("/api/trips/requests/mine", headers=headers).json():
            existing += 1
            continue
        search = api.client.get(
            "/api/trips/search",
            headers=headers,
            params={
                "lat": r.lat,
                "lng": r.lng,
                "direction": "to_campus",
                "time": arrive_by(day, r),
            },
        )
        if search.status_code != 200:
            raise SystemExit(f"{r.email} couldn't search: {search.status_code} {search.text}")
        found = search.json()
        if not found:
            no_match += 1
            continue
        trip = found[0]["trip"]["id"]
        detail = api.client.get(
            f"/api/trips/{trip}", headers=headers, params={"lat": r.lat, "lng": r.lng}
        ).json()
        if not detail.get("pickups"):
            no_match += 1
            continue
        response = api.client.post(
            f"/api/trips/{trip}/requests",
            headers=headers,
            json={"lat": r.lat, "lng": r.lng, "pickupId": detail["pickups"][0]["id"]},
        )
        if response.status_code == 201:
            made += 1
        elif response.status_code != 409:  # a full trip, or already asked: fine
            raise SystemExit(
                f"{r.email} couldn't ask for a seat: {response.status_code} {response.text}"
            )
    print(f"    {made} made, {existing} already there, {no_match} riders found no trip")


def write_csv(drivers: list[Person], riders: list[Person], day: date) -> None:
    print("5/5 load-tests/data/riders.csv and drivers.csv for JMeter...")
    DATA.mkdir(exist_ok=True)
    # Shuffled, so the test's first riders are a mix: some already asked for a seat, some
    # haven't, some live too far from every driver. JMeter hands rows out in file order.
    mixed = riders.copy()
    random.Random(4350).shuffle(mixed)  # noqa: S311 - a fixed order for test data, not security
    with (DATA / "riders.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        for r in mixed:
            writer.writerow([r.email, r.lat, r.lng, arrive_by(day, r)])
    # The scenario's drivers now and then post a trip home and cancel it (route computation).
    home_at = datetime.combine(day, time(16, 30), WINNIPEG).isoformat()
    with (DATA / "drivers.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        for d in drivers:
            writer.writerow([d.email, d.lat, d.lng, home_at])
    print(f"    {len(riders)} riders, {len(drivers)} drivers")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--site", default="http://localhost")
    args = parser.parse_args(argv)
    if httpx.URL(args.site).host not in LOCAL_HOSTS:
        raise SystemExit("Local stack only: it creates 500 accounts and 100 trips.")
    password = os.environ.get("LOAD_PASSWORD", "")
    if len(password) < 10:
        raise SystemExit("Set LOAD_PASSWORD (10+ characters) for the load-test accounts.")

    # Test data, not secrets: a fixed seed gives the same people every run.
    rng = random.Random(191)  # noqa: S311
    drivers, riders = people(rng)
    day = trip_day(datetime.now(WINNIPEG).date())
    seed_accounts(accounts_json(drivers, riders, rng), password)
    with httpx.Client(base_url=args.site, timeout=60) as client:
        api = Api(client, password)
        seed_trips(api, drivers, day, rng)
        seed_cards()
        seed_requests(api, riders, day)
    write_csv(drivers, riders, day)
    print("Done.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
