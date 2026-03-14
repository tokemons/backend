# Rate Limiting

API использует трёхуровневый rate limiter на основе sliding window для защиты от злоупотреблений и справедливого распределения ресурсов. Здесь описано, как работают бюджеты запросов, как обрабатывать ответы 429 и как настраивать лимиты через конфигурацию.

## Архитектура: SlidingWindowCounter

```python
# src/core/middleware/rate_limit.py

class SlidingWindowCounter:
    """Sliding window log rate limiter using deque + TTLCache."""

    def __init__(self, max_keys: int, key_ttl: int) -> None:
        self._cache: TTLCache[str, deque[float]] = TTLCache(maxsize=max_keys, ttl=key_ttl)

    def check(self, key: str, limit: int, window_seconds: int) -> BucketCheckResult:
        now_mono = time.monotonic()
        cutoff = now_mono - window_seconds

        window = self._cache.get(key)
        if window is None:
            window = deque()
            self._cache[key] = window

        # Evict expired entries
        while window and window[0] <= cutoff:
            window.popleft()

        if len(window) < limit:
            window.append(now_mono)
            ...
```

Каждый ключ (IP, account или endpoint) хранит `deque` с временными метками запросов. При каждом запросе счётчик удаляет записи старше окна и проверяет, есть ли свободное место. `TTLCache` из `cachetools` ограничивает потребление памяти, автоматически удаляя неактивные ключи.

Счётчик синхронный. Он работает внутри async middleware, но не использует `await`, поэтому не блокирует event loop.

### Почему не Redis?

Проект работает на одном сервере. In-memory счётчик позволяет обойтись без внешней зависимости. При переходе к горизонтальному масштабированию планируется миграция на Redis-backed sorted set counter. Полное обоснование -- в [ADR-011](../../../architecture/adr/011-rate-limiter-strategy.md).

## Три уровня Rate Limiting

Каждый запрос проходит через три bucket последовательно.

```
Request
  |
  v
[Level 1: IP bucket]  ──── 429 при превышении
  |
  v
[Level 2: Account bucket]  ──── 429 при превышении  (только для аутентифицированных)
  |
  v
[Level 3: Endpoint bucket]  ──── 429 при превышении  (если совпадает правило)
  |
  v
Application
```

### Level 1: IP

Применяется ко всем запросам. Ключом служит IP клиента, извлечённый из `X-Forwarded-For`, `X-Real-IP` или socket address.

```python
ip_result = self.counter.check(f"ip:{client_ip}", self.config.ip_limit, self.config.ip_window)
```

По умолчанию: **300 запросов за 60 секунд**.

### Level 2: Account

Применяется только при наличии валидного JWT (cookie `access_token` или заголовок `Authorization: Bearer`). Middleware декодирует токен без обращения к базе данных, извлекая claim `sub`.

```python
account_key = f"account:{user_id}"
account_result = self.counter.check(account_key, self.config.account_limit, self.config.account_window)
```

По умолчанию: **200 запросов за 60 секунд**.

Невалидный или просроченный JWT трактуется как анонимный запрос. В этом случае действует только IP-лимит.

### Level 3: Endpoint

Применяется, когда метод и путь запроса совпадают с настроенным `EndpointRule`. Ключ включает user ID и имя bucket, поэтому лимиты действуют на каждого пользователя отдельно.

```python
endpoint_key = f"endpoint:{user_id}:{rule.bucket_name}"
endpoint_result = self.counter.check(endpoint_key, rule.limit, rule.window_seconds)
```

Правила endpoint по умолчанию:

| Methods | Path prefix | Bucket name | Limit | Window |
|---------|-------------|-------------|-------|--------|
| POST | `/v1/auth` | `post_auth` | 10 | 60s |
| POST | `/v1/battles` | `post_battles` | 20 | 60s |
| GET | `/v1/creatures` | `get_creatures` | 60 | 60s |
| GET | `/v1/` | `get_other` | 120 | 60s |
| POST, PUT, DELETE, PATCH | `/v1/` | `mutate_other` | 40 | 60s |

Правила проверяются сверху вниз. Побеждает первое совпадение. Размещайте специфичные префиксы перед общими.

## Response Headers

Каждый успешный ответ содержит заголовки rate limit от самого строгого bucket (наименьшее отношение remaining/limit).

| Header | Значение | Пример |
|--------|----------|--------|
| `X-RateLimit-Limit` | Максимум запросов в окне | `200` |
| `X-RateLimit-Remaining` | Оставшиеся запросы в текущем окне | `142` |
| `X-RateLimit-Reset` | Unix timestamp сброса окна | `1710500400` |

Middleware выбирает строжайший bucket, сравнивая отношение remaining/limit:

```python
@staticmethod
def _strictest_result(
    first: BucketCheckResult,
    *rest: BucketCheckResult | None,
) -> BucketCheckResult:
    strictest = first
    strictest_ratio = first.remaining / first.limit if first.limit > 0 else 0.0
    for result in rest:
        if result is None:
            continue
        ratio = result.remaining / result.limit if result.limit > 0 else 0.0
        if ratio < strictest_ratio:
            strictest = result
            strictest_ratio = ratio
    return strictest
```

## Формат ответа 429

Когда любой bucket исчерпан, middleware возвращает `429 Too Many Requests` немедленно, до того как запрос дойдёт до приложения.

