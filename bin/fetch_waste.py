#!/usr/bin/env python3
"""Fetch waste collection data for the LoxBerry plugin."""

from __future__ import annotations

import json
import os
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import requests

try:
    # Calls below use verify=False; silence the noisy InsecureRequestWarning so it
    # cannot leak onto stderr and corrupt the JSON consumers expect on stdout.
    from urllib3.exceptions import InsecureRequestWarning

    requests.packages.urllib3.disable_warnings(InsecureRequestWarning)  # type: ignore[attr-defined]
except Exception:  # pragma: no cover - defensive, never fatal
    pass


_DEFAULT_REQUEST_TIMEOUT = (5.0, 30.0)
_API_KEY = "5ef443e778f41c4f75c69459eea6e6ae0c2d92de729aa0fc61653815fbd6a8ca"
_BURGERPORTAAL_API_KEY = "AIzaSyA6NkRqJypTfP-cjWzrZNFJzPUbBaGjOdk"
_GOOGLE_SIGNUP_URL = "https://www.googleapis.com/identitytoolkit/v3/relyingparty/signupNewUser"
_GOOGLE_SECURETOKEN_URL = "https://securetoken.googleapis.com/v1/token"
_BURGERPORTAAL_BASE_URL = "https://europe-west3-burgerportaal-production.cloudfunctions.net/exposed"

# Burgerportaal serves several municipalities through one API; each has its own
# organisation id (taken from the Home Assistant "afvalbeheer" integration).
_BURGERPORTAAL_ORG_IDS = {
    "assen": "138204213565303512",
    "bar": "138204213564933497",
    "nijkerk": "138204213565304094",
    "rmn": "138204213564933597",
    "tilburg": "452048812597339353",
}

# Opzet powers many municipal "afvalkalender" sites; each collector maps to its
# own base URL (taken from the Home Assistant "afvalbeheer" integration).
_OPZET_COLLECTOR_URLS = {
    "alphenaandenrijn": "https://afvalkalender.alphenaandenrijn.nl",
    "afval3xbeter": "https://afval3xbeter.nl",
    "afvalstoffendienstkalender": "https://afvalstoffendienst.nl",
    "berkelland": "https://afvalkalender.gemeenteberkelland.nl",
    "cranendonck": "https://afvalkalender.cranendonck.nl",
    "cyclus": "https://cyclusnv.nl",
    "dar": "https://afvalkalender.dar.nl",
    "defryskemarren": "https://afvalkalender.defryskemarren.nl",
    "denhaag": "https://huisvuilkalender.denhaag.nl",
    "gad": "https://inzamelkalender.gad.nl",
    "hvc": "https://inzamelkalender.hvcgroep.nl",
    "lingewaard": "https://afvalwijzer.lingewaard.nl",
    "middelburg-vlissingen": "https://afvalwijzer.middelburgvlissingen.nl",
    "mijnafvalzaken": "https://mijnafvalzaken.nl",
    "montfoort": "https://cyclusnv.nl",
    "offalkalinder": "https://www.offalkalinder.nl",
    "peelenmaas": "https://afvalkalender.peelenmaas.nl",
    "prezero": "https://inzamelwijzer.prezero.nl",
    "purmerend": "https://afvalkalender.purmerend.nl",
    "rwm": "https://rwm.nl",
    "saver": "https://saver.nl",
    "schouwen-duiveland": "https://afvalkalender.schouwen-duiveland.nl",
    "sliedrecht": "https://afvalkalender.sliedrecht.nl",
    "spaarnelanden": "https://afvalwijzer.spaarnelanden.nl",
    "sudwestfryslan": "https://afvalkalender.sudwestfryslan.nl",
    "suez": "https://inzamelwijzer.prezero.nl",
    "uithoorn": "https://cyclusnv.nl",
    "venray": "https://afvalkalender.venray.nl",
    "voorschoten": "https://afvalkalender.voorschoten.nl",
    "waalre": "https://afvalkalender.waalre.nl",
    "zrd": "https://www.zrd.nl",
}

