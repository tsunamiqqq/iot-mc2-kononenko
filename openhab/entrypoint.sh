set -e

TEMPLATE="/openhab/conf/things/broker.things.example"
TARGET="/openhab/conf/things/broker.things"

if [ -f "$TEMPLATE" ]; then
    sed -e "s|\${MQTT_BROKER_HOST}|${MQTT_BROKER_HOST:-mqtt_broker}|g" \
        -e "s|\${MQTT_PORT}|${MQTT_PORT:-1883}|g" \
        -e "s|\${MQTT_OPENHAB_USER}|${MQTT_OPENHAB_USER:-openhab}|g" \
        -e "s|\${MQTT_OPENHAB_PASSWORD}|${MQTT_OPENHAB_PASSWORD:?MQTT_OPENHAB_PASSWORD must be set}|g" \
        "$TEMPLATE" > "$TARGET"
fi

exec tini -s ./start.sh server
