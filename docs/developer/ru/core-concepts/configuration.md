# Configuration

Tokemons API использует Pydantic `BaseSettings` для всей конфигурации. Каждое значение игрового баланса, настройки инфраструктуры и секрет управляется через переменные окружения с разумными значениями по умолчанию.

## Как это работает

```python
# src/config.py
from pydantic import BaseModel, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

class Config(BaseSettings):
    logging_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    environment: str = "development"

    db: DbSettings = DbSettings()
    jwt: JWTSettings = JWTSettings()
    economy: EconomySettings = EconomySettings()
    game: GameSettings = GameSettings()
    # ... other sections

    model_config = SettingsConfigDict(
        env_nested_delimiter="__",
        extra="ignore",
    )

settings = Config()
```

Класс `Config` читает `.env` и переменные окружения при импорте. Вложенные настройки используют `__` как разделитель. Например, `DB__HOST=myhost` соответствует `settings.db.host`.

Доступ к конфигурации из любого места через singleton:

```python
from src.config import settings

url = settings.db.get_url()
ttl = settings.jwt.access_token_ttl_minutes
```

## Секции конфигурации

Каждая секция -- подкласс `BaseModel` с типизированными полями и значениями по умолчанию.

| Секция | Класс | Назначение |
|--------|-------|------------|
| `db` | `DbSettings` | Подключение к PostgreSQL |
| `sentry` | `SentrySettings` | Трекинг ошибок |
| `cors` | `CORSSettings` | Cross-origin resource sharing |
| `rate_limit` | `RateLimitSettings` | Throttling по IP и аккаунту |
| `jwt` | `JWTSettings` | Подпись токенов и cookie policy |
| `ton` | `TonSettings` | Интеграция с TON blockchain |
| `telegram` | `TelegramSettings` | Telegram bot и OAuth |
| `economy` | `EconomySettings` | Стоимости и награды в gold/tokecoin |
| `game` | `GameSettings` | Правила боев, разведения, турниров |
| `sprites` | `SpriteSettings` | CDN URL для спрайтов существ |

## Основные переменные для разработки

Скопируйте файл-пример и настройте данные базы:

```bash
cp .env.example .env
```

Этих переменных достаточно для локального запуска сервера:

| Переменная | По умолчанию | Описание |
|------------|--------------|----------|
| `LOGGING_LEVEL` | `DEBUG` | Уровень логирования |
| `ENVIRONMENT` | `development` | Среда развертывания |
| `DB__HOST` | `localhost` | Хост PostgreSQL |
| `DB__PORT` | `5432` | Порт PostgreSQL |
| `DB__USERNAME` | `postgres` | Пользователь базы данных |
| `DB__PASSWORD` | `postgres` | Пароль базы данных |
| `DB__NAME` | `pp_tokemons_api` | Имя базы данных |

Опциональные интеграции (Sentry, Telegram, TON) работают без конфигурации. Оставьте значения пустыми, чтобы пропустить их.

### Секреты

Поля с типом `SecretStr` никогда не попадают в логи и не сериализуются:

```python
class JWTSettings(BaseModel):
    secret: SecretStr = SecretStr("dev-secret-change-in-production!")

class DbSettings(BaseModel):
    password: SecretStr = SecretStr("postgres")
```

Значения по умолчанию безопасны для локальной работы. Переопределите `JWT__SECRET` и `DB__PASSWORD` в production.

## Разделитель `__`

Разделитель `__` преобразует плоские переменные окружения во вложенные Python-атрибуты:

| Переменная окружения | Python-путь | Значение |
|---------------------|-------------|----------|
| `DB__HOST` | `settings.db.host` | `"localhost"` |
| `JWT__ACCESS_TOKEN_TTL_MINUTES` | `settings.jwt.access_token_ttl_minutes` | `30` |
| `ECONOMY__COST__BREEDING_BASE` | `settings.economy.cost.breeding_base` | `100` |
| `GAME__MAX_PARTY_SIZE` | `settings.game.max_party_size` | `6` |

Максимальная глубина вложенности -- три уровня (например, `ECONOMY__COST__BREEDING_BASE`). Опция `extra="ignore"` предотвращает падение приложения из-за неизвестных переменных окружения.

## Добавление новой секции

Три шага в `src/config.py`.

### Шаг 1: Определите модель настроек

```python
class MyFeatureSettings(BaseModel):
    enabled: bool = True
    timeout_seconds: int = 30
    api_key: SecretStr = SecretStr("")
```

Используйте `BaseModel`, а не `BaseSettings`. Только корневой класс `Config` наследуется от `BaseSettings`.

### Шаг 2: Зарегистрируйте в `Config`

```python
class Config(BaseSettings):
    # ... existing sections
    my_feature: MyFeatureSettings = MyFeatureSettings()
```

Всегда указывайте экземпляр по умолчанию, чтобы приложение запускалось без дополнительных переменных окружения.

