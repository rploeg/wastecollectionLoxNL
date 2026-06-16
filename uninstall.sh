#!/bin/sh
# Runs when the plugin is uninstalled. Remove the saved address/MQTT config so a
# later fresh reinstall starts with the empty package defaults instead of keeping
# the previous postal code and settings.
if [ -n "$LBPCONFIG" ] && [ -d "$LBPCONFIG" ]; then
    rm -f "$LBPCONFIG/pluginconfig.json" \
          "$LBPCONFIG/status.json" \
          "$LBPCONFIG/fetch.err" \
          "$LBPCONFIG/publish.err"
fi
exit 0
