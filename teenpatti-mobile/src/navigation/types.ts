export type RootStackParamList = {
  Login: undefined;
  Lobby: undefined;
  Room: { roomCode: string };
  BettingRound: { roomCode: string };
  FinalReveal: { roomCode: string };
};
