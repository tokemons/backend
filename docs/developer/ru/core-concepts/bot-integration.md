# Bot Integration

Telegram-бот обеспечивает боевые вызовы, inline-карточки и уведомления в реальном времени. На этой странице описано, как aiogram-бот подключается к FastAPI-приложению, принимает обновления через webhook и доставляет сообщения о боях игрокам.

## Обзор архитектуры

Бот работает внутри процесса FastAPI. Он не опрашивает Telegram. Вместо этого Telegram отправляет обновления на webhook endpoint. `Dispatcher` направляет обновления в handlers, зарегистрированные на aiogram `Router`.

```
Telegram Cloud
    │
    ▼  POST /v1/bot/webhook
┌─────────────────────────────┐
│  FastAPI (webhook endpoint) │
│    ▼                        │
│  aiogram Dispatcher         │
│    ├── inline_query Router  │
│    └── callback_query Router│
└─────────────────────────────┘
```

Основные компоненты находятся в `src/modules/bot/`:

| Файл | Назначение |
|------|------------|
| `setup.py` | Создает `Bot` и `Dispatcher`, регистрирует webhook при запуске |
| `webhook.py` | FastAPI router для приема обновлений от Telegram |
| `state.py` | Вспомогательные функции для чтения `bot` и `dispatcher` из `app.state` |
| `handlers/inline_query.py` | Обработка inline query -- построение challenge cards |
| `handlers/callback_query.py` | Обработка нажатий кнопок -- подача заявки на challenge |
| `keyboards.py` | Inline keyboard builders для всех состояний кнопок |
| `notifications.py` | Функции редактирования inline-сообщений (expired, fighting, completed) |
| `challenge_card.py` | Генератор PNG-изображений challenge card на базе PIL |
| `services.py` | Запросы к БД для данных карточки (user, creature, species) |
| `dto.py` | Dataclass `ChallengeCardData` |
| `constants.py` | Префиксы callback data, тексты кнопок, deep link prefix |
| `routers/challenge_card.py` | HTTP endpoint для отдачи сгенерированных изображений |

## Настройка бота

Bot и dispatcher создаются при инициализации приложения в `_setup_bot`:

```python
# src/core/asgi.py

def _setup_bot(app: FastAPI) -> None:
    from src.modules.bot.setup import create_bot, create_dispatcher

    bot = create_bot()
    app.state.bot = bot
    app.state.bot_dispatcher = create_dispatcher() if bot else None

    if bot is not None:
        from src.modules.bot.webhook import bot_webhook_router

        app.include_router(bot_webhook_router, prefix="/v1")
```

`create_bot` читает токен из `settings.telegram.bot_token`. Если токен пуст, возвращается `None` и вся подсистема бота пропускается. Это позволяет запускать приложение без бота в режиме разработки.

```python
# src/modules/bot/setup.py

def create_bot() -> Bot | None:
    token = settings.telegram.bot_token.get_secret_value()
    if not token:
        logger.info("Telegram bot token not configured, skipping bot setup")
        return None
    return Bot(token=token)
```

`create_dispatcher` создает два router -- один для inline queries, другой для callback queries -- и включает их в dispatcher:

```python
# src/modules/bot/setup.py

def create_dispatcher() -> Dispatcher:
    dp = Dispatcher()
    inline_router = Router(name="inline_query")
    callback_router = Router(name="callback_query")
    register_inline_handlers(inline_router)
    register_callback_handlers(callback_router)
    dp.include_router(inline_router)
    dp.include_router(callback_router)
    return dp
```

## Настройка Webhook

### Регистрация при запуске

Webhook URL регистрируется во время FastAPI lifespan:

```python
# src/core/asgi.py

@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    bot = getattr(app.state, "bot", None)
    if bot is not None:
        from src.modules.bot.setup import on_startup

        await on_startup(bot)
    # ... turn timer, disconnect manager, background tasks ...
    yield
    # ... cleanup ...
    if bot is not None:
        from src.modules.bot.setup import on_shutdown

        await on_shutdown(bot)
```

`on_startup` вызывает `bot.set_webhook` с настроенным URL и опциональным secret token. Параметр `drop_pending_updates=True` отбрасывает устаревшие сообщения после перезапуска.

```python
# src/modules/bot/setup.py

async def on_startup(bot: Bot) -> None:
    webhook_url = settings.telegram.webhook_url
    if not webhook_url:
        logger.warning("Telegram webhook URL not configured, skipping webhook setup")
        return

    secret = settings.telegram.webhook_secret.get_secret_value()
    await bot.set_webhook(
        url=webhook_url,
        secret_token=secret or None,
        drop_pending_updates=True,
    )
```

### Поведение при завершении

