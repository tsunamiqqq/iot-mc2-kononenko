import os
import ssl
from pathlib import Path
from dotenv import load_dotenv
import paho.mqtt.client as mqtt

ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
if ENV_PATH.exists():
    load_dotenv(ENV_PATH)
else:
    load_dotenv()

BROKER_HOST = os.getenv("MQTT_BROKER_HOST", "localhost")
MQTT_TLS_PORT = int(os.getenv("MQTT_TLS_PORT", "8883"))
CA_CERT_PATH = os.getenv(
    "CA_CERT_PATH",
    str(Path(__file__).resolve().parent.parent / "certs" / "ca.crt"),
)

MQTT_DEVICES_PASSWORD = os.getenv("MQTT_DEVICES_PASSWORD", "")
MQTT_CAR_TRACKER_PASSWORD = os.getenv("MQTT_CAR_TRACKER_PASSWORD", "")

TELEMETRY_INTERVAL_SEC = float(os.getenv("TELEMETRY_INTERVAL_SEC", "10"))
GPS_INTERVAL_SEC = float(os.getenv("GPS_INTERVAL_SEC", "5"))

HOME_LAT = float(os.getenv("HOME_LAT", "50.448800"))
HOME_LON = float(os.getenv("HOME_LON", "30.457200"))

CONTROL_FILE = Path("/tmp/sim_cmd.json")


def create_tls_mqtt_client(
    client_id: str,
    username: str,
    password: str,
    lwt_topic: str,
    userdata=None,
    keepalive: int = 15,
) -> mqtt.Client:
    """Create a Paho MQTT client with TLS, authentication, and Last Will configured."""
    if not password:
        raise ValueError(
            f"Missing MQTT password for '{username}'. Check .env configuration."
        )

    client = mqtt.Client(client_id=client_id, userdata=userdata)
    client.username_pw_set(username=username, password=password)
    client.tls_set(ca_certs=CA_CERT_PATH, tls_version=ssl.PROTOCOL_TLS_CLIENT)
    client.tls_insecure_set(BROKER_HOST in ("localhost", "127.0.0.1"))
    client.will_set(lwt_topic, payload="offline", qos=1, retain=True)
    client._sim_keepalive = keepalive
    return client