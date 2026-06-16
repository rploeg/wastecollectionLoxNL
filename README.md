# WasteCollectionLoxNL

LoxBerry plugin skeleton for Dutch waste collection calendar data with multi-address support.

## Goal
- Store multiple address profiles
- Fetch waste collection dates for each profile
- Produce simple status output usable by Loxone

## Current status
This repository now contains the fetcher, a daily refresh hook, and a first MQTT publishing path for LoxBerry/Loxone.

## Runtime design
- The fetcher reads one or more configured addresses and retrieves the waste schedule.
- The cron job refreshes the schedule daily and writes the result to the plugin log folder.
- The MQTT publisher emits one topic per collection item, using the format `wastecollection/<address>/<yyyy-mm-dd>`.
