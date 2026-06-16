import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

from bin.publish_mqtt import build_topics, publish_topics, read_loxberry_mqtt_config


class BuildTopicsTests(unittest.TestCase):
    def test_build_topics_creates_one_topic_per_collection_item(self) -> None:
        result = {
            "name": "Austerlitz",
            "items": [
                {"date": "2026-06-16", "type": "PMD"},
                {"date": "2026-06-17", "type": "REST"},
            ],
        }

        topics = build_topics(result)

        self.assertEqual(
            topics,
            [
                ("wastecollection/austerlitz/2026-06-16", "PMD"),
                ("wastecollection/austerlitz/2026-06-17", "REST"),
            ],
        )

    def test_build_topics_publishes_today_and_tomorrow_flags(self) -> None:
        result = {
            "publish": {"all_dates": False, "today": True, "tomorrow": True},
            "name": "Austerlitz",
            "items": [
                {"date": "2026-06-16", "type": "PMD"},
                {"date": "2026-06-17", "type": "REST"},
                {"date": "2026-06-30", "type": "GFT"},
            ],
        }

        topics = build_topics(result, today=date(2026, 6, 16))

        self.assertEqual(
            topics,
            [
                ("wastecollection/austerlitz/today", "PMD"),
                ("wastecollection/austerlitz/tomorrow", "REST"),
            ],
        )

    def test_build_topics_joins_multiple_types_on_same_day(self) -> None:
        result = {
            "publish": {"all_dates": False, "today": True, "tomorrow": True},
            "name": "Austerlitz",
            "items": [
                {"date": "2026-06-16", "type": "PMD"},
                {"date": "2026-06-16", "type": "GFT"},
            ],
        }

        topics = build_topics(result, today=date(2026, 6, 16))

        self.assertEqual(
            topics,
            [
                ("wastecollection/austerlitz/today", "PMD, GFT"),
                ("wastecollection/austerlitz/tomorrow", ""),
            ],
        )

    def test_build_topics_publishes_numeric_codes(self) -> None:
        result = {
            "publish": {"all_dates": False, "today": True, "tomorrow": True, "format": "code"},
            "name": "Austerlitz",
            "items": [
                {"date": "2026-06-16", "type": "REST"},
                {"date": "2026-06-16", "type": "GFT"},
                {"date": "2026-06-17", "type": "PMD"},
            ],
        }

        topics = build_topics(result, today=date(2026, 6, 16))

        self.assertEqual(
            topics,
            [
                ("wastecollection/austerlitz/today", "1,2"),
                ("wastecollection/austerlitz/tomorrow", "3"),
            ],
        )

    def test_build_topics_code_format_uses_zero_when_nothing_collected(self) -> None:
        result = {
            "publish": {"all_dates": False, "today": True, "tomorrow": True, "format": "code"},
            "name": "Austerlitz",
            "items": [
                {"date": "2026-06-20", "type": "REST"},
            ],
        }

        topics = build_topics(result, today=date(2026, 6, 16))

        self.assertEqual(
            topics,
            [
                ("wastecollection/austerlitz/today", "0"),
                ("wastecollection/austerlitz/tomorrow", "0"),
            ],
        )

    def test_build_topics_can_combine_all_dates_with_today(self) -> None:
        result = {
            "publish": {"all_dates": True, "today": True, "tomorrow": False},
            "name": "Home",
            "items": [
                {"date": "2026-06-16", "type": "PMD"},
            ],
        }

        topics = build_topics(result, today=date(2026, 6, 16))

        self.assertEqual(
            topics,
            [
                ("wastecollection/home/2026-06-16", "PMD"),
                ("wastecollection/home/today", "PMD"),
            ],
        )

    def test_build_topics_disables_date_topics_when_all_dates_off(self) -> None:
        result = {
            "publish": {"all_dates": False, "today": False, "tomorrow": False},
            "name": "Home",
            "items": [{"date": "2026-06-16", "type": "PMD"}],
        }

        self.assertEqual(build_topics(result, today=date(2026, 6, 16)), [])


class PublishTopicsTests(unittest.TestCase):
    def test_publish_topics_falls_back_to_mosquitto_cli_when_paho_fails(self) -> None:
        topics = [("wastecollection/austerlitz/2026-06-16", "PMD")]

        with mock.patch("bin.publish_mqtt.publish.single", side_effect=ConnectionError("no broker")), \
             mock.patch("bin.publish_mqtt.shutil.which", return_value="/usr/bin/mosquitto_pub") as which_mock, \
             mock.patch("bin.publish_mqtt.subprocess.run") as run_mock:
            publish_topics(topics, hostname="localhost", port=1883)

        which_mock.assert_called_once_with("mosquitto_pub")
        run_mock.assert_called_once_with(
            ["/usr/bin/mosquitto_pub", "-h", "localhost", "-p", "1883", "-t", "wastecollection/austerlitz/2026-06-16", "-m", "PMD", "-r"],
            check=True,
            capture_output=True,
            text=True,
        )

    def test_publish_topics_raises_error_if_all_publish_methods_fail(self) -> None:
        topics = [("wastecollection/austerlitz/2026-06-16", "PMD")]

        with mock.patch("bin.publish_mqtt.publish.single", side_effect=ConnectionError("no broker")), \
             mock.patch("bin.publish_mqtt.shutil.which", return_value=None), \
             mock.patch("bin.publish_mqtt.subprocess.run", side_effect=FileNotFoundError("missing cli")):
            with self.assertRaises(RuntimeError):
                publish_topics(topics, hostname="localhost", port=1883)


class LoxberryConfigTests(unittest.TestCase):
    def test_read_loxberry_mqtt_config_extracts_broker_credentials(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            general = Path(tmp) / "general.json"
            general.write_text(
                json.dumps(
                    {
                        "Mqtt": {
                            "Brokerhost": "localhost",
                            "Brokerport": "1883",
                            "Brokeruser": "loxberry",
                            "Brokerpass": "secret",
                        }
                    }
                ),
                encoding="utf-8",
            )
            with mock.patch.dict("os.environ", {"LBSCONFIG": tmp}):
                cred = read_loxberry_mqtt_config()

        self.assertEqual(
            cred,
            {"host": "localhost", "port": 1883, "username": "loxberry", "password": "secret"},
        )

    def test_read_loxberry_mqtt_config_returns_empty_when_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.dict("os.environ", {"LBSCONFIG": tmp}):
                self.assertEqual(read_loxberry_mqtt_config(), {})


if __name__ == "__main__":
    unittest.main()
