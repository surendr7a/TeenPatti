export type RootStackParamList = {
  Login: undefined;
  Lobby: undefined;
  Friends: undefined;
  Leaderboard: undefined;
  HandHistory: undefined;
  Room: { roomCode: string };
  BettingRound: { roomCode: string };
  FinalReveal: { roomCode: string };
};
