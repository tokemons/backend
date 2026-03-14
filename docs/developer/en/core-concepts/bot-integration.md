# Bot Integration

The Telegram bot powers battle challenges, inline cards, and real-time notifications. This page covers how the aiogram bot connects to the FastAPI application, processes updates via webhook, and delivers battle-related messages to players.

## Architecture Overview

The bot runs inside the FastAPI process. It does not poll Telegram. Instead, Telegram sends updates to a webhook endpoint. The `Dispatcher` routes updates to handlers registered on aiogram `Router` instances.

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

Key components live in `src/modules/bot/`:

| File | Purpose |
|------|---------|
| `setup.py` | Creates `Bot` and `Dispatcher`, registers webhook on startup |
| `webhook.py` | FastAPI router that receives Telegram updates |
| `state.py` | Helpers to read `bot` and `dispatcher` from `app.state` |
| `handlers/inline_query.py` | Handles inline query -- builds challenge cards |
| `handlers/callback_query.py` | Handles button presses -- applies to challenges |
| `keyboards.py` | Inline keyboard builders for all button states |
| `notifications.py` | Functions that edit inline messages (expired, fighting, completed) |
| `challenge_card.py` | PIL-based image generator for challenge card PNGs |
| `services.py` | Database queries for card data (user, creature, species) |
| `dto.py` | `ChallengeCardData` dataclass |
| `constants.py` | Callback data prefixes, button labels, deep link prefix |
| `routers/challenge_card.py` | HTTP endpoint that serves generated card images |

## Bot Setup

The bot and dispatcher are created during app initialization in `_setup_bot`:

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

`create_bot` reads the token from `settings.telegram.bot_token`. If the token is empty, it returns `None` and the entire bot subsystem is skipped. This lets the app run without a bot in development.

```python
# src/modules/bot/setup.py

def create_bot() -> Bot | None:
    token = settings.telegram.bot_token.get_secret_value()
    if not token:
        logger.info("Telegram bot token not configured, skipping bot setup")
        return None
    return Bot(token=token)
```

`create_dispatcher` creates two routers -- one for inline queries, one for callback queries -- and includes them in the dispatcher:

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

## Webhook Setup

### Registration on Startup

The webhook URL is registered during the FastAPI lifespan:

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

`on_startup` calls `bot.set_webhook` with the configured URL and an optional secret token. It drops pending updates to avoid processing stale messages after a restart.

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

### Shutdown Behavior

`on_shutdown` does **not** call `bot.delete_webhook()`. During rolling deployments, the old pod's shutdown races with the new pod's startup. Deleting the webhook would remove the one the new pod just registered.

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

Telegram sends updates to `POST /v1/bot/webhook`. The endpoint verifies the secret token, deserializes the update, and feeds it to the dispatcher.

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

The endpoint always returns `200 OK`, even on errors. Returning non-200 causes Telegram to retry the update, which can create loops for permanently invalid payloads.

### Configuration

| Variable | Purpose | Default |
|----------|---------|---------|
| `TELEGRAM__BOT_TOKEN` | Bot API token from BotFather | `""` (bot disabled) |
| `TELEGRAM__WEBHOOK_URL` | Full URL Telegram sends updates to | `""` |
| `TELEGRAM__WEBHOOK_SECRET` | Secret token for webhook verification | `""` |
| `TELEGRAM__BOT_USERNAME` | Bot username (without @) | `"tokemonsbot"` |
| `TELEGRAM__CHALLENGE_TTL_MINUTES` | How long a challenge stays active | `10` |
| `TELEGRAM__PUBLIC_BASE_URL` | Public backend URL for image generation | `""` |
| `TELEGRAM__CHALLENGE_PREVIEW_IMAGE_URL` | Fallback preview image for article results | `""` |

See `configuration.md` for the full environment variables reference.

## Challenge Cards

Challenge cards are the core bot feature. A player types `@tokemonsbot battle` in any Telegram chat. The bot responds with an inline result showing a generated image of the challenger's lead creature.

### Inline Query Flow

```
Player types @tokemonsbot battle
    │
    ▼
handle_inline_query()
    │
    ├── Load card data from DB (user → character → party slot 0 → creature → species)
    │
    ├── If card data + public_base_url exist:
    │   └── Return InlineQueryResultPhoto with generated card image
    │
    └── Otherwise:
        └── Return InlineQueryResultArticle with text fallback
```

The inline query handler is in `src/modules/bot/handlers/inline_query.py`. It accepts empty queries and the word "battle":

