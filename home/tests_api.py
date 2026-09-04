"""Tests for the mobile JSON API (home/api_*.py), separate from the
pure-function tests in home/tests.py."""

import time
from datetime import timedelta
from unittest.mock import patch

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from .models import DeviceToken, GameRoom, Player, PlayerProfile
from .views import _advance_turn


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

    def test_custom_boot_amount_used_for_deal_and_reset(self):
        alice, alice_client = self._auth_client("iris")
        resp = alice_client.post("/api/rooms/create/", {"boot_amount": 50}, format="json")
        self.assertEqual(resp.status_code, 201, resp.data)
        room_code = resp.data["room_code"]
        self.assertEqual(resp.data["boot_amount"], 50)

        alice_client.post(f"/api/rooms/{room_code}/add-bot/")
        resp = alice_client.post(f"/api/rooms/{room_code}/add-bot/")
        self.assertEqual(resp.data["phase"], "betting")
        room = GameRoom.objects.get(room_code=room_code)
        self.assertEqual(room.current_stake, 50)

        # Play the hand out, then confirm reset resets to the room's boot
        # amount, not the global default.
        for _ in range(50):
            state = alice_client.get(f"/api/rooms/{room_code}/betting/").data
            if state["phase"] == "reveal":
                break
            if state["is_my_turn"]:
                alice_client.post(f"/api/rooms/{room_code}/fold/")
        alice_client.get(f"/api/rooms/{room_code}/reveal/")
        resp = alice_client.post(f"/api/rooms/{room_code}/reset/")
        room.refresh_from_db()
        self.assertEqual(room.current_stake, 50)

    def test_invalid_boot_amount_rejected(self):
        _, client = self._auth_client("jack")
        resp = client.post("/api/rooms/create/", {"boot_amount": 5}, format="json")
        self.assertEqual(resp.status_code, 400)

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

    def test_side_pot_settlement_stable_across_repeated_reveal(self):
        """Simulates a side-pot scenario by setting differing bet_amount
        contributions directly (the raise/all-in endpoints land in a later
        build step) -- isolates and verifies the settlement wiring itself:
        the low contributor can only win the layer they funded, and
        calling reveal twice must not change ANY player's balance."""
        user, client, room_code = self._room_full_of_bots("erin")
        room = GameRoom.objects.get(room_code=room_code)
        players = list(Player.objects.filter(room=room).order_by('id'))
        self.assertEqual(len(players), 3)

        # Smallest contributor has the unbeatable hand -- should win only
        # the layer everyone funded, not the extra the other two staked.
        players[0].card = ['A♠', 'A♥', 'A♦']  # trail
        players[0].bet_amount = 60
        players[0].is_folded = False
        players[0].save()

        players[1].card = ['2♠', '7♥', 'J♦']  # high card
        players[1].bet_amount = 100
        players[1].is_folded = False
        players[1].save()

        players[2].card = ['3♠', '8♥', 'K♦']  # high card, beats players[1]
        players[2].bet_amount = 100
        players[2].is_folded = False
        players[2].save()

        resp1 = client.get(f"/api/rooms/{room_code}/reveal/")
        self.assertEqual(resp1.status_code, 200, resp1.data)
        payouts_by_id = {p["player_id"]: p["amount"] for p in resp1.data["payouts"]}

        # Layer 1 (0-60, all 3 contributed): 60*3=180 -> best hand (trail).
        # Layer 2 (60-100, players 1&2 only): 40*2=80 -> better high card.
        self.assertEqual(payouts_by_id.get(players[0].id), 180)
        self.assertEqual(payouts_by_id.get(players[2].id), 80)
        self.assertEqual(payouts_by_id.get(players[1].id, 0), 0)
        self.assertEqual(sum(payouts_by_id.values()), 260)  # 60+100+100

        balances_after_first = {
            p.id: Player.objects.get(pk=p.id).balance for p in players}

        resp2 = client.get(f"/api/rooms/{room_code}/reveal/")
        self.assertEqual(resp2.status_code, 200, resp2.data)
        balances_after_second = {
            p.id: Player.objects.get(pk=p.id).balance for p in players}

        self.assertEqual(balances_after_first, balances_after_second)

        # Regression: settlement used to zero bet_amount/is_folded/is_all_in
        # as part of "resetting for the next hand," which made a SECOND
        # fetch of this same page recompute payouts from already-zeroed
        # data and show an empty result -- even though the real payout had
        # already happened correctly. The response itself, not just the
        # DB balances, must stay identical across repeat calls.
        payouts_by_id_2 = {p["player_id"]: p["amount"] for p in resp2.data["payouts"]}
        self.assertEqual(payouts_by_id, payouts_by_id_2)
        self.assertEqual(resp1.data["winner"]["id"], resp2.data["winner"]["id"])

    def test_raise_updates_current_stake_for_downstream_players(self):
        user, client, room_code = self._room_full_of_bots("gina")
        room = GameRoom.objects.get(room_code=room_code)
        self.assertEqual(room.current_stake, 20)

        state = client.get(f"/api/rooms/{room_code}/betting/").data
        self.assertTrue(state["is_my_turn"])
        self.assertEqual(state["min_raise_to"], 40)

        resp = client.post(f"/api/rooms/{room_code}/raise/",
                            {"new_stake": 40}, format="json")
        self.assertEqual(resp.status_code, 200, resp.data)

        room.refresh_from_db()
        self.assertEqual(room.current_stake, 40)

        # A fresh fetch (not the raise response itself) must show the
        # raised stake too -- proves it's read from shared room state, not
        # cached on the raiser's own request.
        state2 = client.get(f"/api/rooms/{room_code}/betting/").data
        if state2["phase"] == "betting":
            self.assertEqual(state2["current_stake"], 40)

    def test_raise_below_minimum_rejected(self):
        user, client, room_code = self._room_full_of_bots("hank")
        resp = client.post(f"/api/rooms/{room_code}/raise/",
                            {"new_stake": 30}, format="json")  # min is 40
        self.assertEqual(resp.status_code, 400)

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


