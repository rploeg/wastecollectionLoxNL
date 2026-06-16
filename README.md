# Waste Collection Netherlands

A [LoxBerry](https://www.loxberry.de/) plugin that fetches Dutch waste collection
calendars and publishes them to MQTT, so you can use them in Loxone (e.g. show the
next pickup, or get a reminder the evening before).

It supports many Dutch waste collectors through a single configuration screen and
can manage multiple addresses at once.

## Features

- **Multiple addresses** — configure as many households as you like.
- **Many collectors** — Mijn Afvalwijzer (nationwide), plus Burgerportaal, Opzet
  and Ximmio based municipalities (Cyclus, HVC, Avalex, Twente Milieu, GAD,
  Den Haag, and dozens more).
- **MQTT publishing** to your LoxBerry MQTT Gateway, with retained values.
- **Flexible topics** — publish every collection date of the year, and/or a
  convenient `today` / `tomorrow` value.
- **Text or numeric values** — publish the waste type as a readable name, or as a
  numeric code that's easy to branch on in Loxone.

## Requirements

- LoxBerry 4.0.0 or newer.
- The **MQTT Gateway** plugin installed and configured (the broker connection is
  read automatically from LoxBerry's system configuration).

## Installation

1. In LoxBerry, open **Plugin installation**.
2. Install from the release ZIP:
   - either upload `wastecollectionloxnl.zip` from a
     [release](https://github.com/rploeg/wastecollectionLoxNL/releases), or
   - point LoxBerry at the release URL.
3. Open the plugin from the LoxBerry menu.

## Configuration

In the plugin page:

1. **Add an address** — give it a name, then enter postal code, house number and
   (optionally) a suffix.
2. **Pick the collector** for that address from the dropdown (grouped by
   Landelijk / Burgerportaal / Opzet / Ximmio).
3. Set **MQTT publishing** options (see below).
4. Click **Save**. The schedule is fetched daily and on demand.

### MQTT publishing options

| Option | Description |
| --- | --- |
| **All dates** | Publish every collection date of the year. |
| **Today** | Publish what is collected today. |
| **Tomorrow** | Publish what is collected tomorrow. |
| **Value format** | `Text` (waste type name) or `Numeric code` (a number). |

## MQTT topics

The address name is slugified (lowercased, spaces → `_`). The default topic prefix
is `wastecollection`.

### All dates

```
wastecollection/<address>/<yyyy-mm-dd>  ->  <waste type>
```

Example:

```
wastecollection/home/2026-06-17  ->  REST
wastecollection/home/2026-06-19  ->  GFT
```

### Today / Tomorrow

```
wastecollection/<address>/today     ->  <value>
wastecollection/<address>/tomorrow  ->  <value>
```

- In **Text** format the value is the waste type name(s), joined with `, `
  (e.g. `GFT, Papier`). When nothing is collected the value is an empty string.
- In **Numeric code** format the value is the code(s) below, joined with `,`
  (e.g. `2,4`). When nothing is collected the value is `0`.

These topics are published with the MQTT *retain* flag, so the value persists and
resets on the next daily run.

### Numeric codes

| Code | Waste type |
| --- | --- |
| 0 | Nothing collected |
| 1 | Rest (restafval) |
| 2 | GFT (groente-, fruit- en tuinafval) |
| 3 | PMD |
| 4 | Papier |
| 5 | Textiel |
| 6 | Glas |
| 7 | Takken |
| 8 | KCA |
| 9 | Grofvuil |
| 10 | Kerstboom |
| 11 | Tuinafval |

## Using it in Loxone

1. In Loxone Config, add a **Virtual Input** subscribed to the MQTT topic via the
   MQTT Gateway (e.g. `wastecollection/home/tomorrow`).
2. With **Numeric code** format you can compare the value directly (e.g. `== 2`
   for GFT) to drive a status, a notification, or an LED.
3. With **Text** format use a Virtual Text Input to display the name.

A common setup is to publish `tomorrow` as a numeric code and trigger an evening
reminder when it is non-zero.

## How it works

- `bin/fetch_waste.py` reads the configured addresses and retrieves each schedule
  from the relevant collector's API, normalising waste type names.
- A daily cron job refreshes the data.
- `bin/publish_mqtt.py` turns the schedule into MQTT topics and publishes them to
  the broker configured in the LoxBerry MQTT Gateway.

## Credits

Collector endpoints and organisation/company identifiers are based on the
open-source Home Assistant `afvalbeheer` integration.

## License

See the repository for license details.
