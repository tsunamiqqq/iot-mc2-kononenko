import argparse
import json
import time

from config import CONTROL_FILE

COMMANDS = {
    "1": ("normal", "Штатний режим (скидання тривог та нормальна частота)"),
    "2": ("anomaly", "Спровокувати нічну аномалію частоти спрацювань (> 3σ)"),
    "3": ("invalid", "Надіслати некоректні дані (-15, 999, null, пропуск поля)"),
    "4": ("gap", "Симулювати пропуск даних (пауза телеметрії 55 с)"),
    "5": ("gps_route", "Проїзд авто власника: виїзд із геозони -> повернення"),
    "6": ("gps_depart", "Тільки виїзд авто з геозони (режим 'Охорона')"),
    "7": ("gps_arrive", "Тільки в'їзд авто в геозону (світло на подвір'ї)"),
    "8": ("gps_lwt", "Раптовий обрив GPS-трекера (Last Will > offline)"),
    "9": ("gps_online", "Відновити з'єднання GPS-трекера (> online)"),
    "10": ("break_in", "МК1: Проникнення (відчинити Вікно 1)"),
    "11": ("smoke", "МК1: Датчик диму (евакуація)"),
    "12": ("motion", "МК1: Рух на подвір'ї"),
    "13": ("pin", "МК1: Ввести PIN 1234 (зняти охорону)"),
}


def send_command(cmd: str) -> None:
    tmp = CONTROL_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps({"cmd": cmd, "ts": time.time()}), encoding="utf-8")
    tmp.replace(CONTROL_FILE)
    print(f"Команду '{cmd}' надіслано запущеному симулятору.")


def interactive_menu() -> None:
    print("Керування симулятором IoT")
    for key, (cmd, desc) in COMMANDS.items():
        print(f"  {key:>2}. [{cmd:<10}] {desc}")
    print("   0. Вихід")
    while True:
        choice = input("\nОберіть номер сценарію: ").strip()
        if choice == "0":
            break
        if choice in COMMANDS:
            send_command(COMMANDS[choice][0])
        else:
            print("Невірний вибір. Спробуйте ще раз.")


def main() -> None:
    valid_cmds = [v[0] for v in COMMANDS.values()] + ["reset"]
    parser = argparse.ArgumentParser(description="CLI керування сценаріями IoT-симулятора")
    parser.add_argument("command", nargs="?", choices=valid_cmds, help="Назва сценарію")
    args = parser.parse_args()

    if args.command:
        send_command(args.command)
    else:
        interactive_menu()


if __name__ == "__main__":
    main()