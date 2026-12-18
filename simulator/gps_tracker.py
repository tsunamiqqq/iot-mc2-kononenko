import argparse
import json
import time
from typing import List, Tuple

from config import (
    BROKER_HOST,
    GPS_INTERVAL_SEC,
    HOME_LAT,
    HOME_LON,
    MQTT_CAR_TRACKER_PASSWORD,
    MQTT_TLS_PORT,
    create_tls_mqtt_client,
)

KYIV_DEPART_ROUTE: List[Tuple[float, float, float]] = [
    (HOME_LAT, HOME_LON, 0.0),
    (50.449300, 30.458100, 18.0),
    (50.450150, 30.459600, 34.0),
    (50.451100, 30.461400, 46.0),
    (50.452300, 30.463900, 54.0),
    (50.453500, 30.466500, 38.0),
]

KYIV_RETURN_ROUTE: List[Tuple[float, float, float]] = [
    (50.452400, 30.464200, 50.0),
    (50.451100, 30.461500, 44.0),
    (50.449900, 30.459100, 28.0),
    (50.449100, 30.457700, 14.0),
    (HOME_LAT, HOME_LON, 0.0),
]


class GPSTrackerSimulator:

    TOPIC_BASE = "house/car/gps"

    def __init__(self) -> None:
        self.client = None
        self.connected = False
        self.online_enabled = True
        self.current_point = (HOME_LAT, HOME_LON, 0.0)
        self.queue: List[Tuple[float, float, float]] = []
        self._last_publish_ts = 0.0

    def _on_connect(self, client, userdata, flags, rc) -> None:
        if rc == 0:
            self.connected = True
            print(f"Підключено (Last Will активний на {self.TOPIC_BASE}/status)")
            client.publish(f"{self.TOPIC_BASE}/status", "online", qos=1, retain=True)
        else:
            print(f"Помилка підключення rc={rc}")

    def connect(self) -> None:
        if self.client is not None:
            return
        self.online_enabled = True
        client = create_tls_mqtt_client(
            client_id="sim_car_tracker",
            username="car_tracker",
            password=MQTT_CAR_TRACKER_PASSWORD,
            lwt_topic=f"{self.TOPIC_BASE}/status",
            keepalive=10,
        )
        client.on_connect = self._on_connect
        client.connect(BROKER_HOST, MQTT_TLS_PORT, keepalive=10)
        client.loop_start()
        self.client = client

    def clean_disconnect(self) -> None:
        if self.client is None:
            return
        try:
            self.client.publish(f"{self.TOPIC_BASE}/status", "offline", qos=1, retain=True)
            self.client.disconnect()
            self.client.loop_stop()
        except Exception:
            pass
        finally:
            self.client = None
            self.connected = False

    def simulate_abrupt_loss(self) -> None:
        self.online_enabled = False
        self.queue.clear()
        if self.client is None:
            return
        print("Імітація раптової втрати зв'язку...")
        try:
            self.client.loop_stop()
            sock = self.client.socket()
            if sock is not None:
                sock.close()
        except Exception as exc:
            print(f"Помилка примусового обриву: {exc}")
        finally:
            self.client = None
            self.connected = False

    def publish_point(self, lat: float, lon: float, speed_kmh: float) -> None:
        if self.client is None or not self.online_enabled:
            return
        payload = {
            "lat": round(lat, 6),
            "lon": round(lon, 6),
            "location": f"{lat:.6f},{lon:.6f}",
            "speed_kmh": round(speed_kmh, 1),
            "ts": int(time.time()),
        }
        self.client.publish(f"{self.TOPIC_BASE}/telemetry", json.dumps(payload), qos=1)
        print(f"GPS: {payload['location']} | {payload['speed_kmh']} км/год")

    def enqueue_route(self, mode: str) -> None:
        if not self.online_enabled:
            self.connect()
            time.sleep(1)
        if mode == "route":
            self.queue = list(KYIV_DEPART_ROUTE) + list(KYIV_RETURN_ROUTE)
            print("Запущено повний маршрут.")
        elif mode == "depart":
            self.queue = list(KYIV_DEPART_ROUTE)
            print("Запущено маршрут виїзду з геозони.")
        elif mode == "arrive":
            self.queue = list(KYIV_RETURN_ROUTE)
            print("Запущено маршрут повернення у геозону.")

    def tick(self) -> None:
        if not self.online_enabled or self.client is None:
            return
        now = time.time()
        interval = 4.0 if self.queue else GPS_INTERVAL_SEC
        if now - self._last_publish_ts < interval:
            return
        self._last_publish_ts = now

        if self.queue:
            self.current_point = self.queue.pop(0)
        self.publish_point(*self.current_point)


def main() -> None:
    parser = argparse.ArgumentParser(description="GPS Tracker Simulator")
    parser.add_argument(
        "--mode",
        choices=["idle", "route", "depart", "arrive", "lwt"],
        default="route",
    )
    args = parser.parse_args()

    tracker = GPSTrackerSimulator()
    tracker.connect()
    time.sleep(1.5)

    try:
        if args.mode == "lwt":
            tracker.publish_point(*tracker.current_point)
            time.sleep(2)
            tracker.simulate_abrupt_loss()
            print("Перевірте Car_Tracker_Status = offline в інтерфейсі openHAB.")
            return

        if args.mode in ("route", "depart", "arrive"):
            tracker.enqueue_route(args.mode)

        while True:
            tracker.tick()
            if args.mode != "idle" and not tracker.queue:
                print("Маршрут завершено.")
                break
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("Зупинка GPS-трекера...")
    finally:
        if args.mode != "lwt":
            tracker.clean_disconnect()


if __name__ == "__main__":
    main()