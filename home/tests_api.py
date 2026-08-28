"""Tests for the mobile JSON API (home/api_*.py), separate from the
pure-function tests in home/tests.py."""

import time
from unittest.mock import patch

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from .models import GameRoom, Player


AUTH0_TEST_DOMAIN = "test-tenant.auth0.com"


def _make_id_token(rsa_key, sub="auth0|abc123", email="player@example.com",
                    nickname="player1", audience="mobile-client-id"):
    now = int(time.time())
    payload = {
        "sub": sub,
        "email": email,
        "email_verified": True,
        "name": "Player One",
        "nickname": nickname,
        "picture": "https://example.com/avatar.png",
        "aud": audience,
        "iss": f"https://{AUTH0_TEST_DOMAIN}/",
        "iat": now,
        "exp": now + 3600,
    }
    return jwt.encode(payload, rsa_key, algorithm="RS256")


@override_settings(
    SOCIAL_AUTH_AUTH0_DOMAIN=AUTH0_TEST_DOMAIN,
    SOCIAL_AUTH_AUTH0_KEY="web-client-id",
    SOCIAL_AUTH_AUTH0_MOBILE_KEY="mobile-client-id",
)
class Auth0TokenApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.rsa_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        public_jwk = jwt.algorithms.RSAAlgorithm.to_jwk(
            self.rsa_key.public_key(), as_dict=True)
        public_jwk["kid"] = "test-key"
        self.jwks = {"keys": [public_jwk]}

    def test_valid_id_token_issues_jwt_and_creates_user(self):
        id_token = _make_id_token(self.rsa_key)
        with patch("home.auth0_mobile.MobileAuth0OAuth2.get_json", return_value=self.jwks):
            resp = self.client.post(
                "/api/auth/auth0-token/", {"id_token": id_token}, format="json")

        self.assertEqual(resp.status_code, 200, resp.data)
        self.assertIn("access", resp.data)
        self.assertIn("refresh", resp.data)
        self.assertEqual(resp.data["user"]["username"], "player1")
        self.assertEqual(User.objects.count(), 1)

    def test_second_login_reuses_same_user(self):
        id_token = _make_id_token(self.rsa_key)
        with patch("home.auth0_mobile.MobileAuth0OAuth2.get_json", return_value=self.jwks):
            self.client.post("/api/auth/auth0-token/", {"id_token": id_token}, format="json")
            resp2 = self.client.post("/api/auth/auth0-token/", {"id_token": id_token}, format="json")

        self.assertEqual(resp2.status_code, 200, resp2.data)
        self.assertEqual(User.objects.count(), 1)

    def test_invalid_signature_rejected(self):
        other_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        id_token = _make_id_token(other_key)  # signed with a key not in self.jwks
        with patch("home.auth0_mobile.MobileAuth0OAuth2.get_json", return_value=self.jwks):
            resp = self.client.post(
                "/api/auth/auth0-token/", {"id_token": id_token}, format="json")

        self.assertEqual(resp.status_code, 401)

    def test_missing_id_token_rejected(self):
        resp = self.client.post("/api/auth/auth0-token/", {}, format="json")
        self.assertEqual(resp.status_code, 400)


class GameApiTestCase(TestCase):
    """Base with an authenticated APIClient helper."""

    def _auth_client(self, username):
        user = User.objects.create_user(username=username, password="unused")
        client = APIClient()
        access = str(RefreshToken.for_user(user).access_token)
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
        return user, client


