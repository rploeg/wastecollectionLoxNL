import unittest
from datetime import date, timedelta
from unittest.mock import Mock, patch

from bin.fetch_waste import (
    build_demo_schedule,
    fetch_waste_data,
    parse_waste_response,
    _fetch_opzet_schedule,
    _fetch_ximmio_schedule,
)


class FetchWasteDataTests(unittest.TestCase):
    def test_fetch_waste_data_uses_rmn_provider_path(self) -> None:
        with patch("bin.fetch_waste._fetch_rmn_schedule", return_value=[{"date": "2026-06-16", "type": "PMD"}]):
            result = fetch_waste_data({"name": "RMN Test", "collector": "rmn", "postal_code": "3711DB", "house_number": "3"})

        self.assertEqual(result["provider"], "rmn")
        self.assertEqual(result["items"], [{"date": "2026-06-16", "type": "PMD"}])

    def test_fetch_waste_data_uses_opzet_provider_path(self) -> None:
        with patch("bin.fetch_waste._fetch_opzet_schedule", return_value=[{"date": "2026-06-16", "type": "GFT"}]):
            result = fetch_waste_data({"name": "HVC Test", "collector": "hvc", "postal_code": "1442DB", "house_number": "1"})

        self.assertEqual(result["provider"], "hvc")
        self.assertEqual(result["items"], [{"date": "2026-06-16", "type": "GFT"}])

    def test_fetch_waste_data_uses_ximmio_provider_path(self) -> None:
        with patch("bin.fetch_waste._fetch_ximmio_schedule", return_value=[{"date": "2026-06-16", "type": "REST"}]):
            result = fetch_waste_data({"name": "Twente Test", "collector": "twentemilieu", "postal_code": "7511JR", "house_number": "1"})

        self.assertEqual(result["provider"], "twentemilieu")
        self.assertEqual(result["items"], [{"date": "2026-06-16", "type": "REST"}])


class OpzetScheduleTests(unittest.TestCase):
    def test_fetch_opzet_schedule_parses_calendar(self) -> None:
        address_response = Mock()
        address_response.json.return_value = [{"bagId": "BAG123", "huisletter": "", "huisnummerToevoeging": ""}]
        calendar_response = Mock()
        calendar_response.json.return_value = [
            {"ophaaldatum": "2026-06-17", "menu_title": "rest"},
            {"ophaaldatum": "2026-06-16", "menu_title": "gft"},
            {"ophaaldatum": None, "menu_title": "papier"},
        ]
        session = Mock()
        session.get.side_effect = [address_response, calendar_response]

        with patch("bin.fetch_waste.requests.Session", return_value=session):
            items = _fetch_opzet_schedule(
                {"collector": "hvc", "postal_code": "1442db", "house_number": "1", "suffix": ""}
            )

        self.assertEqual(
            items,
            [
                {"date": "2026-06-16", "type": "GFT"},
                {"date": "2026-06-17", "type": "REST"},
            ],
        )
        first_url = session.get.call_args_list[0].args[0]
        self.assertTrue(first_url.endswith("/rest/adressen/1442DB-1"))
        second_url = session.get.call_args_list[1].args[0]
        self.assertTrue(second_url.endswith("/rest/adressen/BAG123/afvalstromen"))

    def test_fetch_opzet_schedule_unknown_collector_raises(self) -> None:
        with self.assertRaises(ValueError):
            _fetch_opzet_schedule({"collector": "does-not-exist", "postal_code": "1442DB", "house_number": "1"})


