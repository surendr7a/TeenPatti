# Teen Patti — Multiplayer Card Game Platform

A full-stack Django implementation of Teen Patti (three-card poker), featuring
multiplayer rooms with unique join codes, a virtual-currency betting system,
AI bot opponents, and a JWT-secured REST API for a companion mobile client.

<!-- TODO: add a screenshot or GIF here — this is the first thing visitors see
![Gameplay](docs/screenshot.png) -->

## Features

- **Multiplayer rooms** — create a room and share its 8-character code, or join an existing one (up to 3 players)
- **Full hand evaluation** — Trail, Pure Sequence, Sequence, Flush, Pair, High Card, including the A-2-3 low straight
- **Virtual-currency betting** — per-player balances, minimum bet / all-in handling, winner takes the pot
- **AI bots** — bots bet proportionally to their hand strength and fill empty seats
- **Persistent game history** — every round's winner is recorded
- **Auth0 login** via social-auth, plus **JWT API** (`djangorestframework-simplejwt`) for the mobile client
- **Player profiles** — nicknames, avatars, and cosmetics via REST endpoints

## Tech stack

Django 5.2 · Django REST Framework · SimpleJWT · social-auth (Auth0) · SQLite (dev) · Tailwind CSS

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

## Running tests

```bash
python manage.py test
```

Tests cover the hand-evaluation engine (category ordering, pair tiebreaks,
A-2-3 straights) and the dealing logic (no duplicate cards, invalid player
counts).

## API endpoints (mobile client)

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/auth/login/` | Obtain JWT access + refresh tokens |
| GET | `/api/auth/me/` | Current user + active profile |
| GET/POST | `/api/profiles/` | List / create player profiles |
| POST | `/api/profiles/set-active/` | Switch active profile |
| POST | `/api/token/refresh/` | Refresh access token |

## Roadmap

- [ ] Real-time room updates with Django Channels (WebSockets)
- [ ] Full Teen Patti betting rounds: blind/seen, chaal, fold, show
- [ ] PostgreSQL + deployment (Render/Railway)
- [ ] React Native mobile client (Expo)
