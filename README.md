# Модульний контроль 2: Дані, інтеграція та IoT-продукт

**Студент:** Кононенко Максим Русланович  
**Група:** ІК-41  
**Варіант:** 3
**База МК1:** [iot-mc1-kononenko](https://github.com/tsunamiqqq/iot-mc1-kononenko)  

---

## Опис системи

Система розширює проєкт охорони приватного будинку з МК1 до прототипу комерційного IoT-продукту. До базового контуру локальної безпеки додано:
- збереження часових рядів через **openHAB Persistence**;
- фільтрацію некоректних значень та детекцію пропусків даних;
- обчислення годинних агрегатів та статистичне виявлення **нічних аномалій активності датчиків**;
- віддалений доступ через **openHAB Cloud** і мобільний застосунок openHAB по мобільній мережі;
- **GPS-трекер авто власника** у Києві з геозоною, картою в UI та контролем втрати зв'язку через **MQTT Last Will**.

---

## Архітектура системи

```mermaid
flowchart LR
    subgraph Devices["Рівень сприйняття"]
        S["Сенсори МК1 + Частота спрацювань"]
        A["Актуатори: Сирена, Замок, Світло"]
        GPS["GPS-трекер авто"]
    end

    subgraph Broker["Керуючий рівень"]
        MQTT["Mosquitto Broker\nTLS 8883 + ACL + auth"]
    end

    subgraph Fog["Fog-обробка"]
        OH["Things, Items, Rules"]
        RRD["rrd4j Persistence"]
        AN["Фільтр + Z-score\n+ Правило геозони"]
    end

    subgraph Cloud["Хмара та застосунки"]
        UI["BasicUI + Графіки + Карта"]
        OHC["openHAB Cloud Connector"]
        MY["myopenHAB.org"]
        APP["Мобільний застосунок openHAB"]
    end

    S -- "MQTT TLS (QoS 1)" --> MQTT
    GPS -- "MQTT TLS + Last Will" --> MQTT
    MQTT <--> OH
    OH <--> A
    OH --> RRD
    RRD --> AN
    AN --> OH
    OH --> UI
    OH --> OHC --> MY --> APP
```

---

## Структура пристроїв і топіків MQTT

| Пристрій / модуль | Тип | Топік телеметрії / команд | Топік стану |
| :--- | :--- | :--- | :--- |
| **Головні двері** | Сенсор | `house/doors/main/telemetry` | `house/doors/main/status` |
| **Вікно 1** | Сенсор | `house/windows/w1/telemetry` | `house/windows/w1/status` |
| **Датчик диму** | Сенсор | `house/hall/smoke/telemetry` | `house/hall/smoke/status` |
| **Клавіатура PIN** | Сенсор | `house/hall/keypad/telemetry` | `house/hall/keypad/status` |
| **Рух на подвір'ї** | Сенсор | `house/yard/motion/telemetry` | `house/yard/motion/status` |
| **Частота спрацювань** | Аналітика | `house/security/frequency/telemetry` | `house/security/frequency/status` |
| **GPS-трекер авто** | Мобільний об'єкт | `house/car/gps/telemetry` | `house/car/gps/status` |
| **Сирена** | Актуатор | `house/hall/siren/set` / `.../state` | `house/hall/siren/status` |
| **Замок дверей** | Актуатор | `house/doors/lock/set` / `.../state` | `house/doors/lock/status` |
| **Світло подвір'я** | Актуатор | `house/yard/light/set` / `.../state` | `house/yard/light/status` |

---

## Аналітика даних та обґрунтування методу виявлення аномалій

### 1. Збереження та агрегати (`rrd4j`)
Використано **rrd4j** як вбудований у openHAB движок часових рядів без додаткових зовнішніх залежностей і токенів. У [rrd4j.cfg](openhab/conf/services/rrd4j.cfg) налаштовано високочастотний архів із кроком **10 секунд** та 1-годинним вікном.  
Правило в [house.rules](openhab/conf/rules/house.rules) оновлює окремі Items у UI за останню годину:
- `Sensor_Freq_Min_1h` (`minimumSince`)
- `Sensor_Freq_Avg_1h` (`averageSince`)
- `Sensor_Freq_Max_1h` (`maximumSince`)

У UI побудовано **два графіки**:
1. **Сирі дані** (`Sensor_Freq_Clean`) - миттєві значення частоти спрацювань кожні 10 с.
2. **Агреговані дані** (`gFreqAggregates`) - динаміка годинного мінімуму, середнього та максимуму.

### 2. Фільтрація некоректних значень і пропусків
Перед записом у `Sensor_Freq_Clean` правило перевіряє кожне повідомлення:
- наявність ключа `trigger_rate`, відсутність `null` / `NaN` / нечислових рядків;
- **фізичний діапазон `[0.0 .. 120.0]` подій/хв**;
- **watchdog-таймер на 45 с**: якщо телеметрія не надходить понад 45 секунд, фіксується `ПРОПУСК ДАНИХ` у `Data_Quality_Status` і збільшується лічильник `Filtered_Invalid_Count`.

### 3. Обґрунтування методу виявлення аномалій
Для виявлення нетипової активності датчиків уночі обрано **ковзне середнє $\mu$ та відхилення понад $3\sigma$ (Rolling Z-score)** над ковзним вікном $N = 20$ останніх валідних вимірювань:

$$Z = \frac{x_t - \mu}{\max(\sigma, \sigma_{\min})}, \quad \sigma_{\min} = 0.5$$

**Чому саме цей метод:**
1. **Адаптивність до природного фону:** на відміну від статичного порогу, ковзне вікно підлаштовується під поточну інтенсивність руху біля будинку.
2. **Чутливість до нічних сплесків:** у спокійні години введено нижній запобіжник $\sigma_{\min} = 0.5$, щоб мінімальна дисперсія не призводила до ділення на нуль, а різкий сплеск активності миттєво давав $|Z| > 3$.
3. **Захист базового вікна:** аномальні значення сигналізують тривогу, але **не додаються** у вікно `freqWindow`, тому тривала атака не "замилює" середнє значення.
4. **Контекст часу доби:** якщо аномалія зафіксована вночі, статус позначається як критична нічна аномалія й при активному режимі "Охорона" автоматично вмикається освітлення подвір'я.

---

## Мобільний об'єкт і геозона (Київ)

- **Центр геозони:** `50.448800, 30.457200`, радіус **`200 м`**.
- **Маршрут GPS-трекера:** реалістичний рух авто власника від дому на просп. Берестейський до розвороту і повернення додому.
- **Автоматизація геозони:**
  - **Виїзд за межі `200 м`:** `Security_Mode > ARMED`, `Yard_Light -> OFF`, `Door_Lock -> LOCKED`.
  - **В'їзд у межі `200 м`:** `Yard_Light > ON`.
- **Last Will and Testament (LWT):** клієнт `car_tracker` реєструє LWT на топік `house/car/gps/status`. При раптовому обриві з'єднання статус у UI змінюється на `offline` червоним кольором.

---

## Інструкція із запуску

### 1. Підготовка змінних середовища
Скопіюйте шаблон `.env.example` у `.env` та задайте власні паролі:
```bash
cp .env.example .env
```
*(У PowerShell: `Copy-Item .env.example .env`)*

### 2. Запуск стеку через Docker Compose
```bash
docker compose up -d --build
```
Під час першого запуску автоматично:
1. `cert_init` згенерує локальні TLS-сертифікати із SAN для `mqtt_broker` та `localhost`.
2. `mosquitto` створить файл паролів у пам'яті контейнера зі змінних `.env` і запустить брокер з TLS та ACL.
3. `openhab` підставить пароль у `broker.things` і підніме сервер на `http://localhost:8080`.
4. `simulator` підключить усі датчики, актуатори та GPS-трекер через TLS.

### 3. Вебінтерфейс
- **BasicUI:** `http://localhost:8080/basicui/app?sitemap=house`
- **MainUI:** `http://localhost:8080`

### 4. Підключення myopenHAB.org та захист секретів
1. Отримайте `UUID` та `Secret` з ізольованого Docker volume:
   ```bash
   docker compose exec openhab cat /openhab/userdata/uuid
   docker compose exec openhab cat /openhab/userdata/openhabcloud/secret
   ```
2. Зареєструйте/увійдіть на [myopenhab.org](https://myopenhab.org) та введіть отримані `UUID` і `Secret` у налаштуваннях акаунту.
3. У мобільному застосунку **openHAB** вкажіть віддалений URL `https://myopenhab.org` та логін/пароль акаунту.
4. Перевірте роботу через **мобільну мережу** із вимкненим Wi-Fi: перегляд графіків/геозони та перемикання актуатора.

---

## Сценарії для демонстрації та тестування

Усі сценарії запускаються без перезапуску контейнерів через `cli.py`:

```bash
docker compose exec -it simulator python cli.py

docker compose exec simulator python cli.py invalid     # Некоректні дані
docker compose exec simulator python cli.py gap         # Пропуск телеметрії
docker compose exec simulator python cli.py anomaly     # Провокація нічної аномалії
docker compose exec simulator python cli.py normal      # Повернення у штатний режим
docker compose exec simulator python cli.py gps_route   # Повний маршрут авто
docker compose exec simulator python cli.py gps_lwt     # Раптовий обрив GPS-трекера
docker compose exec simulator python cli.py gps_online  # Відновлення GPS-трекера
docker compose exec simulator python cli.py break_in    # Проникнення
docker compose exec simulator python cli.py pin         # Введення PIN 1234 > зняття охорони
```