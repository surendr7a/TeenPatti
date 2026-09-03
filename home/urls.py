from django.urls import path
from . import views
from .api_auth_views import auth0_token_api
from .api_game_views import (
    add_bot_api,
    betting_state_api,
    chaal_api,
    create_room_api,
    fold_api,
    join_room_api,
    raise_api,
    reset_room_api,
    reveal_api,
    room_state_api,
    see_cards_api,
    show_api,
)
from .api_views import avatars_api, me_api, profiles_api, set_active_profile_api

urlpatterns = [
    # ---- Web / Game routes (keep these) ----
    path('', views.home, name='home'),
    path('lobby/', views.lobby, name='lobby'),
    path('start/<str:room_code>/', views.start_game, name='start_game'),
    path('room/<str:room_code>/', views.room, name='room'),
    path('reset/<str:room_code>/', views.reset_score, name='reset_score'),
    path('login/', views.auth_login, name='login'),
    path('callback/', views.auth_callback, name='callback'),
    path('logout/', views.auth_logout, name='logout'),
    path('dashboard/', views.dashboard, name='dashboard'),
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
    #path("profiles/me/", views.my_profile, name="my_profile"),


    # ---- Mobile API routes (React Native) ----
    path("auth/auth0-token/", auth0_token_api, name="auth0_token_api"),
    path("auth/me/", me_api),
    path("avatars/", avatars_api, name="avatars_api"),
    path("profiles/", profiles_api),
    path("profiles/set-active/", set_active_profile_api),

    # ---- Mobile game API (JSON, mirrors the web routes above) ----
    path("rooms/create/", create_room_api, name="api_create_room"),
    path("rooms/join/", join_room_api, name="api_join_room"),
    path("rooms/<str:room_code>/", room_state_api, name="api_room_state"),
    path("rooms/<str:room_code>/add-bot/", add_bot_api, name="api_add_bot"),
    path("rooms/<str:room_code>/reset/", reset_room_api, name="api_reset_room"),
    path("rooms/<str:room_code>/betting/", betting_state_api, name="api_betting_state"),
    path("rooms/<str:room_code>/see/", see_cards_api, name="api_see_cards"),
    path("rooms/<str:room_code>/chaal/", chaal_api, name="api_chaal"),
    path("rooms/<str:room_code>/raise/", raise_api, name="api_raise"),
    path("rooms/<str:room_code>/fold/", fold_api, name="api_fold"),
    path("rooms/<str:room_code>/show/", show_api, name="api_show"),
    path("rooms/<str:room_code>/reveal/", reveal_api, name="api_reveal"),
]
