"""Messaging channels (Telegram now; WhatsApp, Viber later).

`base` holds what every channel shares: bot tokens kept outside build.json (mode 0600),
pairing chats with a one-time code, and turning an incoming message into a stored chat
turn with an answer. Each channel module only adds its transport (receive and send).
"""