class AdvanceTurnAllInTests(TestCase):
    """Direct tests of _advance_turn's all-in-aware skip logic (imported
    from home.views, shared by both the web and API layers) -- avoids
    fighting bot randomness through HTTP by setting up player state
    directly."""

    def test_all_in_player_is_skipped_but_hand_continues(self):
        room = GameRoom.objects.create(
            room_code="allin1", game_started=True, current_stake=20)
        p1 = Player.objects.create(room=room, is_bot=True, card=['A♠', 'A♥', 'A♦'],
                                    balance=200)
        p2 = Player.objects.create(room=room, is_bot=True, card=['2♠', '7♥', 'J♦'],
                                    balance=0, is_all_in=True, bet_amount=40)
        p3 = Player.objects.create(room=room, is_bot=True, card=['3♠', '8♥', 'K♦'],
                                    balance=200)
        room.turn_player = p1
        room.save(update_fields=["turn_player"])

        round_over = _advance_turn(room)

        self.assertFalse(round_over)
        room.refresh_from_db()
        self.assertEqual(room.turn_player_id, p3.id)  # p2 (all-in) skipped

    def test_hand_ends_when_only_one_player_can_still_act(self):
        room = GameRoom.objects.create(
            room_code="allin2", game_started=True, current_stake=20)
        p1 = Player.objects.create(room=room, is_bot=True, card=['A♠', 'A♥', 'A♦'],
                                    balance=200)
        Player.objects.create(room=room, is_bot=True, card=['2♠', '7♥', 'J♦'],
                               balance=0, is_all_in=True, bet_amount=40)
        Player.objects.create(room=room, is_bot=True, card=['3♠', '8♥', 'K♦'],
                               balance=0, is_all_in=True, bet_amount=40)
        room.turn_player = p1
        room.save(update_fields=["turn_player"])

        round_over = _advance_turn(room)

        self.assertTrue(round_over)  # only p1 can still act -> showdown

    def test_fold_out_still_ends_hand_even_with_an_all_in_player(self):
        """The <=1-non-folded-player fold-out check must still fire even
        though it's now checked alongside the all-in check."""
        room = GameRoom.objects.create(
            room_code="allin3", game_started=True, current_stake=20)
        p1 = Player.objects.create(room=room, is_bot=True, card=['A♠', 'A♥', 'A♦'],
                                    balance=200)
        Player.objects.create(room=room, is_bot=True, card=['2♠', '7♥', 'J♦'],
                               balance=0, is_all_in=True, bet_amount=40)
        Player.objects.create(room=room, is_bot=True, card=['3♠', '8♥', 'K♦'],
                               is_folded=True)
        room.turn_player = p1
        room.save(update_fields=["turn_player"])

        self.assertTrue(_advance_turn(room))


