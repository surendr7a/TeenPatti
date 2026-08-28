# Teen Patti — Mobile (Expo)

React Native / Expo client for the same Django backend the web app
(`../`) uses — same rooms, same rules, same Auth0 accounts. Talks to the
JSON API in `home/api_*.py` (see the Django project's `home/urls.py` for
the full route list).

## One-time setup

### 1. Create a second Auth0 application (mobile)

The web app logs in via a server-side OAuth redirect (its own Auth0
"Regular Web Application"). This app logs in natively on-device via
`expo-auth-session`, which needs its **own** Auth0 application entry so
Auth0 can apply native-app settings (no client secret, PKCE, a
`teenpatti://` redirect URI instead of an https callback) — same tenant
(same `AUTH0_DOMAIN`) as the web app, so logging in from either client
lands on the same account.

In the Auth0 dashboard, in the **same tenant** as the web app:

1. Create a new Application → type **Native**.
2. Under **Allowed Callback URLs** / **Allowed Logout URLs**, add:
   `teenpatti://redirect`
   (Add the Expo Go proxy URL too if you're testing in Expo Go rather
   than a standalone/dev-client build: `https://auth.expo.io/@<your-expo-account>/teenpatti-mobile`.)
3. Copy the new application's **Client ID**.

Put that Client ID in **two** places:
- The backend's `../.env` → `AUTH0_MOBILE_CLIENT_ID=...`
- This app's `.env` (copy from `.env.example`) → `EXPO_PUBLIC_AUTH0_MOBILE_CLIENT_ID=...`

### 2. Point the app at your backend

Copy `.env.example` to `.env` and fill in:

- `EXPO_PUBLIC_AUTH0_DOMAIN` — same as the backend's `AUTH0_DOMAIN`.
- `EXPO_PUBLIC_API_BASE_URL` / `EXPO_PUBLIC_WS_BASE_URL` — see below,
  depends on how you're running things.

## Running

```bash
npm install
npx expo start
```

Then either:

- **Web preview** (`npx expo start --web`, or press `w`) — fastest way
  to sanity-check the screen flow from this machine. Point
  `EXPO_PUBLIC_API_BASE_URL`/`EXPO_PUBLIC_WS_BASE_URL` at
  `http://127.0.0.1:8000`/`ws://127.0.0.1:8000` (both servers on the
  same machine, no CORS issue beyond what's already configured — see
  `../.env`'s `CORS_ALLOWED_ORIGINS`). The Auth0 login popup still works
  here via `expo-auth-session`'s web flow.
- **Expo Go on a physical phone** (scan the QR code) — the phone is a
  separate device on your network, so `127.0.0.1` won't reach your Mac.
  Instead:
  1. Find your Mac's LAN IP: `ipconfig getifaddr en0`
  2. Set `EXPO_PUBLIC_API_BASE_URL=http://<that-ip>:8000/api` and
     `EXPO_PUBLIC_WS_BASE_URL=ws://<that-ip>:8000` in this app's `.env`.
  3. In the backend's `.env`, add that IP to `DJANGO_ALLOWED_HOSTS`.
  4. Run the backend with `manage.py runserver 0.0.0.0:8000` (not the
     default loopback-only bind) so it actually listens on that
     interface.
  5. Phone and Mac need to be on the same Wi-Fi network.
- **iOS Simulator** (`npx expo start`, press `i`) — same-machine as the
  Mac, so `127.0.0.1` works like the web preview.

## What's here

```
src/
  api/       fetch wrapper (JWT attach + refresh-on-401), one module per
             backend resource (auth, rooms, betting, reveal)
  auth/      AuthContext (session/token state) + useAuth0Login (the
             expo-auth-session PKCE flow against Auth0)
  ws/        useRoomSocket — connects to the same ws/room/<code>/ the web
             app uses; any message means "refetch", same as the web
             client's location.reload() on socket message
  screens/   Login, Lobby (create/join + avatar picker), Room (waiting
             room), BettingRound, FinalReveal
  navigation/RootNavigator — single stack, gated on auth state
```

No React Query / cache library — live updates come from an explicit
refetch triggered by the WebSocket ping, not from cache invalidation, so
a caching library would fight the model rather than help.
