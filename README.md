# Teen Patti — Multiplayer Card Game Platform

A full-stack Django implementation of Teen Patti (three-card poker): real-time
multiplayer rooms over WebSockets, full blind/seen betting rounds with raises
and side pots, AI bots, a social layer (friends, invites, spectators,
leaderboard, achievements), and a companion React Native mobile app backed by
a JWT-secured REST API — all sharing one game engine.

<p align="center">
  <img src="docs/screenshots/table.jpg" alt="A three-player betting round: the table, the pot, your cards and the bet buttons" width="720">
</p>

<details>
<summary><b>Leaderboard and achievements</b></summary>
<p align="center">
  <img src="docs/screenshots/leaderboard.png" alt="Leaderboard with hands won, and unlocked achievements" width="720">
</p>
</details>

<sub>Screenshots use sample players.</sub>

[![Tests](https://img.shields.io/badge/tests-91%20passing-brightgreen)](#running-tests)
[![Python](https://img.shields.io/badge/python-3.11-blue)](#tech-stack)
[![Django](https://img.shields.io/badge/django-5.2-092E20)](#tech-stack)

## Features

**Core gameplay**
- **Real-time multiplayer rooms** — create a room and share its 8-character code, or join an existing one (up to 3 players), all state pushed live over WebSockets (Django Channels)
- **Full betting rounds** — blind/seen, chaal, raise, fold, show, with proper minimum-bet and all-in handling
- **Multi-way side pots** — correct settlement when players go all-in for different amounts
- **Full hand evaluation** — Trail, Pure Sequence, Sequence, Flush, Pair, High Card, including the A-2-3 low straight
- **AI bots** — bet proportionally to their hand strength and fill empty seats
- **Spectator mode** — join a full room as a spectator with a read-only view
- **Configurable stakes** — per-room boot/minimum-bet amount

**Social & progression**
- **Emoji reactions** — ephemeral, relayed live over the room WebSocket
- **Friends & invites** — shareable friend codes, in-app pending room invites
- **Leaderboard** — hands played/won, aggregated across every room a player has sat in
- **Daily bonus** — escalating streak-based coin rewards
- **Achievements** — unlocked at gameplay milestones (first win, host, high roller, social butterfly, ...)
- **Hand history** — every round's participants and payouts recorded

**Platform**
- **Auth0 login** via social-auth (web + native mobile), plus **JWT API** (`djangorestframework-simplejwt`) for the mobile client
- **Player profiles** — nicknames, avatars, and cosmetics via REST endpoints
- **Push notifications** — Expo push backend, notifies players when it's their turn
- **React Native mobile app** (Expo) — full parity with the web flow: login, lobby, room, betting, reveal, friends, reconnect banner, haptics

## Tech stack

Django 5.2 · Django Channels (WebSockets, Daphne) · Django REST Framework · SimpleJWT · social-auth (Auth0) · SQLite (dev) · Tailwind CSS · React Native / Expo

## Getting started

```bash
git clone https://github.com/surendr7a/TeenPatti.git
cd TeenPatti
python -m venv venv && source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                               # then fill in your values
python manage.py migrate
python manage.py runserver
```

Generate a secret key for `.env`:

```bash
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

The mobile client lives in [`teenpatti-mobile/`](teenpatti-mobile) (Expo/React Native) and talks to the same backend via the REST + JWT API below.

## Running tests

```bash
python manage.py test
```

91 tests covering the hand-evaluation engine (category ordering, pair
tiebreaks, A-2-3 straights), dealing logic, betting rounds, side-pot
settlement (including repeated-reveal stability), friends/invites, and
achievements/leaderboard logic.

## API endpoints (mobile client)

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/auth/login/` | Obtain JWT access + refresh tokens |
| GET | `/api/auth/me/` | Current user + active profile |
| GET/POST | `/api/profiles/` | List / create player profiles |
| POST | `/api/profiles/set-active/` | Switch active profile |
| POST | `/api/token/refresh/` | Refresh access token |
| POST | `/api/rooms/create/`, `/api/rooms/join/` | Create or join a game room |
| GET | `/api/rooms/<code>/`, `/api/rooms/<code>/betting/` | Room / betting state |
| POST | `/api/rooms/<code>/{see,chaal,raise,fold,show}/` | Betting actions |
| GET/POST | `/api/friends/mine/`, `/api/friends/add/`, `/api/invites/` | Friends & room invites |
| GET | `/api/leaderboard/top/`, `/api/achievements/`, `/api/history/mine/` | Rankings, achievements, hand history |

## Architecture notes

- One game engine (`home/game_logic.py`, `home/views.py`) drives both the
  server-rendered web UI and the JSON API (`home/api_game_views.py`) that the
  mobile app consumes — the two stay in lockstep by design.
- Live updates (turns, reactions, reconnects) go out over a per-room
  WebSocket group (`home/consumers.py`, `home/routing.py`); both web and
  mobile clients auto-retry a dropped connection.
- Settlement is idempotent: payouts are computed once per hand and a
  repeated fetch of the reveal page/endpoint returns the same result rather
  than recomputing from already-reset state.

## Roadmap

- [ ] PostgreSQL + production deployment (Render/Railway)
- [ ] In-app push notifications wired up on the mobile client (needs an Expo dev build)
- [ ] Tournament / multi-table mode
