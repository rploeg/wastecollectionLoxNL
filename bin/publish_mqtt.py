#!/usr/bin/env python3
"""Publish waste collection items to MQTT topics for LoxBerry/Loxone."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path
from typing import Any

try:
    import paho.mqtt.publish as publish
except Exception:  # pragma: no cover - runtime dependency
    publish = None


def _slugify(value: str) -> str:
    value = value.strip().lower()
    value = re.sub(r"[^a-z0-9]+", "_", value)
    return value.strip("_") or "address"


# Numeric codes for the today/tomorrow topics, so Loxone can branch on a plain
# number instead of comparing text. 0 means "nothing collected".
WASTE_TYPE_CODES = {
    "rest": 1,
    "gft": 2,
    "pmd": 3,
    "papier": 4,
    "textiel": 5,
    "glas": 6,
    "takken": 7,
    "kca": 8,
    "grofvuil": 9,
    "kerstboom": 10,
    "tuinafval": 11,
}


def _waste_type_code(waste_type: str) -> int | None:
    """Return the numeric code for a waste type, or None when unknown."""
    return WASTE_TYPE_CODES.get((waste_type or "").strip().lower())


def read_loxberry_mqtt_config() -> dict[str, Any]:
    """Read the broker connection details from LoxBerry's general.json.

    LoxBerry stores the MQTT Gateway broker host/port/credentials in the
    system general.json under the "Mqtt" key (Brokerhost, Brokerport,
    Brokeruser, Brokerpass). Returns an empty dict when not running on
    LoxBerry or the file cannot be read.
    """
    config_dir = os.getenv("LBSCONFIG") or "/opt/loxberry/config/system"
    config_path = Path(config_dir) / "general.json"
    try:
        data = json.loads(config_path.read_text(encoding="utf-8"))
    except Exception:
        return {}

    mqtt = data.get("Mqtt") if isinstance(data, dict) else None
    if not isinstance(mqtt, dict):
        return {}

    result: dict[str, Any] = {}
    if mqtt.get("Brokerhost"):
        result["host"] = str(mqtt["Brokerhost"])
    if mqtt.get("Brokerport"):
        result["port"] = int(str(mqtt["Brokerport"]))
    if mqtt.get("Brokeruser"):
        result["username"] = str(mqtt["Brokeruser"])
    if mqtt.get("Brokerpass"):
        result["password"] = str(mqtt["Brokerpass"])
    return result


def build_topics(result: dict[str, Any], *, today: date | None = None) -> list[tuple[str, str]]:
    """Build MQTT topics for all configured addresses.

    Depending on the plugin's publish options (carried in ``result["publish"]``)
    this emits any combination of:

    * ``<prefix>/<address>/<date>`` -> waste type, for every collection this year
      (``all_dates``).
    * ``<prefix>/<address>/today`` -> waste type(s) collected today (``today``).
    * ``<prefix>/<address>/tomorrow`` -> waste type(s) collected tomorrow
      (``tomorrow``).

    The today/tomorrow value format depends on ``options["format"]``:

    * ``"text"`` (default) -> the waste type name(s), joined with ", ". An empty
      string is published when nothing is collected.
    * ``"code"`` -> the numeric code(s) from :data:`WASTE_TYPE_CODES`, joined with
      ",". ``"0"`` is published when nothing is collected.

    Publishing an empty/zero value on quiet days lets retained values reset on the
    next daily run.
    """
    today = today if today is not None else date.today()
    tomorrow = today + timedelta(days=1)
    today_str = today.isoformat()
    tomorrow_str = tomorrow.isoformat()

    options = result.get("publish") if isinstance(result, dict) else None
    if not isinstance(options, dict):
        options = {}
    publish_all = bool(options.get("all_dates", True))
    publish_today = bool(options.get("today", False))
    publish_tomorrow = bool(options.get("tomorrow", False))
    value_format = str(options.get("format", "text")).strip().lower()
    if value_format not in ("text", "code"):
        value_format = "text"

    def _format_day(types: list[str]) -> str:
        if value_format == "code":
            codes = [str(_waste_type_code(t)) for t in types if _waste_type_code(t) is not None]
            return ",".join(codes) if codes else "0"
        return ", ".join(types)

    entries: list[dict[str, Any]] = []

    if isinstance(result.get("addresses"), list):
        entries.extend(item for item in result["addresses"] if isinstance(item, dict))
    elif isinstance(result, dict):
        entries.append(result)

    prefix = os.getenv("WASTE_MQTT_PREFIX", "wastecollection")
    topics: list[tuple[str, str]] = []
    for entry in entries:
        name = (entry.get("name") or "Address").strip()
        base = f"{prefix}/{_slugify(name)}"

        items = [item for item in (entry.get("items") or []) if isinstance(item, dict)]

        if publish_all:
            for item in items:
                collection_date = (item.get("date") or "").strip()
                waste_type = (item.get("type") or "").strip()
                if collection_date and waste_type:
                    topics.append((f"{base}/{collection_date}", waste_type))

        if publish_today or publish_tomorrow:
            today_types: list[str] = []
            tomorrow_types: list[str] = []
            for item in items:
                collection_date = (item.get("date") or "").strip()
                waste_type = (item.get("type") or "").strip()
                if not collection_date or not waste_type:
                    continue
                if collection_date == today_str and waste_type not in today_types:
                    today_types.append(waste_type)
                if collection_date == tomorrow_str and waste_type not in tomorrow_types:
                    tomorrow_types.append(waste_type)

            if publish_today:
                topics.append((f"{base}/today", _format_day(today_types)))
            if publish_tomorrow:
                topics.append((f"{base}/tomorrow", _format_day(tomorrow_types)))

    return topics


def publish_topics(
    topics: list[tuple[str, str]],
    *,
    hostname: str,
    port: int,
    username: str | None = None,
    password: str | None = None,
    retain: bool = True,
) -> None:
    """Publish topics using paho-mqtt, and fall back to mosquitto_pub when available."""
    publish_error = None
    if publish is None:
        publish_error = RuntimeError("paho-mqtt is not installed")

    auth = {"username": username, "password": password} if username else None
    last_error: Exception | None = None

    if publish is not None:
        for topic, value in topics:
            try:
                publish.single(
                    topic,
                    value,
                    hostname=hostname,
                    port=port,
                    keepalive=60,
                    retain=retain,
                    auth=auth,
                )
            except Exception as exc:
                last_error = exc
                break
        if last_error is None:
            return

    mosquitto_pub = shutil.which("mosquitto_pub")
    if mosquitto_pub is None:
        if publish_error is not None:
            raise RuntimeError("paho-mqtt is not installed") from publish_error
        raise RuntimeError("MQTT publish failed and mosquitto_pub is not available") from last_error

    for topic, value in topics:
        command = [mosquitto_pub, "-h", hostname, "-p", str(port), "-t", topic, "-m", value]
        if retain:
            command.append("-r")
        if username:
            command += ["-u", username, "-P", password or ""]
        try:
            subprocess.run(
                command,
                check=True,
                capture_output=True,
                text=True,
            )
        except subprocess.CalledProcessError as exc:
            raise RuntimeError(f"mosquitto_pub failed: {exc.stderr or exc.stdout or exc}") from exc


def main() -> None:
    try:
        payload_path = Path(sys.argv[1]) if len(sys.argv) > 1 else None
        if payload_path is None:
            raise ValueError("Usage: publish_mqtt.py <status.json>")

        raw = payload_path.read_text(encoding="utf-8-sig").strip()
        if not raw:
            raise ValueError(f"Status file is empty: {payload_path}")
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            preview = raw[:200].replace("\n", " ")
            raise ValueError(
                f"Status file is not valid JSON ({payload_path}): {exc}. Starts with: {preview!r}"
            ) from exc
        if not isinstance(data, dict):
            raise ValueError("Input is not a JSON object")

        topics = build_topics(data)
        lox = read_loxberry_mqtt_config()
        hostname = os.getenv("WASTE_MQTT_HOST") or lox.get("host") or "localhost"
        port = int(os.getenv("WASTE_MQTT_PORT") or lox.get("port") or 1883)
        username = os.getenv("WASTE_MQTT_USER") or lox.get("username") or None
        password = os.getenv("WASTE_MQTT_PASS") or lox.get("password") or None
        retain = os.getenv("WASTE_MQTT_RETAIN", "1") not in ("0", "false", "False", "")

        publish_topics(
            topics,
            hostname=hostname,
            port=port,
            username=username,
            password=password,
            retain=retain,
        )

        print(
            json.dumps(
                {
                    "published": len(topics),
                    "host": hostname,
                    "port": port,
                    "auth": bool(username),
                    "retain": retain,
                    "topics": [topic for topic, _ in topics],
                },
                indent=2,
            )
        )
    except Exception as exc:
        print(json.dumps({"status": "error", "error": str(exc)}), file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