class RoomLifecycleApiTests(GameApiTestCase):
    def test_create_join_and_fill_room_deals(self):
        alice, alice_client = self._auth_client("alice")
        bob, bob_client = self._auth_client("bob")

        resp = alice_client.post("/api/rooms/create/")
        self.assertEqual(resp.status_code, 201, resp.data)
        room_code = resp.data["room_code"]
        self.assertEqual(resp.data["phase"], "waiting")
        self.assertTrue(resp.data["waiting_for_more_players"])

        resp = bob_client.post("/api/rooms/join/", {"room_code": room_code}, format="json")
        self.assertEqual(resp.status_code, 200, resp.data)
        self.assertEqual(resp.data["player_count"], 2)

        # Add a bot to fill the room (MAX_PLAYERS=3) -> should trigger a deal.
        resp = alice_client.post(f"/api/rooms/{room_code}/add-bot/")
        self.assertEqual(resp.data["player_count"], 3)
        self.assertEqual(resp.data["phase"], "betting")

        room = GameRoom.objects.get(room_code=room_code)
        self.assertTrue(room.game_started)
        for p in Player.objects.filter(room=room):
            self.assertEqual(len(p.card), 3)

    def test_join_unknown_room_404(self):
        _, client = self._auth_client("nobody")
        resp = client.post("/api/rooms/join/", {"room_code": "doesnotexist"}, format="json")
        self.assertEqual(resp.status_code, 404)

    def test_opponent_cards_hidden_until_folded(self):
        alice, alice_client = self._auth_client("alice2")
        bob, bob_client = self._auth_client("bob2")
        resp = alice_client.post("/api/rooms/create/")
        room_code = resp.data["room_code"]
        bob_client.post("/api/rooms/join/", {"room_code": room_code}, format="json")
        alice_client.post(f"/api/rooms/{room_code}/add-bot/")

        resp = alice_client.get(f"/api/rooms/{room_code}/betting/")
        self.assertEqual(resp.data["phase"], "betting")
        for opp in resp.data["opponents"]:
            if not opp["is_folded"]:
                self.assertIsNone(opp["card"])
                self.assertEqual(opp["card_count"], 3)


class BettingRoundApiTests(GameApiTestCase):
    def _room_full_of_bots(self, username):
        user, client = self._auth_client(username)
        resp = client.post("/api/rooms/create/")
        room_code = resp.data["room_code"]
        client.post(f"/api/rooms/{room_code}/add-bot/")
        client.post(f"/api/rooms/{room_code}/add-bot/")
        return user, client, room_code

    def test_full_round_reaches_reveal_and_settles_once(self):
        user, client, room_code = self._room_full_of_bots("carol")

        # Keep folding/chaal-ing until the round ends, bots auto-play in
        # between. Cap iterations as a safety net against infinite loops.
        phase = None
        for _ in range(50):
            state = client.get(f"/api/rooms/{room_code}/betting/").data
            phase = state["phase"]
            if phase == "reveal":
                break
            if state["is_my_turn"]:
                resp = client.post(f"/api/rooms/{room_code}/fold/")
                phase = resp.data.get("phase")
                if phase == "reveal":
                    break
        self.assertEqual(phase, "reveal")

        resp1 = client.get(f"/api/rooms/{room_code}/reveal/")
        self.assertEqual(resp1.status_code, 200, resp1.data)
        winner_balance_1 = resp1.data["winner"]["balance"]

        resp2 = client.get(f"/api/rooms/{room_code}/reveal/")
        self.assertEqual(resp2.status_code, 200, resp2.data)
        winner_balance_2 = resp2.data["winner"]["balance"]

        # Settling twice must not double-award the pot.
        self.assertEqual(winner_balance_1, winner_balance_2)

        # Reveal shows everyone's cards regardless of fold state.
        for p in resp1.data["players"]:
            self.assertIsNotNone(p["card"])

    def test_reset_after_reveal_clears_bots_like_web_flow(self):
        user, client, room_code = self._room_full_of_bots("dave")
        for _ in range(50):
            state = client.get(f"/api/rooms/{room_code}/betting/").data
            if state["phase"] == "reveal":
                break
            if state["is_my_turn"]:
                client.post(f"/api/rooms/{room_code}/fold/")
        client.get(f"/api/rooms/{room_code}/reveal/")

        resp = client.post(f"/api/rooms/{room_code}/reset/")
        self.assertEqual(resp.status_code, 200, resp.data)
        # Mirrors views.start_game clearing stale bots on a non-started room.
        self.assertEqual(resp.data["player_count"], 1)
        self.assertEqual(resp.data["phase"], "waiting")


class AvatarsApiTests(GameApiTestCase):
    def test_avatars_endpoint_returns_choices(self):
        resp = APIClient().get("/api/avatars/")
        self.assertEqual(resp.status_code, 200)
        self.assertGreater(len(resp.data), 0)
        self.assertIn("emoji", resp.data[0])
