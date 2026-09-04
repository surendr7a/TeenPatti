import type { NativeStackScreenProps } from "@react-navigation/native-stack";
import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  FlatList,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from "react-native";

import { chaal, fold, getBettingState, listEmotes, raiseBet, seeCards, sendReaction, show } from "../api/betting";
import type { BettingResponse, BettingState, Emote, Player } from "../api/types";
import ConnectionBanner from "../components/ConnectionBanner";
import EmotePicker from "../components/EmotePicker";
import ReactionToast, { ReactionToastData } from "../components/ReactionToast";
import { hapticChip, hapticFold } from "../haptics";
import type { RootStackParamList } from "../navigation/types";
import { theme } from "../theme";
import { useRoomSocket, RoomSocketEvent } from "../ws/useRoomSocket";

type Props = NativeStackScreenProps<RootStackParamList, "BettingRound">;

function CardRow({ player, big }: { player: Player; big?: boolean }) {
  const size = big ? 56 : 40;
  if (player.card) {
    return (
      <View style={{ flexDirection: "row", gap: 4 }}>
        {player.card.map((c, i) => (
          <View key={i} style={[styles.card, { width: size * 0.7, height: size }]}>
            <Text style={{ fontSize: big ? 16 : 12, fontWeight: "700" }}>{c}</Text>
          </View>
        ))}
      </View>
    );
  }
  return (
    <View style={{ flexDirection: "row", gap: 4 }}>
      {Array.from({ length: player.card_count }).map((_, i) => (
        <View key={i} style={[styles.cardBack, { width: size * 0.7, height: size }]} />
      ))}
    </View>
  );
}

