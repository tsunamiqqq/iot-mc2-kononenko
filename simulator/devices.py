import argparse
import json
import random
import time
from typing import Dict

from config import (
    BROKER_HOST,
    MQTT_DEVICES_PASSWORD,
    MQTT_TLS_PORT,
    TELEMETRY_INTERVAL_SEC,
    create_tls_mqtt_client,
)

DEVICES_CONFIG: Dict[str, dict] = {
    "door_sensor": {"topic": "house/doors/main", "type": "sensor", "value": "CLOSED"},
    "window_1": {"topic": "house/windows/w1", "type": "sensor", "value": "CLOSED"},
    "motion_yard": {"topic": "house/yard/motion", "type": "sensor", "value": "OFF"},
    "smoke_detector": {"topic": "house/hall/smoke", "type": "sensor", "value": "OFF"},
    "keypad": {"topic": "house/hall/keypad", "type": "sensor", "value": ""},
    "siren": {"topic": "house/hall/siren", "type": "actuator", "state": "OFF"},
    "lock": {"topic": "house/doors/lock", "type": "actuator", "state": "LOCKED"},
    "yard_light": {"topic": "house/yard/light", "type": "actuator", "state": "OFF"},
    "security_metrics": {"topic": "house/security/frequency", "type": "metrics", "value": 2.0},
}


