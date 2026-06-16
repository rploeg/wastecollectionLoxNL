"""End-to-end tests that simulate the exact LoxBerry pipeline.

The plugin runs two scripts in sequence (both from the web UI and from cron):

    python3 fetch_waste.py   > status.json    # uses $LBPCONFIG/pluginconfig.json
    python3 publish_mqtt.py  status.json      # publishes every item as an MQTT topic

These tests run that same flow in-process with the network and broker mocked,
so every regression that broke a real upload is caught locally first.
"""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

import bin.fetch_waste as fetch_waste
import bin.publish_mqtt as publish_mqtt


SAMPLE_CONFIG = {
    "ADDRESSES": {
        "addresses": [
            {
                "name": "Austerlitz",
                "postal_code": "3711DB",
                "house_number": "3",
                "suffix": "",
                "collector": "rmn",
                "reminder_days": 1,
                "loxone_enabled": True,
            }
        ]
    }
}

SAMPLE_SCHEDULE = [
    {"date": "2026-06-16", "type": "PMD"},
    {"date": "2026-06-17", "type": "REST"},
]


class EndToEndPipelineTests(unittest.TestCase):
    def _run_fetch(self, config_dir: Path) -> str:
        """Run fetch_waste.main() the way LoxBerry does and capture stdout."""
        (config_dir / "pluginconfig.json").write_text(
            json.dumps(SAMPLE_CONFIG), encoding="utf-8"
        )
        buffer = io.StringIO()
        with mock.patch.dict("os.environ", {"LBPCONFIG": str(config_dir)}), \
             mock.patch("bin.fetch_waste._fetch_rmn_schedule", return_value=list(SAMPLE_SCHEDULE)), \
             redirect_stdout(buffer):
            fetch_waste.main()
        return buffer.getvalue()

    def test_full_pipeline_publishes_every_item(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            status_json = self._run_fetch(tmp_path)

            # The fetch output must be valid JSON (this is what the user's
            # "Expecting value: line 1 column 1" error was about).
            data = json.loads(status_json)
            self.assertEqual(data["status"], "ok")
            self.assertEqual(len(data["addresses"]), 1)
            self.assertEqual(data["addresses"][0]["items"], SAMPLE_SCHEDULE)

            # status.json is written to disk, then publish reads it back.
            status_path = tmp_path / "status.json"
            status_path.write_text(status_json, encoding="utf-8")

            published: list[tuple[str, str]] = []

            def fake_single(topic, value, **kwargs):
                published.append((topic, value))
                self.assertTrue(kwargs.get("retain"))

            out = io.StringIO()
            with mock.patch("bin.publish_mqtt.publish.single", side_effect=fake_single), \
                 mock.patch("bin.publish_mqtt.read_loxberry_mqtt_config", return_value={}), \
                 mock.patch.object(publish_mqtt.sys, "argv", ["publish_mqtt.py", str(status_path)]), \
                 redirect_stdout(out):
                publish_mqtt.main()

            self.assertEqual(
                published,
                [
                    ("wastecollection/austerlitz/2026-06-16", "PMD"),
                    ("wastecollection/austerlitz/2026-06-17", "REST"),
                ],
            )
            summary = json.loads(out.getvalue())
            self.assertEqual(summary["published"], 2)
            self.assertTrue(summary["retain"])

    def test_pipeline_uses_broker_credentials_from_loxberry(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            status_json = self._run_fetch(tmp_path)
            status_path = tmp_path / "status.json"
            status_path.write_text(status_json, encoding="utf-8")

            captured_auth: dict[str, object] = {}

            def fake_single(topic, value, **kwargs):
                captured_auth["auth"] = kwargs.get("auth")

            cred = {"host": "localhost", "port": 1883, "username": "loxberry", "password": "secret"}
            with mock.patch("bin.publish_mqtt.publish.single", side_effect=fake_single), \
                 mock.patch("bin.publish_mqtt.read_loxberry_mqtt_config", return_value=cred), \
                 mock.patch.object(publish_mqtt.sys, "argv", ["publish_mqtt.py", str(status_path)]), \
                 redirect_stdout(io.StringIO()):
                publish_mqtt.main()

            self.assertEqual(
                captured_auth["auth"],
                {"username": "loxberry", "password": "secret"},
            )

    def test_publish_reports_clear_error_on_empty_status_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            status_path = Path(tmp) / "status.json"
            status_path.write_text("", encoding="utf-8")

            err = io.StringIO()
            with mock.patch.object(publish_mqtt.sys, "argv", ["publish_mqtt.py", str(status_path)]), \
                 mock.patch.object(publish_mqtt.sys, "stderr", err):
                with self.assertRaises(SystemExit):
                    publish_mqtt.main()

            message = err.getvalue()
            self.assertIn("empty", message.lower())

    def test_publish_reports_clear_error_on_html_status_file(self) -> None:
        # Reproduces the corrupt-status case: stderr/HTML leaked into status.json.
        with tempfile.TemporaryDirectory() as tmp:
            status_path = Path(tmp) / "status.json"
            status_path.write_text("<!DOCTYPE html><html>oops</html>", encoding="utf-8")

            err = io.StringIO()
            with mock.patch.object(publish_mqtt.sys, "argv", ["publish_mqtt.py", str(status_path)]), \
                 mock.patch.object(publish_mqtt.sys, "stderr", err):
                with self.assertRaises(SystemExit):
                    publish_mqtt.main()

            message = err.getvalue()
            self.assertIn("not valid json", message.lower())


if __name__ == "__main__":
    unittest.main()