export default function BettingRoundScreen({ route, navigation }: Props) {
  const { roomCode } = route.params;
  const [state, setState] = useState<BettingState | null>(null);
  const [busy, setBusy] = useState(false);
  const [emotes, setEmotes] = useState<Emote[]>([]);
  const [reaction, setReaction] = useState<ReactionToastData | null>(null);
  const stateRef = useRef<BettingState | null>(null);
  stateRef.current = state;

  useEffect(() => {
    listEmotes().then(setEmotes).catch(() => {});
  }, []);

  const applyResponse = useCallback(
    (data: BettingResponse) => {
      if (data.phase === "reveal") {
        navigation.replace("FinalReveal", { roomCode });
      } else {
        setState(data);
      }
    },
    [navigation, roomCode],
  );

  const refetch = useCallback(async () => {
    applyResponse(await getBettingState(roomCode));
  }, [roomCode, applyResponse]);

  useEffect(() => {
    refetch();
  }, [refetch]);

  const handleSocketEvent = useCallback((payload: RoomSocketEvent) => {
    if (payload.event === "reaction") {
      const s = stateRef.current;
      const allPlayers = s ? [...(s.current_player ? [s.current_player] : []), ...s.opponents] : [];
      const player = allPlayers.find((p) => p.id === payload.player_id);
      const emote = emotes.find((e) => e.id === payload.emote_id);
      setReaction({
        name: player?.display_name ?? "?",
        emoji: emote?.emoji ?? "",
        key: Date.now(),
      });
      return;
    }
    refetch();
  }, [refetch, emotes]);

  const connectionStatus = useRoomSocket(roomCode, handleSocketEvent);

  const act = async (action: (code: string) => Promise<BettingResponse>) => {
    setBusy(true);
    try {
      applyResponse(await action(roomCode));
    } catch (err) {
      Alert.alert("Action failed", err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  const [raiseInput, setRaiseInput] = useState("");
  useEffect(() => {
    if (state?.phase === "betting") setRaiseInput(String(state.min_raise_to));
  }, [state?.phase === "betting" ? state.min_raise_to : null]);

  const handleRaise = async () => {
    const newStake = parseInt(raiseInput, 10);
    if (!Number.isFinite(newStake)) return;
    setBusy(true);
    try {
      applyResponse(await raiseBet(roomCode, newStake));
    } catch (err) {
      Alert.alert("Raise failed", err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  if (!state) {
    return (
      <View style={styles.center}>
        <ActivityIndicator color={theme.text} />
      </View>
    );
  }

  const me = state.current_player;

  return (
    <View style={styles.container}>
      <ReactionToast data={reaction} />
      <ConnectionBanner status={connectionStatus} />
      <Text style={styles.title}>Betting Round</Text>
      <Text style={styles.subtitle}>
        {state.is_my_turn ? "Your turn" : `Waiting on ${state.turn_player?.display_name ?? "a bot"}…`}
        {"  ·  "}Stake {state.current_stake}
      </Text>

      <FlatList
        data={state.opponents}
        horizontal
        keyExtractor={(p) => String(p.id)}
        contentContainerStyle={{ gap: 12, paddingVertical: 16 }}
        renderItem={({ item }) => (
          <View
            style={[
              styles.opponentCard,
              { borderColor: item.avatar_color },
              item.id === state.turn_player?.id && !item.is_folded && styles.turnHighlight,
            ]}
          >
            <Text style={{ fontSize: 22 }}>{item.avatar_emoji}</Text>
            <Text style={styles.playerName}>{item.display_name}</Text>
            <Text style={styles.playerBalance}>💰 {item.balance}</Text>
            <CardRow player={item} />
            <Text style={styles.badge}>
              {item.is_folded ? "Folded" : item.is_all_in ? "All-in" : item.has_seen ? "Seen" : "Blind"}
              {"  ·  Bet "}{item.bet_amount}
            </Text>
          </View>
        )}
      />

      <View style={styles.potBox}>
        <Text style={styles.potLabel}>POT</Text>
        <Text style={styles.potValue}>{state.pot}</Text>
      </View>

      {me && (
        <View style={styles.mySeat}>
          <Text style={styles.playerName}>{me.display_name} (You) · 💰 {me.balance}</Text>
          <CardRow player={me} big />
        </View>
      )}

      <EmotePicker emotes={emotes} onSend={(emoteId) => sendReaction(roomCode, emoteId)} />

      <View style={styles.actions}>
        {!me ? (
          <Text style={styles.waitingText}>👁 You're spectating.</Text>
        ) : me.is_folded ? (
          <Text style={styles.waitingText}>You folded. Waiting for the round to end…</Text>
        ) : me.is_all_in ? (
          <Text style={[styles.waitingText, { color: "#c084fc" }]}>
            You're all-in. Waiting for the round to end…
          </Text>
        ) : (
          <>
            {!me.has_seen && (
              <TouchableOpacity style={styles.buttonSee} onPress={() => act(seeCards)} disabled={busy}>
                <Text style={styles.buttonText}>👁️ See Cards</Text>
              </TouchableOpacity>
            )}
            {state.is_my_turn ? (
              <>
                <Text style={styles.hintText}>
                  {me.has_seen
                    ? `Chaal calls the current stake for ${state.my_required}.`
                    : `Playing blind. Chaal calls the current stake for ${state.my_required} — seeing your cards doubles the cost.`}
                  {state.can_raise ? " Want to bet more? Use Raise below instead of Chaal." : ""}
                </Text>
                <View style={styles.actionRow}>
                  <TouchableOpacity
                    style={styles.buttonChaal}
                    onPress={() => { hapticChip(); act(chaal); }}
                    disabled={busy}
                  >
                    <Text style={styles.buttonText}>✅ Chaal (call {state.my_required})</Text>
                  </TouchableOpacity>
                  <TouchableOpacity
                    style={styles.buttonFold}
                    onPress={() => { hapticFold(); act(fold); }}
                    disabled={busy}
                  >
                    <Text style={styles.buttonText}>🚫 Pack</Text>
                  </TouchableOpacity>
                  {state.can_show && (
                    <TouchableOpacity
                      style={styles.buttonShow}
                      onPress={() => { hapticChip(); act(show); }}
                      disabled={busy}
                    >
                      <Text style={styles.buttonText}>👀 Show</Text>
                    </TouchableOpacity>
                  )}
                </View>
                {state.can_raise && (
                  <View style={styles.actionRow}>
                    <TextInput
                      style={styles.raiseInput}
                      keyboardType="number-pad"
                      value={raiseInput}
                      onChangeText={setRaiseInput}
                    />
                    <TouchableOpacity
                      style={styles.buttonRaise}
                      onPress={() => { hapticChip(); handleRaise(); }}
                      disabled={busy}
                    >
                      <Text style={styles.buttonText}>💰 Raise</Text>
                    </TouchableOpacity>
                  </View>
                )}
              </>
            ) : (
              <Text style={styles.waitingText}>Waiting for your turn…</Text>
            )}
          </>
        )}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: theme.bg, padding: 20 },
  center: { flex: 1, backgroundColor: theme.bg, alignItems: "center", justifyContent: "center" },
  title: { fontSize: 22, fontWeight: "800", color: theme.text, textAlign: "center", marginTop: 8 },
  subtitle: { color: theme.textMuted, textAlign: "center", marginTop: 4 },
  opponentCard: {
    backgroundColor: theme.card,
    borderWidth: 2,
    borderRadius: 16,
    padding: 12,
    alignItems: "center",
    gap: 4,
    width: 140,
  },
  turnHighlight: { shadowColor: theme.amber, shadowOpacity: 0.8, shadowRadius: 8, elevation: 4 },
  playerName: { color: theme.text, fontWeight: "700", fontSize: 13 },
  playerBalance: { color: theme.amber, fontSize: 12 },
  badge: { color: theme.textMuted, fontSize: 11, marginTop: 2 },
  potBox: { alignItems: "center", marginVertical: 8 },
  potLabel: { color: theme.textMuted, fontSize: 11, letterSpacing: 1 },
  potValue: { color: theme.amber, fontSize: 26, fontWeight: "800" },
  mySeat: { alignItems: "center", gap: 8, marginTop: 8 },
  card: {
    backgroundColor: "#fff",
    borderRadius: 6,
    alignItems: "center",
    justifyContent: "center",
  },
  cardBack: {
    backgroundColor: "#334155",
    borderRadius: 6,
    borderWidth: 1,
    borderColor: "#475569",
  },
  actions: { marginTop: 20, alignItems: "center", gap: 12 },
  actionRow: { flexDirection: "row", gap: 10, flexWrap: "wrap", justifyContent: "center" },
  waitingText: { color: theme.textMuted },
  hintText: { color: theme.textMuted, fontSize: 12, textAlign: "center", marginBottom: 4 },
  buttonSee: { backgroundColor: "#0ea5e9", paddingVertical: 12, paddingHorizontal: 20, borderRadius: 14 },
  buttonChaal: { backgroundColor: theme.green, paddingVertical: 12, paddingHorizontal: 18, borderRadius: 14 },
  buttonFold: { backgroundColor: theme.red, paddingVertical: 12, paddingHorizontal: 18, borderRadius: 14 },
  buttonShow: { backgroundColor: theme.amber, paddingVertical: 12, paddingHorizontal: 18, borderRadius: 14 },
  buttonRaise: { backgroundColor: "#a855f7", paddingVertical: 12, paddingHorizontal: 18, borderRadius: 14 },
  raiseInput: {
    backgroundColor: theme.card,
    borderWidth: 1,
    borderColor: theme.cardBorder,
    borderRadius: 12,
    paddingHorizontal: 14,
    paddingVertical: 10,
    color: theme.text,
    width: 90,
    textAlign: "center",
  },
  buttonText: { color: "#fff", fontWeight: "700" },
});