class XimmioScheduleTests(unittest.TestCase):
    def test_fetch_ximmio_schedule_parses_calendar(self) -> None:
        address_response = Mock()
        address_response.json.return_value = {"dataList": [{"UniqueId": "UID1", "Community": "Enschede"}]}
        calendar_response = Mock()
        calendar_response.json.return_value = {
            "dataList": [
                {"_pickupTypeText": "GREEN", "pickupDates": ["2026-06-16T00:00:00"]},
                {"_pickupTypeText": "GREY", "pickupDates": ["2026-06-17T00:00:00", "2026-06-30T00:00:00"]},
            ]
        }
        session = Mock()
        session.post.side_effect = [address_response, calendar_response]

        with patch("bin.fetch_waste.requests.Session", return_value=session):
            items = _fetch_ximmio_schedule(
                {"collector": "twentemilieu", "postal_code": "7511jr", "house_number": "1"}
            )

        self.assertEqual(
            items,
            [
                {"date": "2026-06-16", "type": "GFT"},
                {"date": "2026-06-17", "type": "REST"},
                {"date": "2026-06-30", "type": "REST"},
            ],
        )
        fetch_url = session.post.call_args_list[0].args[0]
        self.assertTrue(fetch_url.endswith("/api/FetchAdress"))
        fetch_payload = session.post.call_args_list[0].kwargs["data"]
        self.assertEqual(fetch_payload["postCode"], "7511JR")
        self.assertEqual(fetch_payload["companyCode"], "8d97bb56-5afd-4cbc-a651-b4f7314264b4")
        calendar_payload = session.post.call_args_list[1].kwargs["data"]
        self.assertEqual(calendar_payload["uniqueAddressID"], "UID1")
        self.assertEqual(calendar_payload["community"], "Enschede")

    def test_fetch_ximmio_schedule_uses_prod2_host_for_avalex(self) -> None:
        address_response = Mock()
        address_response.json.return_value = {"dataList": [{"UniqueId": "UID1", "Community": ""}]}
        calendar_response = Mock()
        calendar_response.json.return_value = {"dataList": []}
        session = Mock()
        session.post.side_effect = [address_response, calendar_response]

        with patch("bin.fetch_waste.requests.Session", return_value=session):
            _fetch_ximmio_schedule({"collector": "avalex", "postal_code": "2616LS", "house_number": "1"})

        fetch_url = session.post.call_args_list[0].args[0]
        self.assertTrue(fetch_url.startswith("https://wasteprod2api.ximmio.com"))

    def test_fetch_ximmio_schedule_unknown_collector_raises(self) -> None:
        with self.assertRaises(ValueError):
            _fetch_ximmio_schedule({"collector": "does-not-exist", "postal_code": "7511JR", "house_number": "1"})



class ParseWasteResponseTests(unittest.TestCase):
    def test_parse_waste_response_supports_nested_provider_payload(self) -> None:
        sample = {
            "response": "OK",
            "data": {
                "ophaaldagen": {
                    "data": [
                        {"date": "2026-06-16", "type": "gft"},
                        {"date": "2026-06-17", "type": "restafval"},
                    ]
                },
                "ophaaldagenNext": {"data": []},
            },
        }

        result = parse_waste_response(sample)

        self.assertEqual(
            result,
            [
                {"date": "2026-06-16", "type": "gft"},
                {"date": "2026-06-17", "type": "restafval"},
            ],
        )

    def test_build_demo_schedule_returns_upcoming_collection_days(self) -> None:
        items = build_demo_schedule({"postal_code": "3711DB", "house_number": "3"})

        self.assertEqual(len(items), 4)
        self.assertEqual(items[0], {"date": "2026-06-16", "type": "PMD"})
        self.assertEqual(items[1], {"date": "2026-06-17", "type": "REST"})
        self.assertEqual(items[2], {"date": "2026-06-19", "type": "GFT"})
        self.assertEqual(items[3], {"date": "2026-07-01", "type": "Papier"})

    def test_parse_waste_response_returns_sorted_dates_and_types(self) -> None:
        sample = {
            "ophaaldagen": {
                "data": [
                    {"date": "2026-06-15", "type": "GFT"},
                    {"date": "2026-06-18", "type": "PAPIER"},
                ]
            },
            "ophaaldagenNext": {
                "data": [
                    {"date": "2026-06-16", "type": "REST"},
                ]
            },
        }

        result = parse_waste_response(sample)

        self.assertEqual(
            result,
            [
                {"date": "2026-06-15", "type": "GFT"},
                {"date": "2026-06-16", "type": "REST"},
                {"date": "2026-06-18", "type": "PAPIER"},
            ],
        )


if __name__ == "__main__":
    unittest.main()