### Шаг 3: Задайте переменные и используйте в коде

```bash
# .env
MY_FEATURE__ENABLED=false
MY_FEATURE__TIMEOUT_SECONDS=60
MY_FEATURE__API_KEY=secret-key
```

```python
from src.config import settings

if settings.my_feature.enabled:
    call_api(timeout=settings.my_feature.timeout_seconds)
```

## Настройка игрового баланса

Все значения, влияющие на баланс, находятся в `EconomySettings` и `GameSettings`. Ни одно игровое число не захардкожено. Любое значение настраивается через переменную окружения без изменения кода.

### Стоимости

| Операция | Переменная окружения | По умолчанию | Формула |
|----------|---------------------|--------------|---------|
| Breeding | `ECONOMY__COST__BREEDING_BASE` | `100` | `base * 2^(rarity_sum - 2)` |
| Evolution | `ECONOMY__COST__EVOLUTION_BASE` | `50` | `base * stage` |
| Вход в турнир | `ECONOMY__COST__TOURNAMENT_ENTRY` | `100` | flat |
| Crafting (common) | `ECONOMY__COST__CRAFT_COMMON` | `10` | flat |
| Crafting (legendary) | `ECONOMY__COST__CRAFT_LEGENDARY` | `250` | flat |
| Комиссия маркетплейса | `ECONOMY__COST__MARKETPLACE_FEE_PERCENT` | `5` | `price * fee / 100` |
| Переучивание приема | `ECONOMY__COST__MOVE_RELEARN` | `20` | flat |
| Смена имени | `ECONOMY__COST__NAME_CHANGE` | `50` | flat |

### Награды

| Источник | Переменная окружения | По умолчанию |
|----------|---------------------|--------------|
| PVP-победа | `ECONOMY__REWARD__PVP_VICTORY` | `10` |
| PVE-прохождение | `ECONOMY__REWARD__PVE_COMPLETION` | `5` |
| Квест | `ECONOMY__REWARD__QUEST_REWARD` | `20` |
| Ежедневное задание | `ECONOMY__REWARD__DAILY_CHALLENGE` | `15` |
| Еженедельное задание | `ECONOMY__REWARD__WEEKLY_CHALLENGE` | `100` |
| Турнир, 1 место | `ECONOMY__REWARD__TOURNAMENT_1ST` | `500` |
| Турнир, 2 место | `ECONOMY__REWARD__TOURNAMENT_2ND` | `250` |
| Турнир, 3 место | `ECONOMY__REWARD__TOURNAMENT_3RD` | `125` |

### Механики боя

| Механика | Переменная окружения | По умолчанию |
|----------|---------------------|--------------|
| Базовый шанс крита | `GAME__CRITICAL_HIT_BASE_RATE` | `0.0417` (1/24) |
| Повышенный шанс крита | `GAME__CRITICAL_HIT_HIGH_RATE` | `0.125` (1/8) |
| Множитель крита | `GAME__CRITICAL_HIT_MULTIPLIER` | `1.5` |
| STAB-бонус | `GAME__STAB_MULTIPLIER` | `1.5` |
| Длительность погоды | `GAME__WEATHER_DURATION_TURNS` | `5` ходов |

### Лимиты существ

| Механика | Переменная окружения | По умолчанию |
|----------|---------------------|--------------|
| Макс. размер отряда | `GAME__MAX_PARTY_SIZE` | `6` |
| Макс. слотов приемов | `GAME__MAX_MOVE_SLOTS` | `4` |
| Макс. значение IV | `GAME__MAX_IV_VALUE` | `31` |
| Макс. EV на стат | `GAME__MAX_EV_PER_STAT` | `252` |
| Макс. EV суммарно | `GAME__MAX_EV_TOTAL` | `510` |
| Шанс shiny | `GAME__SHINY_RATE_BASE` | `4096` (1/4096) |
| Макс. число разведений | `GAME__MAX_BREED_COUNT` | `7` |

### Rate limiting

Rate limiting использует систему bucket для IP и аккаунтов с переопределениями для отдельных endpoint:

| Bucket | Переменная окружения | По умолчанию |
|--------|---------------------|--------------|
| IP global | `RATE_LIMIT__IP__LIMIT` | `300` req/min |
| Account global | `RATE_LIMIT__ACCOUNT__LIMIT` | `200` req/min |
| Auth endpoint | endpoint rule | `10` req/min |
| Battle endpoint | endpoint rule | `20` req/min |

Полное отключение rate limiting для локальной разработки:

```bash
RATE_LIMIT__ENABLED=false
```

## Смотрите также

- [Полный справочник переменных окружения](../../../architecture/configuration.md) -- таблица всех переменных, значений по умолчанию и описаний
- [Настройка локального окружения](../getting-started/setup.md) -- запуск сервера
- [Архитектура проекта](../../../architecture/overview.md) -- дизайн системы и жизненный цикл запроса