`on_shutdown` **не** вызывает `bot.delete_webhook()`. При rolling deployments shutdown старого pod гонится со startup нового. Удаление webhook убрало бы тот, который только что зарегистрировал новый pod.

```python
# src/modules/bot/setup.py

async def on_shutdown(bot: Bot) -> None:
    # NOTE: do NOT call bot.delete_webhook() here.
    try:
        await bot.session.close()
    except Exception:
        logger.exception("Failed to close bot session")
```

### Webhook Endpoint

Telegram отправляет обновления на `POST /v1/bot/webhook`. Endpoint проверяет secret token, десериализует update и передает его в dispatcher.

```python
# src/modules/bot/webhook.py

@bot_webhook_router.post("/webhook")
async def telegram_webhook(request: Request) -> Response:
    expected_secret = settings.telegram.webhook_secret.get_secret_value()
    if expected_secret:
        header_secret = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
        if header_secret != expected_secret:
            return Response(status_code=status.HTTP_403_FORBIDDEN)

    bot = get_bot(request.app)
    dp = get_dispatcher(request.app)

    if bot is None or dp is None:
        return Response(status_code=status.HTTP_200_OK)

    try:
        body = await request.json()
        update = Update.model_validate(body, context={"bot": bot})
        await dp.feed_update(bot, update)
    except Exception:
        logger.exception("Error processing telegram webhook update")

    return Response(status_code=status.HTTP_200_OK)
```

Endpoint всегда возвращает `200 OK`, даже при ошибках. Возврат не-200 заставляет Telegram повторять update, что может создать бесконечный цикл для невалидных payload.

### Конфигурация

| Переменная | Назначение | По умолчанию |
|------------|-----------|-------------|
| `TELEGRAM__BOT_TOKEN` | API token от BotFather | `""` (бот отключен) |
| `TELEGRAM__WEBHOOK_URL` | Полный URL для отправки обновлений | `""` |
| `TELEGRAM__WEBHOOK_SECRET` | Secret token для верификации webhook | `""` |
| `TELEGRAM__BOT_USERNAME` | Username бота (без @) | `"tokemonsbot"` |
| `TELEGRAM__CHALLENGE_TTL_MINUTES` | Время жизни challenge | `10` |
| `TELEGRAM__PUBLIC_BASE_URL` | Публичный URL backend для генерации изображений | `""` |
| `TELEGRAM__CHALLENGE_PREVIEW_IMAGE_URL` | Fallback preview для article results | `""` |

Полный список переменных окружения -- в `configuration.md`.

## Challenge Cards

Challenge cards -- основная функция бота. Игрок набирает `@tokemonsbot battle` в любом чате Telegram. Бот отвечает inline result с сгенерированным изображением lead creature вызывающего.

### Inline Query Flow

```
Игрок набирает @tokemonsbot battle
    │
    ▼
handle_inline_query()
    │
    ├── Загрузка данных из БД (user → character → party slot 0 → creature → species)
    │
    ├── Если card data + public_base_url есть:
    │   └── Возврат InlineQueryResultPhoto с изображением карточки
    │
    └── Иначе:
        └── Возврат InlineQueryResultArticle с текстовым fallback
```

Inline query handler находится в `src/modules/bot/handlers/inline_query.py`. Он принимает пустые запросы и слово "battle":

```python
# src/modules/bot/handlers/inline_query.py

@router.inline_query()
async def handle_inline_query(query: InlineQuery) -> None:
    query_text = query.query.strip().lower()
    if query_text not in ("", "battle"):
        await query.answer([], cache_time=1, is_personal=True)
        return
```

### Получение данных для карточки

`get_challenge_card_data` соединяет пять таблиц для получения всех данных карточки:

```python
# src/modules/bot/services.py

async def get_challenge_card_data(session: AsyncSession, telegram_id: int) -> ChallengeCardData | None:
    """Lookup chain: telegram_id -> User -> Character -> PartySlot(0) -> Creature -> Species."""
```

Возвращает `None`, если у пользователя нет зарегистрированного персонажа или creature в party slot 0.

### Генерация изображения карточки

Endpoint `GET /v1/bot/challenge-card/{telegram_id}` генерирует PNG 600x320:

```python
# src/modules/bot/routers/challenge_card.py

@challenge_card_router.get("/challenge-card/{telegram_id}")
async def get_challenge_card(telegram_id: int) -> Response:
    async with AsyncSessionMaker() as session:
        card_data = await get_challenge_card_data(session, telegram_id)

    data = card_data or _FALLBACK_DATA
    sprite_bytes: bytes | None = None
    if data.sprite_url:
        sprite_bytes = await _fetch_sprite(data.sprite_url)

    image_bytes = compose_card(data, sprite_bytes)
    return Response(
        content=image_bytes,
        media_type="image/png",
        headers={"Cache-Control": _CACHE_CONTROL},
    )
```