```python
# src/modules/bot/handlers/inline_query.py

@router.inline_query()
async def handle_inline_query(query: InlineQuery) -> None:
    query_text = query.query.strip().lower()
    if query_text not in ("", "battle"):
        await query.answer([], cache_time=1, is_personal=True)
        return
```

### Card Data Lookup

`get_challenge_card_data` joins five tables to get everything needed for the card:

```python
# src/modules/bot/services.py

async def get_challenge_card_data(session: AsyncSession, telegram_id: int) -> ChallengeCardData | None:
    """Lookup chain: telegram_id -> User -> Character -> PartySlot(0) -> Creature -> Species."""
```

It returns `None` if the user has no registered character or no creature in party slot 0.

### Card Image Generation

The card image endpoint at `GET /v1/bot/challenge-card/{telegram_id}` generates a 600x320 PNG:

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

The image is cached for 5 minutes via `Cache-Control: public, max-age=300`. Telegram also caches it on their CDN. The `compose_card` function in `src/modules/bot/challenge_card.py` uses PIL to overlay the creature sprite and text onto a background template.

### Inline Buttons and Deep Links

Every challenge card has two buttons. The keyboards are built in `src/modules/bot/keyboards.py`.

| Button | Purpose | Data/URL |
|--------|---------|----------|
| "Request Battle" | Apply to the challenge | `callback_data="accept_battle:tg:{telegram_id}"` |
| "Open Tokemons" | Open the mini-app | `url="https://t.me/{bot_username}/game"` |

When someone presses "Request Battle", the applicant count updates on the button:

```python
# src/modules/bot/keyboards.py

def challenge_keyboard(
    telegram_id: int,
    bot_username: str,
    count: int | None = None,
) -> InlineKeyboardMarkup:
    text = f"{BUTTON_REQUEST_TEXT} [{count}]" if count else BUTTON_REQUEST_TEXT
```

The `DEEP_LINK_PREFIX` constant (`"battle_"`) is used to construct deep links that open the mini-app directly into a battle context.

## Battle Notifications

The notification system updates inline messages as a challenge progresses through its lifecycle. All functions are in `src/modules/bot/notifications.py`.

| Function | When called | Button state |
|----------|-------------|-------------|
| `update_challenge_applicant_count` | New applicant applies | "Request Battle [N]" |
| `update_challenge_to_fighting` | Challenge accepted, battle starts | "Fighting" (links to game) |
| `update_challenge_to_expired` | TTL expires | "Expired" (links to game) |
| `update_challenge_to_completed` | Battle finishes | "Completed" (links to game) |

Each function calls `bot.edit_message_reply_markup` on the inline message. Errors are caught and logged, never propagated. This prevents notification failures from breaking battle logic.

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

Challenge expiration runs as a background task. The `expire_challenges_loop` is started during lifespan and receives the bot instance:

```python
# src/core/asgi.py (inside lifespan)

from src.modules.battle_challenges.tasks import expire_challenges_loop

task = asyncio.create_task(expire_challenges_loop(bot), name="expire_challenges")
```

## Lifespan Integration

The bot hooks into the FastAPI lifespan at both startup and shutdown. Here is the full lifespan sequence:

### Startup

1. Register webhook with Telegram (`on_startup`)
2. Create turn timer manager
3. Create disconnect manager
4. Start `expire_challenges_loop` background task

### Shutdown

1. Cancel all turn timers
2. Cancel all disconnect timers
3. Cancel `expire_challenges_loop` task
4. Close bot HTTP session (`on_shutdown`)
5. Close DI container

The bot instance is also passed to the challenge expiration task so it can call notification functions when challenges expire.

### Callback Query Processing

When a user presses "Request Battle", the callback handler resolves both users, finds or creates a challenge, and applies the user as an applicant:

```python
# src/modules/bot/handlers/callback_query.py

@router.callback_query(F.data.startswith(CALLBACK_ACCEPT_BATTLE))
async def handle_accept_battle(callback: CallbackQuery) -> None:
```

Two callback data formats are supported:

| Format | Use case |
|--------|----------|
| `accept_battle:tg:{telegram_id}` | Lazy flow -- challenge is created on first button press |
| `accept_battle:{challenge_uuid}` | Direct flow -- challenge already exists |

The lazy flow (`accept_battle:tg:`) is the primary path. The challenge is created on demand when the first person presses the button. This avoids creating database records for challenges that nobody interacts with.

## See also

- `event-system.md` -- events emitted by battles (`BattleCompleted`, `PvPBattleWon`)
- `configuration.md` -- full `TELEGRAM__*` environment variables
- `request-lifecycle.md` -- how the webhook endpoint fits into the middleware stack
