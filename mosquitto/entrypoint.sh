#!/bin/sh
set -e

PWFILE="/tmp/mosquitto_pwfile"
rm -f "$PWFILE"
touch "$PWFILE"

mosquitto_passwd -b "$PWFILE" "${MQTT_ADMIN_USER:-admin}" "${MQTT_ADMIN_PASSWORD:?MQTT_ADMIN_PASSWORD must be set}"
mosquitto_passwd -b "$PWFILE" "${MQTT_OPENHAB_USER:-openhab}" "${MQTT_OPENHAB_PASSWORD:?MQTT_OPENHAB_PASSWORD must be set}"

for dev in door_sensor window_1 motion_yard smoke_detector keypad siren lock yard_light security_metrics; do
    mosquitto_passwd -b "$PWFILE" "$dev" "${MQTT_DEVICES_PASSWORD:?MQTT_DEVICES_PASSWORD must be set}"
done

mosquitto_passwd -b "$PWFILE" "car_tracker" "${MQTT_CAR_TRACKER_PASSWORD:?MQTT_CAR_TRACKER_PASSWORD must be set}"

chown 1883:1883 "$PWFILE" 2>/dev/null || true
chmod 0600 "$PWFILE" 2>/dev/null || chmod 0644 "$PWFILE"

exec /docker-entrypoint.sh "$@"