Изображение кешируется 5 минут через `Cache-Control: public, max-age=300`. Telegram также кеширует его на своем CDN. Функция `compose_card` из `src/modules/bot/challenge_card.py` использует PIL для наложения sprite creature и текста на фоновый шаблон.

### Inline Buttons и Deep Links

Каждая challenge card содержит две кнопки. Keyboards собираются в `src/modules/bot/keyboards.py`.

| Кнопка | Назначение | Data/URL |
|--------|-----------|----------|
| "Request Battle" | Подать заявку на challenge | `callback_data="accept_battle:tg:{telegram_id}"` |
| "Open Tokemons" | Открыть mini-app | `url="https://t.me/{bot_username}/game"` |

При нажатии "Request Battle" счетчик заявок обновляется на кнопке:

```python
# src/modules/bot/keyboards.py

def challenge_keyboard(
    telegram_id: int,
    bot_username: str,
    count: int | None = None,
) -> InlineKeyboardMarkup:
    text = f"{BUTTON_REQUEST_TEXT} [{count}]" if count else BUTTON_REQUEST_TEXT
```

Константа `DEEP_LINK_PREFIX` (`"battle_"`) используется для формирования deep links, открывающих mini-app сразу в контексте боя.

## Уведомления о боях

Система уведомлений обновляет inline-сообщения по мере прохождения challenge через жизненный цикл. Все функции находятся в `src/modules/bot/notifications.py`.

| Функция | Когда вызывается | Состояние кнопки |
|---------|-----------------|-----------------|
| `update_challenge_applicant_count` | Новый applicant подает заявку | "Request Battle [N]" |
| `update_challenge_to_fighting` | Challenge принят, бой начинается | "Fighting" (ссылка на игру) |
| `update_challenge_to_expired` | TTL истек | "Expired" (ссылка на игру) |
| `update_challenge_to_completed` | Бой завершен | "Completed" (ссылка на игру) |

Каждая функция вызывает `bot.edit_message_reply_markup` для inline-сообщения. Ошибки перехватываются и логируются, но не пробрасываются. Это предотвращает влияние сбоев уведомлений на логику боя.

```python
# src/modules/bot/notifications.py

async def update_challenge_to_expired(bot: Bot, inline_message_id: str, bot_username: str) -> None:
    try:
        await bot.edit_message_reply_markup(
            inline_message_id=inline_message_id,
            reply_markup=expired_keyboard(bot_username),
        )
    except Exception:
        logger.exception("Failed to update inline message to expired state")
```

Экспирация challenge выполняется как background task. `expire_challenges_loop` запускается во время lifespan и получает экземпляр bot:

```python
# src/core/asgi.py (inside lifespan)

from src.modules.battle_challenges.tasks import expire_challenges_loop

task = asyncio.create_task(expire_challenges_loop(bot), name="expire_challenges")
```

## Lifespan Integration

Бот подключается к FastAPI lifespan при запуске и завершении. Полная последовательность lifespan:

### Startup

1. Регистрация webhook в Telegram (`on_startup`)
2. Создание turn timer manager
3. Создание disconnect manager
4. Запуск background task `expire_challenges_loop`

### Shutdown

1. Отмена всех turn timers
2. Отмена всех disconnect timers
3. Отмена задачи `expire_challenges_loop`
4. Закрытие HTTP-сессии бота (`on_shutdown`)
5. Закрытие DI container

Экземпляр bot также передается в задачу экспирации challenge, чтобы она могла вызывать notification-функции при истечении срока challenge.

### Обработка Callback Query

При нажатии "Request Battle" callback handler разрешает обоих пользователей, находит или создает challenge и добавляет пользователя как applicant:

```python
# src/modules/bot/handlers/callback_query.py

@router.callback_query(F.data.startswith(CALLBACK_ACCEPT_BATTLE))
async def handle_accept_battle(callback: CallbackQuery) -> None:
```

Поддерживаются два формата callback data:

| Формат | Сценарий |
|--------|----------|
| `accept_battle:tg:{telegram_id}` | Lazy flow -- challenge создается при первом нажатии кнопки |
| `accept_battle:{challenge_uuid}` | Direct flow -- challenge уже существует |

Lazy flow (`accept_battle:tg:`) -- основной путь. Challenge создается по запросу при первом нажатии кнопки. Это позволяет избежать создания записей в БД для challenge, с которыми никто не взаимодействует.

## Смотрите также

- `event-system.md` -- события, генерируемые боями (`BattleCompleted`, `PvPBattleWon`)
- `configuration.md` -- полный список переменных окружения `TELEGRAM__*`
- `request-lifecycle.md` -- как webhook endpoint вписывается в middleware stack
