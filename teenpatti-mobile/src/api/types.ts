// Mirrors home/serializers.py (PlayerSerializer, UserMeSerializer,
// PlayerProfileSerializer) and the response shapes built in
// home/api_game_views.py on the Django backend.

export type Avatar = {
  id: string;
  emoji: string;
  color: string;
};

export type Emote = {
  id: string;
  emoji: string;
};

export type PlayerProfile = {
  id: number;
  nickname: string;
  avatar_model_id: string;
  cosmetics: Record<string, unknown>;
  is_active: boolean;
  created_at: string;
  updated_at: string;
};

export type Me = {
  id: number;
  username: string;
  active_profile: PlayerProfile | null;
};

export type Player = {
  id: number;
  is_bot: boolean;
  balance: number;
  bet_amount: number;
  has_seen: boolean;
  is_folded: boolean;
  is_all_in: boolean;
  is_spectator: boolean;
  display_name: string;
  avatar_emoji: string;
  avatar_color: string;
  card_count: number;
  // null while hidden — see the card-visibility rule in PlayerSerializer.
  card: string[] | null;
};

export type Phase = "waiting" | "betting" | "reveal";

export type Friend = {
  user_id: number;
  nickname: string;
  avatar_emoji: string;
  avatar_color: string;
};

export type FriendRequestItem = Friend & { id: number };

export type Invite = Friend & { id: number; room_code: string };

export type LeaderboardRow = {
  user_id: number;
  nickname: string;
  avatar_emoji: string;
  avatar_color: string;
  total_score: number;
  hands_played: number;
  hands_won: number;
};

export type Achievement = {
  slug: string;
  name: string;
  description: string;
  icon: string;
  unlocked: boolean;
  unlocked_at: string | null;
};

export type DailyBonusResult = {
  bonus: number;
  streak_count: number;
  already_claimed: boolean;
  balance: number | null;
};

export type HandHistoryEntry = {
  room_code: string;
  played_at: string;
  payout: number;
  won: boolean;
};

export type RoomState = {
  room_code: string;
  phase: Phase;
  current_player_id: number | null;
  waiting_for_more_players: boolean;
  player_count: number;
  boot_amount: number;
  players: Player[];
  invitable_friends: Friend[];
};

export type BettingWaitingForReveal = {
  phase: "reveal";
  room_code: string;
};

export type BettingState = {
  phase: "betting";
  room_code: string;
  current_stake: number;
  is_spectator: boolean;
  is_my_turn: boolean;
  my_required: number;
  can_show: boolean;
  min_raise_to: number;
  can_raise: boolean;
  pot: number;
  // null when the viewer is spectating -- they have no seat of their own.
  current_player: Player | null;
  turn_player: Player | null;
  opponents: Player[];
};

export type BettingResponse = BettingState | BettingWaitingForReveal;

export type Payout = { player_id: number; amount: number };

export type RevealState = {
  room_code: string;
  phase: "reveal";
  winner: Player;
  payouts: Payout[];
  players: Player[];
  folded_ids: number[];
  current_player_id: number | null;
  evaluated: { player_id: number; rank: number; score: number }[];
};