class HouseDeviceSimulator:

    def __init__(self) -> None:
        self.devices = {k: dict(v) for k, v in DEVICES_CONFIG.items()}
        self.clients = {}
        self.mode = "normal"
        self.mode_until = 0.0
        self._last_telemetry_ts = 0.0

    def _on_connect(self, client, userdata, flags, rc) -> None:
        dev_id = userdata["id"]
        topic_base = self.devices[dev_id]["topic"]
        if rc == 0:
            print(f"[{dev_id}] Підключено до TLS-брокера {BROKER_HOST}:{MQTT_TLS_PORT}")
            client.publish(f"{topic_base}/status", "online", qos=1, retain=True)
            if self.devices[dev_id]["type"] == "actuator":
                client.subscribe(f"{topic_base}/set", qos=1)
                payload = {"state": self.devices[dev_id]["state"], "ts": int(time.time())}
                client.publish(f"{topic_base}/state", json.dumps(payload), qos=1, retain=True)
        else:
            print(f"[{dev_id}] Помилка підключення rc={rc}")

    def _on_message(self, client, userdata, msg) -> None:
        dev_id = userdata["id"]
        topic_base = self.devices[dev_id]["topic"]
        try:
            command = json.loads(msg.payload.decode("utf-8"))
            if "state" in command:
                new_state = command["state"]
                self.devices[dev_id]["state"] = new_state
                print(f"[{dev_id}] Отримано команду: {new_state}")
                state_payload = {"state": new_state, "ts": int(time.time())}
                client.publish(f"{topic_base}/state", json.dumps(state_payload), qos=1, retain=True)
        except Exception as exc:
            print(f"[{dev_id}] Помилка обробки команди: {exc}")

    def start(self) -> None:
        for dev_id, info in self.devices.items():
            client = create_tls_mqtt_client(
                client_id=f"sim_{dev_id}",
                username=dev_id,
                password=MQTT_DEVICES_PASSWORD,
                lwt_topic=f"{info['topic']}/status",
                userdata={"id": dev_id},
            )
            client.on_connect = self._on_connect
            client.on_message = self._on_message
            client.connect(BROKER_HOST, MQTT_TLS_PORT, keepalive=15)
            client.loop_start()
            self.clients[dev_id] = client

    def stop(self) -> None:
        for dev_id, client in self.clients.items():
            try:
                client.publish(f"{self.devices[dev_id]['topic']}/status", "offline", qos=1, retain=True)
                client.disconnect()
                client.loop_stop()
            except Exception:
                pass

    def publish_sensor_states(self) -> None:
        ts = int(time.time())
        for dev_id, info in self.devices.items():
            if info["type"] == "sensor" and dev_id != "keypad":
                payload = {"value": info["value"], "ts": ts}
                self.clients[dev_id].publish(f"{info['topic']}/telemetry", json.dumps(payload), qos=1)

    def publish_frequency_metric(self, trigger_rate, night_mode: bool = False) -> None:
        ts = int(time.time())
        payload = {"trigger_rate": trigger_rate, "night_mode": night_mode, "ts": ts}
        self.clients["security_metrics"].publish(
            f"{self.devices['security_metrics']['topic']}/telemetry",
            json.dumps(payload),
            qos=1,
        )

    def inject_invalid_data(self) -> None:
        print("Ін'єкція некоректних даних для перевірки фільтрації...")
        topic = f"{self.devices['security_metrics']['topic']}/telemetry"
        samples = [
            {"trigger_rate": -15.0, "night_mode": False, "ts": int(time.time())},
            {"trigger_rate": 999.0, "night_mode": False, "ts": int(time.time())},
            {"trigger_rate": None, "night_mode": False, "ts": int(time.time())},
            {"night_mode": False, "ts": int(time.time())},
        ]
        for idx, sample in enumerate(samples, start=1):
            print(f"Некоректний пакет #{idx}: {sample}")
            self.clients["security_metrics"].publish(topic, json.dumps(sample), qos=1)
            time.sleep(2)

    def trigger_scenario(self, scenario: str, duration_sec: int = 45) -> None:
        ts = int(time.time())
        if scenario == "normal" or scenario == "reset":
            self.mode = "normal"
            self.mode_until = 0.0
            self.devices["door_sensor"]["value"] = "CLOSED"
            self.devices["window_1"]["value"] = "CLOSED"
            self.devices["smoke_detector"]["value"] = "OFF"
            self.devices["motion_yard"]["value"] = "OFF"
            self.publish_sensor_states()
            print("Систему повернуто в штатний режим.")
        elif scenario == "anomaly":
            self.mode = "anomaly"
            self.mode_until = time.time() + duration_sec
            self.devices["motion_yard"]["value"] = "ON"
            self.publish_sensor_states()
            spike = round(random.uniform(21.0, 29.0), 1)
            self.publish_frequency_metric(spike, night_mode=True)
            print(f"Запущено нічну аномалію активності ({spike} подій/хв) на {duration_sec} с.")
        elif scenario == "invalid":
            self.inject_invalid_data()
        elif scenario == "gap":
            self.mode = "gap"
            self.mode_until = time.time() + max(duration_sec, 55)
            print("Симуляція пропуску даних: публікацію частоти призупинено на 55 с.")
        elif scenario == "break_in":
            self.devices["window_1"]["value"] = "OPEN"
            self.clients["window_1"].publish(
                f"{self.devices['window_1']['topic']}/telemetry",
                json.dumps({"value": "OPEN", "ts": ts}),
                qos=1,
            )
            print("Проникнення: Вікно 1 відчинено!")
        elif scenario == "smoke":
            self.devices["smoke_detector"]["value"] = "ON"
            self.clients["smoke_detector"].publish(
                f"{self.devices['smoke_detector']['topic']}/telemetry",
                json.dumps({"value": "ON", "ts": ts}),
                qos=1,
            )
            print("Пожежна тривога: виявлено дим!")
        elif scenario == "motion":
            self.devices["motion_yard"]["value"] = "ON"
            self.clients["motion_yard"].publish(
                f"{self.devices['motion_yard']['topic']}/telemetry",
                json.dumps({"value": "ON", "ts": ts}),
                qos=1,
            )
            print("Зафіксовано рух на подвір'ї!")
        elif scenario == "pin":
            self.clients["keypad"].publish(
                f"{self.devices['keypad']['topic']}/telemetry",
                json.dumps({"value": "1234", "ts": ts}),
                qos=1,
            )
            self.devices["window_1"]["value"] = "CLOSED"
            self.devices["door_sensor"]["value"] = "CLOSED"
            self.devices["smoke_detector"]["value"] = "OFF"
            self.devices["motion_yard"]["value"] = "OFF"
            self.publish_sensor_states()
            print("Введено коректний PIN.")

    def tick(self) -> None:
        now = time.time()
        if self.mode != "normal" and self.mode_until > 0 and now >= self.mode_until:
            print(f"Режим '{self.mode}' завершено - повернення до норми.")
            self.mode = "normal"
            self.mode_until = 0.0
            self.devices["motion_yard"]["value"] = "OFF"

        if now - self._last_telemetry_ts < TELEMETRY_INTERVAL_SEC:
            return
        self._last_telemetry_ts = now

        self.publish_sensor_states()

        if self.mode == "gap":
            return
        if self.mode == "anomaly":
            val = round(random.uniform(19.0, 29.5), 1)
            self.publish_frequency_metric(val, night_mode=True)
            print(f"Аномальна нічна частота: {val} подій/хв")
        else:
            val = round(random.uniform(1.4, 2.7), 1)
            self.publish_frequency_metric(val, night_mode=False)
            print(f"Штатна частота: {val} подій/хв")


def main() -> None:
    parser = argparse.ArgumentParser(description="IoT House Security Sensor Simulator")
    parser.add_argument(
        "--scenario",
        choices=["normal", "anomaly", "invalid", "gap", "break_in", "smoke", "motion", "pin", "reset"],
        default="normal",
    )
    parser.add_argument("--once", action="store_true", help="Виконати сценарій і вийти")
    args = parser.parse_args()

    sim = HouseDeviceSimulator()
    sim.start()
    time.sleep(1.5)

    try:
        if args.scenario != "normal":
            sim.trigger_scenario(args.scenario)
        if args.once:
            time.sleep(2)
            return
        while True:
            sim.tick()
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("Зупинка симулятора сенсорів...")
    finally:
        sim.stop()


if __name__ == "__main__":
    main()