class PushNotificationTests(GameApiTestCase):
    def test_register_and_unregister_device_token(self):
        user, client = self._auth_client("push_a")
        resp = client.post("/api/push/register/", {"token": "ExponentPushToken[abc]"}, format="json")
        self.assertEqual(resp.status_code, 200, resp.data)
        self.assertEqual(DeviceToken.objects.filter(user=user).count(), 1)

        # Registering the same token again is idempotent, not a duplicate.
        client.post("/api/push/register/", {"token": "ExponentPushToken[abc]"}, format="json")
        self.assertEqual(DeviceToken.objects.filter(user=user).count(), 1)

        resp = client.post("/api/push/unregister/", {"token": "ExponentPushToken[abc]"}, format="json")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(DeviceToken.objects.filter(user=user).count(), 0)

    def test_register_requires_token(self):
        _, client = self._auth_client("push_b")
        resp = client.post("/api/push/register/", {}, format="json")
        self.assertEqual(resp.status_code, 400)

    @patch("home.push.requests.post")
    def test_advance_turn_notifies_the_new_human_turn_player(self, mock_post):
        alice, _ = self._auth_client("push_c")
        DeviceToken.objects.create(user=alice, token="ExponentPushToken[xyz]")

        room = GameRoom.objects.create(room_code="pushroom", game_started=True, current_stake=20)
        bot = Player.objects.create(room=room, is_bot=True, card=['A♠', 'A♥', 'A♦'], balance=200)
        alice_player = Player.objects.create(
            room=room, user=alice, card=['2♠', '7♥', 'J♦'], balance=200)
        room.turn_player = bot
        room.save(update_fields=["turn_player"])

        _advance_turn(room)

        mock_post.assert_called_once()
        _, kwargs = mock_post.call_args
        messages = kwargs["json"]
        self.assertEqual(len(messages), 1)
        self.assertEqual(messages[0]["to"], "ExponentPushToken[xyz]")
        self.assertEqual(messages[0]["data"]["room_code"], "pushroom")

    @patch("home.push.requests.post")
    def test_advance_turn_does_not_notify_when_next_player_is_a_bot(self, mock_post):
        room = GameRoom.objects.create(room_code="pushroom2", game_started=True, current_stake=20)
        p1 = Player.objects.create(room=room, is_bot=True, card=['A♠', 'A♥', 'A♦'], balance=200)
        Player.objects.create(room=room, is_bot=True, card=['2♠', '7♥', 'J♦'], balance=200)
        room.turn_player = p1
        room.save(update_fields=["turn_player"])

        _advance_turn(room)

        mock_post.assert_not_called()

    @patch("home.push.requests.post")
    def test_notify_turn_swallows_request_exceptions(self, mock_post):
        import requests
        mock_post.side_effect = requests.RequestException("boom")

        alice, _ = self._auth_client("push_d")
        DeviceToken.objects.create(user=alice, token="ExponentPushToken[err]")

        from .push import notify_turn
        notify_turn(alice, "someroom")  # must not raise


class AvatarsApiTests(GameApiTestCase):
    def test_avatars_endpoint_returns_choices(self):
        resp = APIClient().get("/api/avatars/")
        self.assertEqual(resp.status_code, 200)
        self.assertGreater(len(resp.data), 0)
        self.assertIn("emoji", resp.data[0])


