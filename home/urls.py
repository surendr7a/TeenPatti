from django.urls import path
from . import friends_views, views
from .api_auth_views import auth0_token_api
from .api_friends_views import (
    accept_invite_api,
    add_friend_api,
    friend_requests_api,
    friends_api,
    invite_to_room_api,
    invites_api,
    my_friend_code_api,
    respond_to_friend_request_api,
)
from .api_game_views import (
    add_bot_api,
    betting_state_api,
    chaal_api,
    create_room_api,
    fold_api,
    join_room_api,
    raise_api,
    react_api,
    reset_room_api,
    reveal_api,
    room_state_api,
    see_cards_api,
    show_api,
    spectate_api,
)
from .api_views import (
    achievements_api,
    avatars_api,
    daily_bonus_api,
    emotes_api,
    hand_history_api,
    leaderboard_api,
    me_api,
    profiles_api,
    register_device_token_api,
    set_active_profile_api,
    unregister_device_token_api,
)

urlpatterns = [
    # ---- Web / Game routes (keep these) ----
    path('', views.home, name='home'),
    path('lobby/', views.lobby, name='lobby'),
    path('start/<str:room_code>/', views.start_game, name='start_game'),
    path('spectate/<str:room_code>/', views.spectate, name='spectate'),
    path('room/<str:room_code>/', views.room, name='room'),
    path('reset/<str:room_code>/', views.reset_score, name='reset_score'),
    path('login/', views.auth_login, name='login'),
    path('callback/', views.auth_callback, name='callback'),
    path('logout/', views.auth_logout, name='logout'),
    path('dashboard/', views.dashboard, name='dashboard'),
    path('leaderboard/', views.leaderboard, name='leaderboard'),
    path('history/', views.hand_history, name='hand_history'),
    path('profile/', views.choose_avatar, name='choose_avatar'),
    path('add-bot/<str:room_code>/', views.add_bot, name='add_bot'),
    path('final_reveal/<str:room_code>/', views.final_reveal, name='final_reveal'),
    path('add-coins/', views.add_coins, name='add_coins'),

    # ---- Betting round: blind/seen, chaal, fold, show ----
    path('betting/<str:room_code>/', views.betting_round, name='betting_round'),
    path('betting/<str:room_code>/see/', views.see_cards, name='see_cards'),
    path('betting/<str:room_code>/chaal/', views.chaal, name='chaal'),
    path('betting/<str:room_code>/raise/', views.raise_bet, name='raise_bet'),
    path('betting/<str:room_code>/fold/', views.fold, name='fold'),
    path('betting/<str:room_code>/show/', views.show, name='show'),
    path('betting/<str:room_code>/react/', views.react, name='react'),
    #path("profiles/me/", views.my_profile, name="my_profile"),

    # ---- Friends + room invites ----
    path('friends/', friends_views.friends, name='friends'),
    path('friends/requests/<int:request_id>/<str:action>/',
         friends_views.respond_to_friend_request, name='respond_to_friend_request'),
    path('invite/<str:room_code>/', friends_views.invite_to_room, name='invite_to_room'),
    path('invites/<int:invite_id>/accept/', friends_views.accept_invite, name='accept_invite'),


    # ---- Mobile API routes (React Native) ----
    path("auth/auth0-token/", auth0_token_api, name="auth0_token_api"),
    path("auth/me/", me_api),
    path("avatars/", avatars_api, name="avatars_api"),
    path("emotes/", emotes_api, name="emotes_api"),
    path("profiles/", profiles_api),
    path("profiles/set-active/", set_active_profile_api),

    # ---- Progression (JSON) ----
    # leaderboard/ collides with the web view above (see the urls.py-is-
    # mounted-twice note further down) -- api_ prefix keeps it distinct.
    path("leaderboard/top/", leaderboard_api, name="api_leaderboard"),
    path("achievements/", achievements_api, name="api_achievements"),
    path("daily-bonus/", daily_bonus_api, name="api_daily_bonus"),
    path("history/mine/", hand_history_api, name="api_hand_history"),
    path("push/register/", register_device_token_api, name="api_register_push_token"),
    path("push/unregister/", unregister_device_token_api, name="api_unregister_push_token"),

    # ---- Friends + room invites (JSON) ----
    # NOTE: home/urls.py is mounted at both /api/ and / (see FinalProject/
    # urls.py), sharing this SAME urlpatterns list -- a web path and an API
    # path with the identical literal string would collide (whichever is
    # listed first always wins, regardless of which prefix was used to
    # reach it), so these three deliberately differ from their web
    # counterparts above (friends/, friends/requests/<id>/<action>/,
    # invites/<id>/accept/).
    path("friends/code/", my_friend_code_api, name="api_friend_code"),
    path("friends/add/", add_friend_api, name="api_add_friend"),
    path("friends/requests/", friend_requests_api, name="api_friend_requests"),
    path("friends/requests/respond/<int:request_id>/<str:action>/",
         respond_to_friend_request_api, name="api_respond_to_friend_request"),
    path("friends/mine/", friends_api, name="api_friends"),
    path("invites/", invites_api, name="api_invites"),
    path("invites/accept/<int:invite_id>/", accept_invite_api, name="api_accept_invite"),

    # ---- Mobile game API (JSON, mirrors the web routes above) ----
    path("rooms/create/", create_room_api, name="api_create_room"),
    path("rooms/join/", join_room_api, name="api_join_room"),
    path("rooms/spectate/", spectate_api, name="api_spectate"),
    path("rooms/<str:room_code>/", room_state_api, name="api_room_state"),
    path("rooms/<str:room_code>/add-bot/", add_bot_api, name="api_add_bot"),
    path("rooms/<str:room_code>/reset/", reset_room_api, name="api_reset_room"),
    path("rooms/<str:room_code>/betting/", betting_state_api, name="api_betting_state"),
    path("rooms/<str:room_code>/see/", see_cards_api, name="api_see_cards"),
    path("rooms/<str:room_code>/chaal/", chaal_api, name="api_chaal"),
    path("rooms/<str:room_code>/raise/", raise_api, name="api_raise"),
    path("rooms/<str:room_code>/react/", react_api, name="api_react"),
    path("rooms/<str:room_code>/fold/", fold_api, name="api_fold"),
    path("rooms/<str:room_code>/show/", show_api, name="api_show"),
    path("rooms/<str:room_code>/reveal/", reveal_api, name="api_reveal"),
    path("rooms/<str:room_code>/invite/", invite_to_room_api, name="api_invite_to_room"),
]