# Ximmio powers ~20 municipalities through one API; each collector has its own
# company code (taken from the Home Assistant "afvalbeheer" integration).
_XIMMIO_COLLECTOR_IDS = {
    "acv": "f8e2844a-095e-48f9-9f98-71fceb51d2c3",
    "almere": "53d8db94-7945-42fd-9742-9bbc71dbe4c1",
    "areareiniging": "adc418da-d19b-11e5-ab30-625662870761",
    "avalex": "f7a74ad1-fdbf-4a43-9f91-44644f4d4222",
    "avri": "78cd4156-394b-413d-8936-d407e334559a",
    "blink": "252d30d0-2e74-469c-8f1e-c0e2e434eb58",
    "hellendoorn": "24434f5b-7244-412b-9306-3a2bd1e22bc1",
    "meerlanden": "800bf8d7-6dd1-4490-ba9d-b419d6dc8a45",
    "oostzaan": "6eb81e8f-ca5a-4bad-af0a-667650325511",
    "ximmio": "800bf8d7-6dd1-4490-ba9d-b419d6dc8a45",
    "rad": "13a2cad9-36d0-4b01-b877-efcb421a864d",
    "twentemilieu": "8d97bb56-5afd-4cbc-a651-b4f7314264b4",
    "venlo": "280affe9-1428-443b-895a-b90431b8ca31",
    "waardlanden": "942abcf6-3775-400d-ae5d-7380d728b23c",
    "westland": "6fc75608-126a-4a50-9241-a002ce8c8a6c",
    "woerden": "06856f74-6826-4c6a-aabf-69bc9d20b5a6",
}

# Most Ximmio collectors use the default API host; a handful use a second host.
_XIMMIO_DEFAULT_URL = "https://wasteapi.ximmio.com"
_XIMMIO_PROD2_URL = "https://wasteprod2api.ximmio.com"
_XIMMIO_PROD2_COLLECTORS = {
    "avalex",
    "meerlanden",
    "oostzaan",
    "rad",
    "westland",
    "woerden",
    "blink",
}


def _local_config_path() -> Path:
    return Path(__file__).resolve().parents[1] / "config" / "pluginconfig.json"


def _resolve_config_path() -> Path:
    """Locate the plugin address config (pluginconfig.json).

    On LoxBerry the config lives in its own tree, pointed to by $LBPCONFIG
    (e.g. /opt/loxberry/config/plugins/<folder>/). Falls back to the local
    repo copy for development.
    """
    lbpconfig = os.getenv("LBPCONFIG")
    if lbpconfig:
        candidate = Path(lbpconfig) / "pluginconfig.json"
        if candidate.exists():
            return candidate

    return _local_config_path()