class ReactionApiTests(GameApiTestCase):
    def test_emotes_endpoint_returns_choices(self):
        resp = APIClient().get("/api/emotes/")
        self.assertEqual(resp.status_code, 200)
        self.assertGreater(len(resp.data), 0)
        self.assertIn("emoji", resp.data[0])
        self.assertIn("id", resp.data[0])

    def test_react_in_room_succeeds(self):
        alice, alice_client = self._auth_client("karl")
        resp = alice_client.post("/api/rooms/create/")
        room_code = resp.data["room_code"]

        resp = alice_client.post(
            f"/api/rooms/{room_code}/react/", {"emote_id": "clap"}, format="json")
        self.assertEqual(resp.status_code, 204)

    def test_react_with_unknown_emote_rejected(self):
        alice, alice_client = self._auth_client("lena")
        resp = alice_client.post("/api/rooms/create/")
        room_code = resp.data["room_code"]

        resp = alice_client.post(
            f"/api/rooms/{room_code}/react/", {"emote_id": "nonexistent"}, format="json")
        self.assertEqual(resp.status_code, 400)

    def test_react_by_non_player_rejected(self):
        alice, alice_client = self._auth_client("mia")
        resp = alice_client.post("/api/rooms/create/")
        room_code = resp.data["room_code"]

        _, outsider_client = self._auth_client("nico")
        resp = outsider_client.post(
            f"/api/rooms/{room_code}/react/", {"emote_id": "clap"}, format="json")
        self.assertEqual(resp.status_code, 403)


class FriendsApiTests(GameApiTestCase):
    def test_friend_code_is_stable_across_calls(self):
        _, client = self._auth_client("oscar")
        resp1 = client.get("/api/friends/code/")
        resp2 = client.get("/api/friends/code/")
        self.assertEqual(resp1.status_code, 200)
        self.assertEqual(resp1.data["code"], resp2.data["code"])

    def test_cannot_friend_yourself(self):
        _, client = self._auth_client("pia")
        code = client.get("/api/friends/code/").data["code"]
        resp = client.post("/api/friends/add/", {"code": code}, format="json")
        self.assertEqual(resp.status_code, 400)

    def test_unknown_code_rejected(self):
        _, client = self._auth_client("quinn")
        resp = client.post("/api/friends/add/", {"code": "doesnotexist"}, format="json")
        self.assertEqual(resp.status_code, 404)

    def test_duplicate_request_rejected(self):
        alice, alice_client = self._auth_client("rex")
        bob, bob_client = self._auth_client("sam")
        bob_code = bob_client.get("/api/friends/code/").data["code"]

        resp1 = alice_client.post("/api/friends/add/", {"code": bob_code}, format="json")
        resp2 = alice_client.post("/api/friends/add/", {"code": bob_code}, format="json")
        self.assertEqual(resp1.status_code, 201)
        self.assertEqual(resp2.status_code, 400)

    def test_full_friend_and_invite_flow(self):
        alice, alice_client = self._auth_client("tara")
        bob, bob_client = self._auth_client("uma")

        # Alice sends Bob a request via Bob's code.
        bob_code = bob_client.get("/api/friends/code/").data["code"]
        resp = alice_client.post("/api/friends/add/", {"code": bob_code}, format="json")
        self.assertEqual(resp.status_code, 201)

        # Bob sees it pending, accepts it.
        pending = bob_client.get("/api/friends/requests/").data
        self.assertEqual(len(pending), 1)
        request_id = pending[0]["id"]
        resp = bob_client.post(f"/api/friends/requests/respond/{request_id}/accept/")
        self.assertEqual(resp.status_code, 200)

        # Both now see each other as friends.
        alice_friends = alice_client.get("/api/friends/mine/").data
        bob_friends = bob_client.get("/api/friends/mine/").data
        self.assertEqual([f["user_id"] for f in alice_friends], [bob.id])
        self.assertEqual([f["user_id"] for f in bob_friends], [alice.id])

        # Alice creates a room and invites Bob to it.
        room_code = alice_client.post("/api/rooms/create/").data["room_code"]
        resp = alice_client.post(
            f"/api/rooms/{room_code}/invite/", {"to_user_id": bob.id}, format="json")
        self.assertEqual(resp.status_code, 201)

        # Bob sees the pending invite and accepts it.
        invites = bob_client.get("/api/invites/").data
        self.assertEqual(len(invites), 1)
        self.assertEqual(invites[0]["room_code"], room_code)
        resp = bob_client.post(f"/api/invites/accept/{invites[0]['id']}/")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["room_code"], room_code)

        # Accepting again (already consumed) fails.
        resp = bob_client.post(f"/api/invites/accept/{invites[0]['id']}/")
        self.assertEqual(resp.status_code, 404)

        # Bob's invite list is now empty.
        self.assertEqual(bob_client.get("/api/invites/").data, [])

    def test_declining_a_request_does_not_make_friends(self):
        alice, alice_client = self._auth_client("vik")
        bob, bob_client = self._auth_client("wes")
        bob_code = bob_client.get("/api/friends/code/").data["code"]
        alice_client.post("/api/friends/add/", {"code": bob_code}, format="json")

        request_id = bob_client.get("/api/friends/requests/").data[0]["id"]
        bob_client.post(f"/api/friends/requests/respond/{request_id}/decline/")

        self.assertEqual(alice_client.get("/api/friends/mine/").data, [])
        self.assertEqual(bob_client.get("/api/friends/mine/").data, [])

    def test_cannot_invite_a_non_friend(self):
        alice, alice_client = self._auth_client("xena")
        bob, bob_client = self._auth_client("yuri")
        room_code = alice_client.post("/api/rooms/create/").data["room_code"]

        resp = alice_client.post(
            f"/api/rooms/{room_code}/invite/", {"to_user_id": bob.id}, format="json")
        self.assertEqual(resp.status_code, 403)