```json
{
  "error": "rate_limited",
  "retry_after": 12,
  "bucket": "post_auth",
  "request_id": "a1b2c3d4-e5f6-7890-abcd-ef1234567890"
}
```

| Поле | Тип | Описание |
|------|-----|----------|
| `error` | string | Всегда `"rate_limited"` |
| `retry_after` | integer | Секунды ожидания до повторного запроса |
| `bucket` | string | Имя исчерпанного bucket |
| `request_id` | string или null | Request ID от `RequestIDMiddleware` |

Ответ также содержит четыре заголовка:

| Header | Значение |
|--------|----------|
| `X-RateLimit-Limit` | Ёмкость bucket |
| `X-RateLimit-Remaining` | `0` |
| `X-RateLimit-Reset` | Unix timestamp открытия слота |
| `Retry-After` | Секунды ожидания (то же, что `retry_after` в теле) |

## Конфигурация

Все настройки находятся в `RateLimitSettings` внутри `src/config.py`. Переменные окружения используют префикс `RATE_LIMIT__`.

| Переменная окружения | Тип | По умолчанию | Описание |
|---------------------|------|--------------|----------|
| `RATE_LIMIT__ENABLED` | bool | `true` | Включить или отключить middleware целиком |
| `RATE_LIMIT__IP__LIMIT` | int | `300` | Максимум запросов на IP за окно |
| `RATE_LIMIT__IP__WINDOW_SECONDS` | int | `60` | Размер окна IP bucket в секундах |
| `RATE_LIMIT__ACCOUNT__LIMIT` | int | `200` | Максимум запросов на account за окно |
| `RATE_LIMIT__ACCOUNT__WINDOW_SECONDS` | int | `60` | Размер окна account bucket в секундах |
| `RATE_LIMIT__CACHE_MAX_SIZE` | int | `50000` | Максимальное количество ключей в TTLCache |
| `RATE_LIMIT__CACHE_TTL` | int | `120` | Время жизни неактивных ключей (секунды) |

Endpoint rules настраиваются как список в `RateLimitSettings.endpoint_rules`. Переопределение через переменные окружения:

```bash
# Переопределить лимит для auth endpoint
RATE_LIMIT__ENDPOINT_RULES='[{"methods":["POST"],"path_prefix":"/v1/auth","bucket_name":"post_auth","limit":5,"window_seconds":60}]'
```

Полное отключение rate limiting (полезно в тестах):

```bash
RATE_LIMIT__ENABLED=false
```

## Excluded Paths

Health и metrics endpoints исключены из rate limiting. Они всегда проходят без проверки.

```python
# src/core/middleware/rate_limit.py

class RateLimitMiddleware(BaseHTTPMiddleware):
    EXCLUDED_PATHS: frozenset[str] = frozenset({"/health", "/v1/health", "/metrics"})

    async def dispatch(self, request: "Request", call_next: RequestResponseEndpoint) -> Response:
        if request.url.path in self.EXCLUDED_PATHS:
            return await call_next(request)
```

Исключённые пути не получают заголовков `X-RateLimit-*`.

## Refund при 401

Когда приложение возвращает `401 Unauthorized`, middleware возвращает бюджет в account и endpoint bucket. Это предотвращает расходование лимита легитимного пользователя из-за просроченных или отозванных токенов.

```python
# Refund on 401 (invalid/expired token — not a real user request)
if response.status_code == _HTTP_UNAUTHORIZED:
    self.counter.refund(account_key)
    if endpoint_key is not None:
        self.counter.refund(endpoint_key)
```

IP bucket не возвращается. Это защищает от brute-force атак, когда злоумышленник отправляет множество запросов с невалидными токенами.

Метод `refund()` удаляет последнюю временную метку из deque:

```python
def refund(self, key: str) -> None:
    window = self._cache.get(key)
    if window:
        window.pop()
```

## Регистрация Middleware

Middleware регистрируется в `src/core/asgi.py` как часть app factory. Он располагается между `RequestIDMiddleware` (внешний) и `CORSMiddleware` (внутренний).

```python
# src/core/asgi.py

if settings.rate_limit.enabled:
    counter = SlidingWindowCounter(
        max_keys=settings.rate_limit.cache_max_size,
        key_ttl=settings.rate_limit.cache_ttl,
    )
    rl_config = RateLimitConfig(
        ip_limit=settings.rate_limit.ip.limit,
        ip_window=settings.rate_limit.ip.window_seconds,
        account_limit=settings.rate_limit.account.limit,
        account_window=settings.rate_limit.account.window_seconds,
        jwt_secret=settings.jwt.secret.get_secret_value(),
        jwt_algorithm=settings.jwt.algorithm,
        endpoint_rules=tuple(
            EndpointRule(
                methods=frozenset(r.methods),
                path_prefix=r.path_prefix,
                bucket_name=r.bucket_name,
                limit=r.limit,
                window_seconds=r.window_seconds,
            )
            for r in settings.rate_limit.endpoint_rules
        ),
    )
    app.add_middleware(RateLimitMiddleware, counter=counter, config=rl_config)
```

## See Also

- [Request Lifecycle](request-lifecycle.md) -- полная цепочка middleware и путь запроса
- [ADR-011: Rate Limiter Strategy](../../../architecture/adr/011-rate-limiter-strategy.md) -- решение по TTLCache, план миграции на Redis
- [Configuration](../../../architecture/configuration.md) -- справочник всех переменных окружения
- [Auth and Security](../../../architecture/auth-and-security.md) -- JWT flow, извлечение токена