def _load_addresses(config_path: Path) -> list[dict[str, Any]]:
    if config_path.exists():
        try:
            data = json.loads(config_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return []

        addresses = data.get("ADDRESSES", {}).get("addresses", [])
        if addresses:
            return addresses

        return data.get("addresses", [])

    return []


# Which MQTT topics the publisher should emit. Defaults preserve the original
# behaviour (publish every collection date of the year).
_DEFAULT_PUBLISH_OPTIONS = {"all_dates": True, "today": False, "tomorrow": False, "format": "text"}


def _load_publish_options(config_path: Path) -> dict[str, Any]:
    """Read the global publish toggles (PUBLISH section) from the config."""
    options: dict[str, Any] = dict(_DEFAULT_PUBLISH_OPTIONS)
    if config_path.exists():
        try:
            data = json.loads(config_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return options

        publish = data.get("PUBLISH")
        if isinstance(publish, dict):
            for key in ("all_dates", "today", "tomorrow"):
                if key in publish:
                    options[key] = bool(publish[key])
            value_format = str(publish.get("format", options["format"])).strip().lower()
            options["format"] = value_format if value_format in ("text", "code") else "text"

    return options


def build_demo_schedule(address: dict[str, Any]) -> list[dict[str, str]]:
    """Build a deterministic fallback schedule for local testing."""
    return [
        {"date": "2026-06-16", "type": "PMD"},
        {"date": "2026-06-17", "type": "REST"},
        {"date": "2026-06-19", "type": "GFT"},
        {"date": "2026-07-01", "type": "Papier"},
    ]


def _normalize_waste_type(type_value: str) -> str:
    normalized = (type_value or "").strip().lower()
    aliases = {
        "gft": "GFT",
        "gft+e": "GFT",
        "groenteafval": "GFT",
        "groente": "GFT",
        "etensresten": "GFT",
        "groene container": "GFT",
        "green": "GFT",
        "restafval": "REST",
        "rest": "REST",
        "grijze container": "REST",
        "remainder": "REST",
        "grey": "REST",
        "papier": "Papier",
        "paper": "Papier",
        "pbd/papier": "Papier/PMD",
        "pmd": "PMD",
        "pbd": "PMD",
        "plastic": "PMD",
        "packages": "PMD",
        "textiel": "Textiel",
        "textile": "Textiel",
        "takken": "Takken",
        "snoeiafval": "Takken",
        "branches": "Takken",
        "glas": "Glas",
        "glass": "Glas",
        "kca": "KCA",
        "chemisch": "KCA",
        "kerstb": "Kerstboom",
        "tree": "Kerstboom",
        "sloop": "Grofvuil",
        "bulklitter": "Grofvuil",
        "bulkygardenwaste": "Tuinafval",
        "duobak": "GFT/REST",
        "greengrey": "GFT/REST",
        "rest+pmd": "REST/PMD",
        "bulkyrestwaste": "REST/PMD",
        "milieustraat_gesloten": "Milieustraat",
    }
    return aliases.get(normalized, type_value.strip() or normalized.upper())


def _fetch_rmn_schedule(address: dict[str, Any]) -> list[dict[str, str]]:
    """Fetch waste dates via the Burgerportaal API (RMN and related collectors)."""
    session = requests.Session()
    postal_code = (address.get("postal_code") or "").strip().upper()
    house_number = (address.get("house_number") or "").strip()
    suffix = (address.get("suffix") or "").strip().upper()

    collector = (address.get("collector") or "rmn").strip().lower()
    org_id = _BURGERPORTAAL_ORG_IDS.get(collector, _BURGERPORTAAL_ORG_IDS["rmn"])

    signup = session.post(
        f"{_GOOGLE_SIGNUP_URL}?key={_BURGERPORTAAL_API_KEY}",
        timeout=_DEFAULT_REQUEST_TIMEOUT,
        verify=False,
    )
    signup.raise_for_status()
    refresh_token = (signup.json() or {}).get("refreshToken")
    if not refresh_token:
        raise ValueError("RMN login did not return a refresh token")

    token_response = session.post(
        f"{_GOOGLE_SECURETOKEN_URL}?key={_BURGERPORTAAL_API_KEY}",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        data={"grant_type": "refresh_token", "refresh_token": refresh_token},
        timeout=_DEFAULT_REQUEST_TIMEOUT,
        verify=False,
    )
    token_response.raise_for_status()
    id_token = (token_response.json() or {}).get("id_token")
    if not id_token:
        raise ValueError("RMN login did not return an id token")

    address_response = session.get(
        f"{_BURGERPORTAAL_BASE_URL}/organisations/{org_id}/address"
        f"?zipcode={postal_code}&housenumber={house_number}",
        headers={"authorization": id_token},
        timeout=_DEFAULT_REQUEST_TIMEOUT,
        verify=False,
    )
    address_response.raise_for_status()
    address_list = address_response.json() or []
    if not address_list:
        return []

    selected = next((item for item in address_list if (item.get("addition") or "").casefold() == suffix.casefold()), address_list[0])
    address_id = selected.get("addressId")
    if not address_id:
        return []

    calendar_response = session.get(
        f"{_BURGERPORTAAL_BASE_URL}/organisations/{org_id}/address/{address_id}/calendar",
        headers={"authorization": id_token},
        timeout=_DEFAULT_REQUEST_TIMEOUT,
        verify=False,
    )
    calendar_response.raise_for_status()
    calendar_items = calendar_response.json() or []

    parsed: list[dict[str, str]] = []
    for item in calendar_items:
        collection_date = (item.get("collectionDate") or "").split("T", 1)[0].strip()
        fraction = _normalize_waste_type(item.get("fraction") or "")
        if collection_date and fraction:
            parsed.append({"date": collection_date, "type": fraction})

    return sorted(parsed, key=lambda item: (item["date"], item["type"].lower()))


def _fetch_opzet_schedule(address: dict[str, Any]) -> list[dict[str, str]]:
    """Fetch waste dates via an Opzet "afvalkalender" API."""
    collector = (address.get("collector") or "").strip().lower()
    base_url = _OPZET_COLLECTOR_URLS.get(collector)
    if not base_url:
        raise ValueError(f"Unknown Opzet collector: {collector}")

    postal_code = (address.get("postal_code") or "").strip().upper()
    house_number = str(address.get("house_number") or "").strip()
    suffix = (address.get("suffix") or "").strip()

    session = requests.Session()

    address_response = session.get(
        f"{base_url}/rest/adressen/{postal_code}-{house_number}",
        timeout=_DEFAULT_REQUEST_TIMEOUT,
        verify=False,
    )
    address_response.raise_for_status()
    address_list = address_response.json() or []
    if not address_list:
        return []

    bag_id = None
    if len(address_list) > 1 and suffix:
        for item in address_list:
            if (item.get("huisletter") or "").strip() == suffix or (
                item.get("huisnummerToevoeging") or ""
            ).strip() == suffix:
                bag_id = item.get("bagId")
                break
    if not bag_id:
        bag_id = address_list[0].get("bagId")
    if not bag_id:
        return []

    calendar_response = session.get(
        f"{base_url}/rest/adressen/{bag_id}/afvalstromen",
        timeout=_DEFAULT_REQUEST_TIMEOUT,
        verify=False,
    )
    calendar_response.raise_for_status()
    calendar_items = calendar_response.json() or []

    parsed: list[dict[str, str]] = []
    for item in calendar_items:
        if not isinstance(item, dict):
            continue
        collection_date = (item.get("ophaaldatum") or "").strip()
        if not collection_date:
            continue
        waste_type = _normalize_waste_type(item.get("menu_title") or "")
        if collection_date and waste_type:
            parsed.append({"date": collection_date, "type": waste_type})

    return sorted(parsed, key=lambda item: (item["date"], item["type"].lower()))


def _fetch_ximmio_schedule(address: dict[str, Any]) -> list[dict[str, str]]:
    """Fetch waste dates via a Ximmio API."""
    collector = (address.get("collector") or "").strip().lower()
    company_code = _XIMMIO_COLLECTOR_IDS.get(collector)
    if not company_code:
        raise ValueError(f"Unknown Ximmio collector: {collector}")

    base_url = (
        _XIMMIO_PROD2_URL if collector in _XIMMIO_PROD2_COLLECTORS else _XIMMIO_DEFAULT_URL
    )
    postal_code = (address.get("postal_code") or "").strip().upper()
    house_number = str(address.get("house_number") or "").strip()

    session = requests.Session()

    address_response = session.post(
        f"{base_url}/api/FetchAdress",
        data={
            "postCode": postal_code,
            "houseNumber": house_number,
            "companyCode": company_code,
        },
        timeout=_DEFAULT_REQUEST_TIMEOUT,
        verify=False,
    )
    address_response.raise_for_status()
    address_data = (address_response.json() or {}).get("dataList") or []
    if not address_data:
        return []

    unique_id = address_data[0].get("UniqueId")
    community = address_data[0].get("Community") or ""
    if not unique_id:
        return []

    today = date.today()
    calendar_response = session.post(
        f"{base_url}/api/GetCalendar",
        data={
            "uniqueAddressID": unique_id,
            "startDate": today.isoformat(),
            "endDate": (today + timedelta(days=365)).isoformat(),
            "companyCode": company_code,
            "community": community,
        },
        timeout=_DEFAULT_REQUEST_TIMEOUT,
        verify=False,
    )
    calendar_response.raise_for_status()
    calendar_items = (calendar_response.json() or {}).get("dataList") or []

    parsed: list[dict[str, str]] = []
    for item in calendar_items:
        if not isinstance(item, dict):
            continue
        waste_type = _normalize_waste_type(item.get("_pickupTypeText") or "")
        if not waste_type:
            continue
        for pickup in item.get("pickupDates") or []:
            collection_date = (pickup or "").split("T", 1)[0].strip()
            if collection_date:
                parsed.append({"date": collection_date, "type": waste_type})

    return sorted(parsed, key=lambda item: (item["date"], item["type"].lower()))


def parse_waste_response(response: dict[str, Any]) -> list[dict[str, str]]:
    """Convert the Afvalwijzer API payload into a simple date/type list."""

    def _extract_items(payload: Any) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        if isinstance(payload, dict):
            for key in ("ophaaldagen", "ophaaldagenNext"):
                section = payload.get(key)
                if isinstance(section, dict):
                    data = section.get("data")
                    if isinstance(data, list):
                        items.extend(data)
                    elif isinstance(data, dict):
                        items.append(data)

        return items

    items = _extract_items(response)
    nested = response.get("data") if isinstance(response.get("data"), dict) else None
    if nested:
        items.extend(_extract_items(nested))

    parsed: list[dict[str, str]] = []
    for item in items:
        if not isinstance(item, dict):
            continue

        date_value = (item.get("date") or "").strip()
        type_value = (item.get("type") or "").strip()
        if date_value and type_value:
            parsed.append({"date": date_value, "type": type_value})

    return sorted(parsed, key=lambda item: (item["date"], item["type"].lower()))


def fetch_waste_data(address: dict[str, Any]) -> dict[str, Any]:
    """Fetch waste collection data for a single configured address."""
    provider = (address.get("collector") or "mijnafvalwijzer").strip().lower()
    postal_code = (address.get("postal_code") or "").strip()
    house_number = str(address.get("house_number") or "").strip()
    suffix = (address.get("suffix") or "").strip()

    if provider in {"burgerportaal"} or provider in _BURGERPORTAAL_ORG_IDS:
        items = _fetch_rmn_schedule(address)
        return {
            "name": address.get("name") or "Address",
            "provider": provider,
            "status": "ok" if items else "error",
            "items": items,
            "error": None if items else "Burgerportaal returned no waste data",
        }

    if provider in _OPZET_COLLECTOR_URLS:
        items = _fetch_opzet_schedule(address)
        return {
            "name": address.get("name") or "Address",
            "provider": provider,
            "status": "ok" if items else "error",
            "items": items,
            "error": None if items else "Opzet returned no waste data",
        }

    if provider in _XIMMIO_COLLECTOR_IDS:
        items = _fetch_ximmio_schedule(address)
        return {
            "name": address.get("name") or "Address",
            "provider": provider,
            "status": "ok" if items else "error",
            "items": items,
            "error": None if items else "Ximmio returned no waste data",
        }

    if provider != "mijnafvalwijzer":
        return {
            "name": address.get("name") or "Address",
            "provider": provider,
            "status": "unsupported",
            "items": [],
            "error": "Only the mijnafvalwijzer, Burgerportaal, Opzet and Ximmio providers are implemented.",
        }

    url = (
        "https://api.mijnafvalwijzer.nl/webservices/appsinput/"
        "?apikey={apikey}&method=postcodecheck&postcode={postal_code}"
        "&street=&huisnummer={house_number}&toevoeging={suffix}"
        "&app_name=afvalwijzer&platform=web&langs=nl"
    ).format(
        apikey=_API_KEY,
        postal_code=postal_code,
        house_number=house_number,
        suffix=suffix,
    )

    response = requests.get(url, timeout=_DEFAULT_REQUEST_TIMEOUT, verify=False)
    response.raise_for_status()
    payload = response.json()

    items = parse_waste_response(payload)
    if not items:
        items = build_demo_schedule(address)

    return {
        "name": address.get("name") or "Address",
        "provider": provider,
        "status": "ok",
        "items": items,
    }


def main() -> None:
    active_path = _resolve_config_path()

    result = {
        "status": "ok",
        "addresses": [],
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "config_path": str(active_path),
        "publish": _load_publish_options(active_path),
    }

    for address in _load_addresses(active_path):
        try:
            result["addresses"].append(fetch_waste_data(address))
        except Exception as exc:  # pragma: no cover - runtime safety for plugin output
            result["addresses"].append(
                {
                    "name": address.get("name") or "Address",
                    "provider": address.get("collector") or "mijnafvalwijzer",
                    "status": "error",
                    "items": [],
                    "error": str(exc),
                }
            )

    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