class SpectatorApiTests(GameApiTestCase):
    def test_spectator_joining_mid_wait_does_not_trigger_a_deal(self):
        alice, alice_client = self._auth_client("spec_alice")
        watcher, watcher_client = self._auth_client("spec_watcher")
        room_code = alice_client.post("/api/rooms/create/").data["room_code"]

        resp = watcher_client.post("/api/rooms/spectate/", {"room_code": room_code}, format="json")
        self.assertEqual(resp.status_code, 200, resp.data)
        self.assertEqual(resp.data["phase"], "waiting")
        self.assertTrue(resp.data["waiting_for_more_players"])
        # The spectator doesn't count toward the 3-seat cap.
        self.assertEqual(resp.data["player_count"], 1)

        spectator_row = Player.objects.get(room__room_code=room_code, user=watcher)
        self.assertTrue(spectator_row.is_spectator)
        self.assertEqual(spectator_row.card, [])

        room = GameRoom.objects.get(room_code=room_code)
        self.assertFalse(room.game_started)

    def test_spectator_never_dealt_cards_or_made_turn_player_through_a_full_hand(self):
        alice, alice_client = self._auth_client("spec_a")
        bob, bob_client = self._auth_client("spec_b")
        watcher, watcher_client = self._auth_client("spec_c")

        room_code = alice_client.post("/api/rooms/create/").data["room_code"]
        watcher_client.post("/api/rooms/spectate/", {"room_code": room_code}, format="json")
        bob_client.post("/api/rooms/join/", {"room_code": room_code}, format="json")

        # Filling the room with a bot deals the hand -- a spectator present
        # the whole time must not have been counted toward the 3 seats or
        # dealt into the hand.
        resp = alice_client.post(f"/api/rooms/{room_code}/add-bot/")
        self.assertEqual(resp.data["phase"], "betting")
        self.assertEqual(resp.data["player_count"], 3)

        spectator_row = Player.objects.get(room__room_code=room_code, user=watcher)
        self.assertEqual(spectator_row.card, [])
        self.assertFalse(spectator_row.is_all_in)

        watcher_view = watcher_client.get(f"/api/rooms/{room_code}/betting/")
        self.assertEqual(watcher_view.status_code, 200, watcher_view.data)
        self.assertEqual(watcher_view.data["phase"], "betting")
        self.assertTrue(watcher_view.data["is_spectator"])
        self.assertFalse(watcher_view.data["is_my_turn"])
        self.assertIsNone(watcher_view.data["current_player"])
        # The spectator sees every seated player as an "opponent" -- all 3.
        self.assertEqual(len(watcher_view.data["opponents"]), 3)

        room = GameRoom.objects.get(room_code=room_code)
        self.assertNotEqual(room.turn_player_id, spectator_row.id)

        for _ in range(60):
            room = GameRoom.objects.get(room_code=room_code)
            if not room.game_started:
                break
            self.assertNotEqual(room.turn_player_id, spectator_row.id)
            state = alice_client.get(f"/api/rooms/{room_code}/betting/").data
            if state["phase"] == "reveal":
                alice_client.get(f"/api/rooms/{room_code}/reveal/")
                break
            if state["is_my_turn"]:
                alice_client.post(f"/api/rooms/{room_code}/fold/")
            else:
                bstate = bob_client.get(f"/api/rooms/{room_code}/betting/").data
                if bstate.get("is_my_turn"):
                    bob_client.post(f"/api/rooms/{room_code}/fold/")

        alice_client.get(f"/api/rooms/{room_code}/reveal/")

        # The spectator never contributed to the pot or was scored.
        spectator_row.refresh_from_db()
        self.assertEqual(spectator_row.bet_amount, 0)
        self.assertEqual(spectator_row.total_score, 0)


