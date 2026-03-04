"""Custom Swagger UI with TON Wallet Connect button for dev authentication."""

from fastapi.responses import HTMLResponse

SWAGGER_UI_VERSION = "5.18.2"
TONCONNECT_UI_VERSION = "2.4.2"

LOGO_URL = "https://raw.githubusercontent.com/tokemons/assets/refs/heads/master/tokemons-logo-dark.svg"


def get_custom_swagger_ui_html(
    *,
    openapi_url: str,
    title: str,
    tonconnect_manifest_url: str,
    telegram_oauth_enabled: bool = False,
) -> HTMLResponse:
    """Return custom Swagger UI HTML with embedded TonConnect wallet button."""
    html = f"""
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <meta name="theme-color" content="#1B2A3D">
    <title>{title}</title>
    <link rel="icon" type="image/svg+xml" href="{LOGO_URL}">
    <link rel="preconnect" href="https://fonts.googleapis.com">
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
    <link rel="stylesheet" href="https://unpkg.com/swagger-ui-dist@{SWAGGER_UI_VERSION}/swagger-ui.css">
    <style>
        html {{ box-sizing: border-box; overflow-y: scroll; }}
        *, *::before, *::after {{ box-sizing: inherit; }}
        body {{ margin: 0; background: linear-gradient(180deg, #f0f2f7 0%, #fafafa 120px); background-attachment: fixed; }}

        .swagger-ui {{ font-family: "Inter", sans-serif; }}

        /* ── Topbar ── */
        .topbar {{ background-color: #1B2A3D; }}
        .topbar-wrapper {{
            display: flex;
            align-items: center;
            justify-content: space-between;
        }}
        .topbar-wrapper a {{
            flex: 0 0 auto;
            max-width: none;
            display: flex;
            align-items: center;
            text-decoration: none;
        }}

        /* Скрыть поле поиска + Explore */
        .topbar .download-url-wrapper {{ display: none !important; }}

        /* ── Hide duplicate Authorize button & scheme container ── */
        .swagger-ui .auth-wrapper {{ display: none !important; }}
        .swagger-ui .scheme-container {{ display: none !important; }}

        /* ── Hide entire info section (title is in topbar) ── */
        .swagger-ui .info {{ display: none !important; }}

        /* ── Connect Wallet button ── */
        #ton-connect-btn {{
            background: #0098EA;
            color: #fff;
            border: none;
            border-radius: 10px;
            padding: 8px 20px;
            font-size: 14px;
            font-weight: 600;
            cursor: pointer;
            white-space: nowrap;
            box-shadow: 0 0 12px rgba(0,152,234,0.3);
            transition: all 0.2s;
        }}
        #ton-connect-btn:hover {{
            transform: translateY(-1px);
            box-shadow: 0 0 20px rgba(0,152,234,0.5);
        }}

        /* Status dot indicator */
        #ton-connect-btn::before {{
            content: "";
            display: inline-block;
            width: 8px; height: 8px;
            border-radius: 50%;
            background: #6b7280;
            margin-right: 8px;
            vertical-align: middle;
        }}
        #ton-connect-btn.connected::before {{
            background: #2ecc71;
            box-shadow: 0 0 6px rgba(46,204,113,0.6);
        }}

        #ton-connect-btn.connected {{
            background: #2ecc71;
        }}
        #ton-connect-btn.connected:hover {{
            background: #e74c3c;
        }}

        /* ── Telegram Login button ── */
        #telegram-login-btn {{
            background: #2AABEE;
            color: #fff;
            border: none;
            border-radius: 10px;
            padding: 8px 20px;
            font-size: 14px;
            font-weight: 600;
            cursor: pointer;
            white-space: nowrap;
            box-shadow: 0 0 12px rgba(42,171,238,0.3);
            transition: all 0.2s;
        }}
        #telegram-login-btn:hover {{
            transform: translateY(-1px);
            box-shadow: 0 0 20px rgba(42,171,238,0.5);
        }}
        #telegram-login-btn::before {{
            content: "";
            display: inline-block;
            width: 8px; height: 8px;
            border-radius: 50%;
            background: #6b7280;
            margin-right: 8px;
            vertical-align: middle;
        }}
        #telegram-login-btn.connected::before {{
            background: #2ecc71;
            box-shadow: 0 0 6px rgba(46,204,113,0.6);
        }}
        #telegram-login-btn.connected {{
            background: #2ecc71;
        }}
        #telegram-login-btn.connected:hover {{
            background: #e74c3c;
        }}

        /* ── Topbar buttons container ── */
        #topbar-buttons {{
            display: flex;
            align-items: center;
            gap: 8px;
        }}

        /* ── HTTP method colors ── */
        .swagger-ui .opblock.opblock-get {{ background: rgba(0,152,234,0.05); border-color: #0098EA; }}
        .swagger-ui .opblock.opblock-get .opblock-summary-method {{ background: #0098EA; }}
        .swagger-ui .opblock.opblock-post .opblock-summary-method {{ background: #1a9a5c; }}
        .swagger-ui .opblock.opblock-put .opblock-summary-method {{ background: #e6a23c; }}
        .swagger-ui .opblock.opblock-delete .opblock-summary-method {{ background: #c0392b; }}
        .swagger-ui .opblock.opblock-patch .opblock-summary-method {{ background: #8e44ad; }}
    </style>
</head>
<body>
    <div id="swagger-ui"></div>

    <script src="https://unpkg.com/swagger-ui-dist@{SWAGGER_UI_VERSION}/swagger-ui-bundle.js"></script>
    <script src="https://unpkg.com/swagger-ui-dist@{SWAGGER_UI_VERSION}/swagger-ui-standalone-preset.js"></script>
    <script src="https://unpkg.com/@tonconnect/ui@{TONCONNECT_UI_VERSION}/dist/tonconnect-ui.min.js"></script>

    <script>
    (function() {{
        const MANIFEST_URL = "{tonconnect_manifest_url}";
        const LOGO_URL = "{LOGO_URL}";
        const TELEGRAM_OAUTH_ENABLED = {"true" if telegram_oauth_enabled else "false"};
        let tonConnectUI = null;
        let swaggerUI = null;
        let connectedAddress = null;
        let telegramConnected = false;

        // --- Swagger UI ---
        swaggerUI = SwaggerUIBundle({{
            url: "{openapi_url}",
            dom_id: "#swagger-ui",
            presets: [
                SwaggerUIBundle.presets.apis,
                SwaggerUIStandalonePreset,
            ],
            layout: "StandaloneLayout",
            deepLinking: true,
            onComplete: function() {{
                injectTonConnectButton();
                initTonConnect();
                if (TELEGRAM_OAUTH_ENABLED) {{ injectTelegramButton(); }}
            }},
        }});

        // --- Button injection ---
        function injectTonConnectButton() {{
            var topbar = document.querySelector(".topbar");
            if (!topbar) return;

            // Remove search bar + Explore
            var searchBar = topbar.querySelector(".download-url-wrapper");
            if (searchBar) searchBar.remove();

            // Replace Swagger logo with icon + text
            var logoLink = topbar.querySelector(".topbar-wrapper a");
            if (logoLink) {{
                logoLink.innerHTML =
                    '<img src="' + LOGO_URL + '" alt="Tokemons" height="28" style="border-radius:6px">'
                    + '<span style="color:#fff;font-family:Inter,sans-serif;font-size:18px;font-weight:700;margin-left:10px">'
                    + 'Tokemons API</span>'
                    + '<span style="background:rgba(255,255,255,0.15);color:#7ec8f0;padding:2px 8px;border-radius:4px;font-size:11px;font-weight:500;margin-left:10px">'
                    + 'v2.0.0</span>';
            }}

            // Add Connect Wallet button into .topbar-wrapper (flex container)
            var topbarWrapper = topbar.querySelector(".topbar-wrapper");
            if (!topbarWrapper) topbarWrapper = topbar;

            var buttonsContainer = document.createElement("div");
            buttonsContainer.id = "topbar-buttons";
            topbarWrapper.appendChild(buttonsContainer);

            var btn = document.createElement("button");
            btn.id = "ton-connect-btn";
            btn.textContent = "Connect Wallet";
            btn.onclick = handleButtonClick;
            buttonsContainer.appendChild(btn);
        }}

        // --- TonConnect ---
        function initTonConnect() {{
            if (typeof TonConnectUI === "undefined" && typeof TON_CONNECT_UI !== "undefined") {{
                window.TonConnectUI = TON_CONNECT_UI;
            }}

            var TonConnectUIClass =
                (typeof TonConnectUI !== "undefined" && TonConnectUI.TonConnectUI) ||
                (typeof TON_CONNECT_UI !== "undefined" && TON_CONNECT_UI.TonConnectUI) ||
                null;

            if (!TonConnectUIClass) {{
                console.error("[TonConnect] SDK not loaded");
                return;
            }}

            tonConnectUI = new TonConnectUIClass({{
                manifestUrl: MANIFEST_URL,
            }});

            var nonce = typeof crypto.randomUUID === "function"
                ? crypto.randomUUID()
                : Array.from(crypto.getRandomValues(new Uint8Array(16)),
                    function(b) {{ return b.toString(16).padStart(2, "0"); }}).join("");

            tonConnectUI.setConnectRequestParameters({{
                state: "ready",
                value: {{ tonProof: nonce }},
            }});

            tonConnectUI.onStatusChange(handleWalletStatusChange);
        }}

        function handleWalletStatusChange(wallet) {{
            var btn = document.getElementById("ton-connect-btn");
            if (!btn) return;

            if (wallet && wallet.connectItems && wallet.connectItems.tonProof) {{
                var proof = wallet.connectItems.tonProof.proof;
                connectedAddress = formatAddress(wallet);
                setConnectedState(btn, connectedAddress);
                authenticateWithProof(wallet, proof);
            }} else if (wallet) {{
                connectedAddress = formatAddress(wallet);
                setConnectedState(btn, connectedAddress + " (no proof)");
            }} else {{
                connectedAddress = null;
                setDisconnectedState(btn);
                clearSwaggerAuth();
            }}
        }}

        function setConnectedState(btn, address) {{
            var shortAddr = "Wallet: " + address.slice(0, 8) + "...";
            btn.textContent = shortAddr;
            btn.classList.add("connected");
            btn.dataset.shortAddr = shortAddr;

            // Disconnect hover behavior
            btn.onmouseenter = function() {{
                btn.textContent = "Disconnect Wallet";
                btn.style.background = "#e74c3c";
            }};
            btn.onmouseleave = function() {{
                btn.textContent = btn.dataset.shortAddr;
                btn.style.background = "";
            }};
        }}

        function setDisconnectedState(btn) {{
            btn.textContent = "Connect Wallet";
            btn.classList.remove("connected");
            btn.dataset.shortAddr = "";
            btn.onmouseenter = null;
            btn.onmouseleave = null;
            btn.style.background = "";
        }}

        function formatAddress(wallet) {{
            var workchain = wallet.account.chain === "-239" ? "0" : "-1";
            return workchain + ":" + wallet.account.address.slice(-64);
        }}

        async function authenticateWithProof(wallet, proof) {{
            var address = formatAddress(wallet);
            var body = {{
                address: address,
                proof: {{
                    domain: proof.domain.value,
                    timestamp: proof.timestamp,
                    payload: proof.payload,
                    signature: proof.signature,
                    state_init: wallet.account.walletStateInit || null,
                }},
                public_key: wallet.account.publicKey || null,
            }};

            try {{
                var resp = await fetch("/v1/auth/ton-proof", {{
                    method: "POST",
                    headers: {{ "Content-Type": "application/json" }},
                    body: JSON.stringify(body),
                }});

                if (!resp.ok) {{
                    var err = await resp.json();
                    console.error("[TonConnect] Auth failed:", err);
                    alert("Auth failed: " + (err.detail || resp.statusText));
                    return;
                }}

                var data = await resp.json();
                setSwaggerAuth(data.access_token);
                console.log("[TonConnect] Authenticated successfully");
            }} catch (e) {{
                console.error("[TonConnect] Auth error:", e);
                alert("Auth error: " + e.message);
            }}
        }}

        function setSwaggerAuth(token) {{
            if (swaggerUI) {{
                swaggerUI.preauthorizeApiKey("BearerAuth", token);
            }}
        }}

        function clearSwaggerAuth() {{
            if (swaggerUI) {{
                swaggerUI.getSystem().authActions.logout(["BearerAuth"]);
            }}
        }}

        async function handleButtonClick() {{
            if (!tonConnectUI) {{
                alert("TonConnect SDK not initialized");
                return;
            }}

            if (connectedAddress) {{
                await tonConnectUI.disconnect();
            }} else {{
                await tonConnectUI.openModal();
            }}
        }}

        // --- Telegram OAuth ---
        function injectTelegramButton() {{
            var topbarWrapper = document.querySelector(".topbar-wrapper");
            if (!topbarWrapper) return;

            var btn = document.createElement("button");
            btn.id = "telegram-login-btn";
            btn.textContent = "Sign in with Telegram";
            btn.onclick = handleTelegramLogin;

            // Insert into the buttons container, before the TonConnect button
            var container = document.getElementById("topbar-buttons");
            if (container) {{
                var tonBtn = document.getElementById("ton-connect-btn");
                if (tonBtn) {{
                    container.insertBefore(btn, tonBtn);
                }} else {{
                    container.appendChild(btn);
                }}
            }} else {{
                topbarWrapper.appendChild(btn);
            }}
        }}

        function handleTelegramLogin() {{
            if (telegramConnected) {{
                telegramConnected = false;
                clearSwaggerAuth();
                setTelegramDisconnected();
                return;
            }}
            var w = 500, h = 600;
            var left = (screen.width - w) / 2;
            var top = (screen.height - h) / 2;
            window.open(
                "/v1/auth/telegram/login",
                "telegram_oauth",
                "width=" + w + ",height=" + h + ",left=" + left + ",top=" + top
            );
        }}

        function setTelegramConnected(label) {{
            var btn = document.getElementById("telegram-login-btn");
            if (!btn) return;
            btn.textContent = label || "Telegram Connected";
            btn.classList.add("connected");
            btn.dataset.label = btn.textContent;
            btn.onmouseenter = function() {{
                btn.textContent = "Disconnect Telegram";
                btn.style.background = "#e74c3c";
            }};
            btn.onmouseleave = function() {{
                btn.textContent = btn.dataset.label;
                btn.style.background = "";
            }};
        }}

        function setTelegramDisconnected() {{
            var btn = document.getElementById("telegram-login-btn");
            if (!btn) return;
            btn.textContent = "Sign in with Telegram";
            btn.classList.remove("connected");
            btn.dataset.label = "";
            btn.onmouseenter = null;
            btn.onmouseleave = null;
            btn.style.background = "";
        }}

        window.addEventListener("message", function(event) {{
            if (event.origin !== window.location.origin) return;
            if (event.data && event.data.type === "telegram_oauth_success") {{
                telegramConnected = true;
                setSwaggerAuth(event.data.access_token);
                setTelegramConnected("Telegram Connected");
            }}
            if (event.data && event.data.type === "telegram_oauth_error") {{
                alert("Telegram auth failed: " + event.data.error);
            }}
        }});
    }})();
    </script>
</body>
</html>
"""
    return HTMLResponse(content=html, media_type="text/html")
