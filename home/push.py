"""Best-effort "it's your turn" push notifications via Expo's push API.
Registration is mobile-only (home/api_views.py); sending is triggered from
_advance_turn in home/views.py, the single place turn_player actually
changes for every action path (chaal/fold/raise/bot auto-play).

Sending is fire-and-forget: this project has no background task queue, so
the HTTP call happens inline on a short timeout, and any failure (network
down, invalid token, Expo outage) is swallowed rather than raised -- a
notification failing must never block the turn advance it's attached to.
"""

import logging

import requests

from .models import DeviceToken

logger = logging.getLogger(__name__)

EXPO_PUSH_URL = "https://exp.host/--/api/v2/push/send"


def register_device_token(user, token):
    DeviceToken.objects.update_or_create(token=token, defaults={"user": user})


def unregister_device_token(user, token):
    DeviceToken.objects.filter(user=user, token=token).delete()


def notify_turn(user, room_code):
    if user is None:
        return
    tokens = list(DeviceToken.objects.filter(user=user).values_list("token", flat=True))
    if not tokens:
        return

    messages = [
        {"to": token, "title": "Teen Patti", "body": "It's your turn!",
         "data": {"room_code": room_code}}
        for token in tokens
    ]
    try:
        requests.post(EXPO_PUSH_URL, json=messages, timeout=2)
    except requests.RequestException:
        logger.warning("Expo push failed for room %s", room_code, exc_info=True)