class ProgressionApiTests(GameApiTestCase):
    def test_daily_bonus_first_claim_then_blocked_same_day(self):
        user, client = self._auth_client("bonus_a")
        PlayerProfile.objects.create(user=user, nickname="A", is_active=True)
        room = GameRoom.objects.create(room_code="rbonus1")
        Player.objects.create(room=room, user=user, balance=200, card=[])

        resp = client.post("/api/daily-bonus/")
        self.assertEqual(resp.status_code, 200, resp.data)
        self.assertEqual(resp.data["bonus"], 50)
        self.assertEqual(resp.data["streak_count"], 1)
        self.assertFalse(resp.data["already_claimed"])
        self.assertEqual(resp.data["balance"], 250)

        resp2 = client.post("/api/daily-bonus/")
        self.assertEqual(resp2.data["bonus"], 0)
        self.assertTrue(resp2.data["already_claimed"])
        self.assertEqual(resp2.data["streak_count"], 1)
        self.assertEqual(resp2.data["balance"], 250)

    def test_daily_bonus_streak_continues_and_resets_after_a_gap(self):
        user, client = self._auth_client("bonus_b")
        profile = PlayerProfile.objects.create(user=user, nickname="B", is_active=True)
        room = GameRoom.objects.create(room_code="rbonus2")
        Player.objects.create(room=room, user=user, balance=200, card=[])

        profile.last_claimed_at = timezone.localdate() - timedelta(days=1)
        profile.streak_count = 3
        profile.save(update_fields=["last_claimed_at", "streak_count"])

        resp = client.post("/api/daily-bonus/")
        self.assertEqual(resp.data["streak_count"], 4)
        self.assertEqual(resp.data["bonus"], 80)  # 50 + 3*10

        profile.refresh_from_db()
        profile.last_claimed_at = timezone.localdate() - timedelta(days=3)
        profile.save(update_fields=["last_claimed_at"])

        resp2 = client.post("/api/daily-bonus/")
        self.assertEqual(resp2.data["streak_count"], 1)
        self.assertEqual(resp2.data["bonus"], 50)

    def test_daily_bonus_without_active_profile_rejected(self):
        _, client = self._auth_client("bonus_c")
        resp = client.post("/api/daily-bonus/")
        self.assertEqual(resp.status_code, 400)

    def test_host_achievement_unlocks_on_room_create(self):
        _, client = self._auth_client("ach_host")
        client.post("/api/rooms/create/")
        rows = client.get("/api/achievements/").data
        host = next(a for a in rows if a["slug"] == "host")
        self.assertTrue(host["unlocked"])
        first_win = next(a for a in rows if a["slug"] == "first_win")
        self.assertFalse(first_win["unlocked"])

    def test_win_unlocks_first_win_and_high_roller_and_updates_leaderboard(self):
        alice, alice_client = self._auth_client("ach_winner")
        resp = alice_client.post("/api/rooms/create/")
        room_code = resp.data["room_code"]
        alice_client.post(f"/api/rooms/{room_code}/add-bot/")
        alice_client.post(f"/api/rooms/{room_code}/add-bot/")

        room = GameRoom.objects.get(room_code=room_code)
        players = list(Player.objects.filter(room=room, is_spectator=False).order_by('id'))
        alice_row = next(p for p in players if p.user_id == alice.id)
        bots = [p for p in players if p.is_bot]
        self.assertEqual(len(bots), 2)

        # Force a deterministic outcome (same technique as
        # test_side_pot_settlement_stable_across_repeated_reveal): set
        # contributions/fold state directly rather than relying on random
        # cards, so alice is guaranteed to win a pot >= 100.
        alice_row.bet_amount = 120
        alice_row.save(update_fields=["bet_amount"])
        for b in bots:
            b.is_folded = True
            b.bet_amount = 40
            b.save(update_fields=["is_folded", "bet_amount"])

        resp = alice_client.get(f"/api/rooms/{room_code}/reveal/")
        self.assertEqual(resp.status_code, 200, resp.data)
        self.assertGreaterEqual(resp.data["winner"]["balance"] - 200, 100)

        rows = alice_client.get("/api/achievements/").data
        first_win = next(a for a in rows if a["slug"] == "first_win")
        high_roller = next(a for a in rows if a["slug"] == "high_roller")
        self.assertTrue(first_win["unlocked"])
        self.assertTrue(high_roller["unlocked"])

        leaderboard = alice_client.get("/api/leaderboard/top/").data
        alice_row_lb = next(r for r in leaderboard if r["user_id"] == alice.id)
        self.assertEqual(alice_row_lb["hands_played"], 1)
        self.assertEqual(alice_row_lb["hands_won"], 1)
        self.assertGreater(alice_row_lb["total_score"], 0)

    def test_hand_history_shows_played_hands_with_correct_outcome(self):
        alice, alice_client = self._auth_client("hist_alice")
        resp = alice_client.post("/api/rooms/create/")
        room_code = resp.data["room_code"]
        alice_client.post(f"/api/rooms/{room_code}/add-bot/")
        alice_client.post(f"/api/rooms/{room_code}/add-bot/")

        room = GameRoom.objects.get(room_code=room_code)
        players = list(Player.objects.filter(room=room, is_spectator=False).order_by('id'))
        alice_row = next(p for p in players if p.user_id == alice.id)
        for b in [p for p in players if p.is_bot]:
            b.is_folded = True
            b.save(update_fields=["is_folded"])
        alice_row.bet_amount = 40
        alice_row.save(update_fields=["bet_amount"])

        alice_client.get(f"/api/rooms/{room_code}/reveal/")

        history = alice_client.get("/api/history/mine/").data
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]["room_code"], room_code)
        self.assertTrue(history[0]["won"])
        self.assertGreater(history[0]["payout"], 0)

    def test_accepting_friend_request_unlocks_social_butterfly_for_both(self):
        alice, alice_client = self._auth_client("ach_social_a")
        bob, bob_client = self._auth_client("ach_social_b")
        bob_code = bob_client.get("/api/friends/code/").data["code"]
        alice_client.post("/api/friends/add/", {"code": bob_code}, format="json")

        request_id = bob_client.get("/api/friends/requests/").data[0]["id"]
        bob_client.post(f"/api/friends/requests/respond/{request_id}/accept/")

        for user_client in (alice_client, bob_client):
            rows = user_client.get("/api/achievements/").data
            social = next(a for a in rows if a["slug"] == "social_butterfly")
            self.assertTrue(social["unlocked"])
