import json
import signal
import sys
import time

from config import CONTROL_FILE
from devices import HouseDeviceSimulator
from gps_tracker import GPSTrackerSimulator


def main() -> None:
    devices = HouseDeviceSimulator()
    gps = GPSTrackerSimulator()

    devices.start()
    gps.connect()
    time.sleep(1.5)

    devices.tick()
    gps.tick()

    running = True

    def handle_signal(signum, frame) -> None:
        nonlocal running
        running = False

    signal.signal(signal.SIGTERM, handle_signal)
    signal.signal(signal.SIGINT, handle_signal)

    if CONTROL_FILE.exists():
        CONTROL_FILE.unlink(missing_ok=True)

    print("Симулятор запущено. Очікування команд через cli.py...")
    while running:
        if CONTROL_FILE.exists():
            try:
                cmd_data = json.loads(CONTROL_FILE.read_text(encoding="utf-8"))
                CONTROL_FILE.unlink(missing_ok=True)
                cmd = cmd_data.get("cmd", "")
                if cmd in ("normal", "anomaly", "invalid", "gap", "break_in", "smoke", "motion", "pin", "reset"):
                    devices.trigger_scenario(cmd)
                elif cmd == "gps_route":
                    gps.enqueue_route("route")
                elif cmd == "gps_depart":
                    gps.enqueue_route("depart")
                elif cmd == "gps_arrive":
                    gps.enqueue_route("arrive")
                elif cmd == "gps_lwt":
                    gps.simulate_abrupt_loss()
                elif cmd == "gps_online":
                    gps.connect()
            except Exception as exc:
                print(f"Помилка виконання команди: {exc}")

        devices.tick()
        gps.tick()
        time.sleep(0.5)

    print("Завершення роботи симулятора...")
    devices.stop()
    gps.clean_disconnect()
    sys.exit(0)


if __name__ == "__main__":
    main()