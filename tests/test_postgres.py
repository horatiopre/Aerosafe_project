"""Tests sur un schéma temporaire isolé, sans modifier les tables du projet."""
import os
import unittest
import uuid
from pathlib import Path
from aerosafe.observations import load_file, timestamp
from aerosafe import storage

SAMPLE = Path(__file__).resolve().parents[1] / "data" / "sample_observations.jsonl"

@unittest.skipUnless(os.environ.get("AEROSAFE_INTEGRATION") == "1",
                     "PostgreSQL requis : définir AEROSAFE_INTEGRATION=1")
class PostgreSQLTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from psycopg import sql
        cls.conn = storage.connect()
        cls.conn.autocommit = True
        cls.schema = "aerosafe_test_" + uuid.uuid4().hex
        cls.conn.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(cls.schema)))
        cls.addClassCleanup(cls.cleanup_schema)
        cls.conn.execute(sql.SQL("SET search_path TO {}").format(sql.Identifier(cls.schema)))
        storage.migrate(cls.conn)

    @classmethod
    def cleanup_schema(cls):
        from psycopg import sql
        try:
            cls.conn.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(cls.schema)))
        finally:
            cls.conn.close()

    def setUp(self):
        # CASCADE : les tables des autres lots (alertes) référencent les observations.
        self.conn.execute("TRUNCATE observation, aeronef CASCADE")
        self.records = load_file(SAMPLE)

    def test_repeated_import_is_idempotent(self):
        first = storage.import_records(self.conn, self.records)
        second = storage.import_records(self.conn, self.records)
        self.assertEqual(first, {"lues": 7, "ajoutees": 6, "deja_presentes": 1})
        self.assertEqual(second, {"lues": 7, "ajoutees": 0, "deja_presentes": 7})
        self.assertEqual(storage.counts(self.conn), {"aeronefs": 2, "observations": 6})

    def test_trajectory_is_sorted_and_preserves_missing_altitude(self):
        storage.import_records(self.conn, self.records)
        result = storage.trajectory(self.conn, "a0b1c2")
        self.assertEqual([row["position_time"] for row in result],
                         ["2026-01-01T10:00:00Z", "2026-01-01T10:00:10Z", "2026-01-01T10:00:20Z"])
        self.assertIsNone(result[1]["baro_altitude_m"])
        result = storage.trajectory(self.conn, "a0b1c2", start=timestamp("2026-01-01T10:00:10Z", "start"),
                                    end=timestamp("2026-01-01T10:00:20Z", "end"))
        self.assertEqual(len(result), 1)

    def test_migration_can_be_run_twice(self):
        self.assertEqual(storage.migrate(self.conn), [])
        expected = len(list(storage.MIGRATIONS.glob("*.sql")))
        self.assertEqual(self.conn.execute("SELECT count(*) FROM schema_migration").fetchone()[0], expected)

    def test_failed_batch_is_rolled_back(self):
        from psycopg.errors import CheckViolation
        bad = dict(self.records[0], icao24="INVALID")
        with self.assertRaises(CheckViolation):
            storage.import_records(self.conn, [self.records[0], bad])
        self.assertEqual(storage.counts(self.conn), {"aeronefs": 0, "observations": 0})

    def test_new_contact_does_not_repeat_the_same_trajectory_point(self):
        storage.import_records(self.conn, self.records)
        updated = dict(self.records[0], last_contact=timestamp("2026-01-01T10:00:25Z", "contact"))
        storage.import_records(self.conn, [updated])
        self.assertEqual(storage.counts(self.conn)["observations"], 7)
        result = storage.trajectory(self.conn, "a0b1c2")
        self.assertEqual(len(result), 3)
        self.assertEqual(result[-1]["last_contact"], "2026-01-01T10:00:25Z")

    def test_search_by_identifier_or_callsign_ignores_case(self):
        storage.import_records(self.conn, self.records)
        by_id = storage.search_aircraft(self.conn, "A0B", "synthetic")
        self.assertEqual([row["icao24"] for row in by_id], ["a0b1c2"])
        by_callsign = storage.search_aircraft(self.conn, "fict", "synthetic")
        self.assertEqual({row["callsign"] for row in by_callsign}, {"FICT01", "FICT02"})
        self.assertEqual(storage.search_aircraft(self.conn, "zzz", "synthetic"), [])
        self.assertEqual(storage.search_aircraft(self.conn, "fict", "opensky"), [])
        # Le joker SQL % est cherché comme un caractère ordinaire.
        self.assertEqual(storage.search_aircraft(self.conn, "%", "synthetic"), [])
        with self.assertRaises(ValueError):
            storage.search_aircraft(self.conn, "  ", "synthetic")

    def test_aircraft_summary_and_unknown_aircraft(self):
        storage.import_records(self.conn, self.records)
        summary = storage.aircraft(self.conn, "A0B1C2", "synthetic")
        self.assertEqual(summary["observation_count"], 3)
        self.assertEqual(summary["position_count"], 3)
        self.assertEqual(summary["first_seen"], "2026-01-01T10:00:02Z")
        self.assertEqual(summary["last_seen"], "2026-01-01T10:00:22Z")
        self.assertIsNone(storage.aircraft(self.conn, "ffffff", "synthetic"))

    def test_latest_positions_returns_one_point_per_aircraft(self):
        storage.import_records(self.conn, self.records)
        result = storage.latest_positions(self.conn, "synthetic")
        self.assertEqual([row["icao24"] for row in result], ["a0b1c2", "d0e1f2"])
        self.assertTrue(all(row["position_time"] == "2026-01-01T10:00:20Z" for row in result))
        self.assertEqual(storage.latest_positions(self.conn, "opensky"), [])

    def test_observations_keep_states_without_position(self):
        no_position = dict(self.records[0], position_time=None, latitude_deg=None,
                           longitude_deg=None,
                           last_contact=timestamp("2026-01-01T10:00:30Z", "contact"))
        storage.import_records(self.conn, self.records + [no_position])
        result = storage.observations(self.conn, "a0b1c2", "synthetic")
        self.assertEqual(len(result), 4)
        self.assertIsNone(result[-1]["latitude_deg"])
        self.assertEqual(len(storage.trajectory(self.conn, "a0b1c2")), 3)
        window = storage.observations(self.conn, "a0b1c2", "synthetic",
                                      start=timestamp("2026-01-01T10:00:12Z", "start"),
                                      end=timestamp("2026-01-01T10:00:30Z", "end"))
        self.assertEqual([row["last_contact"] for row in window],
                         ["2026-01-01T10:00:12Z", "2026-01-01T10:00:22Z"])

    def test_statistics_count_missing_values_without_replacing_them(self):
        storage.import_records(self.conn, self.records)
        stats = storage.statistics(self.conn, "a0b1c2", "synthetic")
        self.assertEqual(stats["observation_count"], 3)
        self.assertEqual(stats["altitude_missing"], 1)
        self.assertEqual(stats["altitude_min"], 1000)
        self.assertEqual(stats["altitude_mean"], 1010)
        self.assertEqual(stats["velocity_max"], 102)
        empty = storage.statistics(self.conn, "a0b1c2", "synthetic",
                                   start=timestamp("2027-01-01T00:00:00Z", "start"))
        self.assertEqual(empty["observation_count"], 0)
        self.assertIsNone(empty["altitude_mean"])

    def test_freshness_reports_volumes_and_last_contact(self):
        storage.import_records(self.conn, self.records)
        state = storage.freshness(self.conn, "synthetic")
        self.assertEqual((state["observation_count"], state["aircraft_count"]), (6, 2))
        self.assertEqual(state["last_contact"], "2026-01-01T10:00:22Z")
        self.assertEqual(state["last_ingest_mode"], "replay")
        self.assertEqual(storage.freshness(self.conn, "opensky")["observation_count"], 0)

    def test_invalid_source_and_period_are_refused(self):
        with self.assertRaises(ValueError):
            storage.latest_positions(self.conn, "autre")
        with self.assertRaises(ValueError):
            storage.observations(self.conn, "a0b1c2", "synthetic",
                                 start=timestamp("2026-01-02T00:00:00Z", "start"),
                                 end=timestamp("2026-01-01T00:00:00Z", "end"))

if __name__ == "__main__":
    unittest.main()
