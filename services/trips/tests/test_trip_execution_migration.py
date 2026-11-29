"""The lifecycle migration is reversible and agrees with Trips' table metadata."""

import asyncio
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect
from sqlalchemy.ext.asyncio import create_async_engine

from trips.adapters.persistence.tables import trip_passengers


async def verify_schema(url: str) -> None:
    engine = create_async_engine(url)
    async with engine.connect() as connection:

        def verify(sync_connection: object) -> None:
            inspector = inspect(sync_connection)
            columns = inspector.get_columns("trip_passengers", schema="trips")
            assert {c["name"] for c in columns} == set(trip_passengers.c.keys())
            constraints = inspector.get_check_constraints("trip_passengers", schema="trips")
            assert {c["name"] for c in constraints} == {
                "ck_trip_passengers_valid_status",
                "ck_trip_passengers_valid_marked_at",
                "ck_trip_passengers_valid_pickup_order",
            }
            assert "ix_trip_passengers_trip_id" not in {
                index["name"] for index in inspector.get_indexes("trip_passengers", schema="trips")
            }
            assert ["trip_id", "rider_id"] in [
                constraint["column_names"]
                for constraint in inspector.get_unique_constraints(
                    "trip_passengers", schema="trips"
                )
            ]
            assert {c["name"] for c in inspector.get_columns("trips", schema="trips")} >= {
                "started_at",
                "completed_at",
            }
            assert "ck_trips_valid_execution_times" in {
                c["name"] for c in inspector.get_check_constraints("trips", schema="trips")
            }

        await connection.run_sync(verify)
    await engine.dispose()


def test_lifecycle_migration_round_trip(trips_database: str) -> None:
    config = Config()
    config.set_main_option(
        "script_location", str(Path(__file__).resolve().parents[1] / "migrations")
    )
    asyncio.run(verify_schema(trips_database))
    command.downgrade(config, "7da7a5edbcf9")
    command.upgrade(config, "head")
    asyncio.run(verify_schema(trips_database))
