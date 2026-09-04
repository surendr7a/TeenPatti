import type { NativeStackScreenProps } from "@react-navigation/native-stack";
import React, { useCallback, useEffect, useState } from "react";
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

import { createProfile, listAvatars, setActiveProfile } from "../api/auth";
import { acceptInvite, listInvites } from "../api/friends";
import { claimDailyBonus } from "../api/progression";
import { createRoom, joinRoom, spectateRoom } from "../api/rooms";
import type { Avatar, Invite } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import type { RootStackParamList } from "../navigation/types";
import { theme } from "../theme";

type Props = NativeStackScreenProps<RootStackParamList, "Lobby">;

export default function LobbyScreen({ navigation }: Props) {
  const { user, logout, refreshMe } = useAuth();
  const [avatars, setAvatars] = useState<Avatar[]>([]);
  const [nickname, setNickname] = useState("");
  const [selectedAvatar, setSelectedAvatar] = useState<string | null>(null);
  const [joinCode, setJoinCode] = useState("");
  const [spectateCode, setSpectateCode] = useState("");
  const [bootAmount, setBootAmount] = useState("20");
  const [busy, setBusy] = useState(false);
  const [invites, setInvites] = useState<Invite[]>([]);

  useEffect(() => {
    listAvatars().then(setAvatars).catch(() => {});
  }, []);

  useEffect(() => {
    if (!user?.active_profile) return;
    listInvites().then(setInvites).catch(() => {});
  }, [user?.active_profile]);

  const savingProfile = !user?.active_profile;

  const handleAcceptInvite = useCallback(
    async (invite: Invite) => {
      setBusy(true);
      try {
        const { room_code } = await acceptInvite(invite.id);
        navigation.navigate("Room", { roomCode: room_code });
      } catch (err) {
        Alert.alert("Couldn't join room", err instanceof Error ? err.message : String(err));
      } finally {
        setBusy(false);
      }
    },
    [navigation],
  );

  const handleSaveProfile = useCallback(async () => {
    if (!nickname.trim() || !selectedAvatar) return;
    setBusy(true);
    try {
      const profile = await createProfile(nickname.trim(), selectedAvatar);
      await setActiveProfile(profile.id);
      await refreshMe();
    } catch (err) {
      Alert.alert("Couldn't save profile", err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }, [nickname, selectedAvatar, refreshMe]);

  const handleCreate = useCallback(async () => {
    const parsed = parseInt(bootAmount, 10);
    setBusy(true);
    try {
      const room = await createRoom(Number.isFinite(parsed) ? parsed : undefined);
      navigation.navigate("Room", { roomCode: room.room_code });
    } catch (err) {
      Alert.alert("Couldn't create room", err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }, [navigation, bootAmount]);

  const handleJoin = useCallback(async () => {
    if (!joinCode.trim()) return;
    setBusy(true);
    try {
      const room = await joinRoom(joinCode.trim());
      navigation.navigate("Room", { roomCode: room.room_code });
    } catch (err) {
      Alert.alert("Couldn't join room", err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }, [joinCode, navigation]);

  const handleSpectate = useCallback(async () => {
    if (!spectateCode.trim()) return;
    setBusy(true);
    try {
      const room = await spectateRoom(spectateCode.trim());
      navigation.navigate("Room", { roomCode: room.room_code });
    } catch (err) {
      Alert.alert("Couldn't spectate room", err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }, [spectateCode, navigation]);

  const handleClaimDailyBonus = useCallback(async () => {
    setBusy(true);
    try {
      const result = await claimDailyBonus();
      if (result.already_claimed) {
        Alert.alert("Already claimed", "Come back tomorrow for your next bonus.");
      } else {
        Alert.alert(
          "Daily bonus claimed!",
          `+${result.bonus} coins · 🔥 ${result.streak_count} day streak`,
        );
      }
    } catch (err) {
      Alert.alert("Couldn't claim bonus", err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }, []);

  if (savingProfile) {
    return (
      <View style={styles.container}>
        <Text style={styles.title}>Pick your player</Text>
        <TextInput
          style={styles.input}
          placeholder="Nickname"
          placeholderTextColor={theme.textMuted}
          value={nickname}
          onChangeText={setNickname}
          maxLength={30}
        />
        <FlatList
          data={avatars}
          horizontal
          keyExtractor={(a) => a.id}
          showsHorizontalScrollIndicator={false}
          contentContainerStyle={{ gap: 10, paddingVertical: 12 }}
          renderItem={({ item }) => (
            <TouchableOpacity
              onPress={() => setSelectedAvatar(item.id)}
              style={[
                styles.avatarChoice,
                { borderColor: item.color },
                selectedAvatar === item.id && { backgroundColor: item.color + "33" },
              ]}
            >
              <Text style={{ fontSize: 28 }}>{item.emoji}</Text>
            </TouchableOpacity>
          )}
        />
        <TouchableOpacity
          style={[styles.button, (busy || !nickname.trim() || !selectedAvatar) && styles.buttonDisabled]}
          disabled={busy || !nickname.trim() || !selectedAvatar}
          onPress={handleSaveProfile}
        >
          {busy ? <ActivityIndicator color={theme.text} /> : <Text style={styles.buttonText}>Continue</Text>}
        </TouchableOpacity>
      </View>
    );
  }

  return (
    <View style={styles.container}>
      <Text style={styles.title}>
        {user?.active_profile?.nickname ? `Welcome, ${user.active_profile.nickname}` : "Lobby"}
      </Text>

      <View style={{ flexDirection: "row", justifyContent: "center", gap: 20 }}>
        <TouchableOpacity onPress={() => navigation.navigate("Friends")}>
          <Text style={{ color: theme.textMuted }}>👥 Friends</Text>
        </TouchableOpacity>
        <TouchableOpacity onPress={() => navigation.navigate("Leaderboard")}>
          <Text style={{ color: theme.textMuted }}>🏆 Leaderboard</Text>
        </TouchableOpacity>
        <TouchableOpacity onPress={() => navigation.navigate("HandHistory")}>
          <Text style={{ color: theme.textMuted }}>📜 History</Text>
        </TouchableOpacity>
      </View>

      <TouchableOpacity style={styles.buttonSuccess} onPress={handleClaimDailyBonus} disabled={busy}>
        <Text style={styles.buttonText}>🎁 Claim Daily Bonus</Text>
      </TouchableOpacity>

      {invites.length > 0 && (
        <View style={{ gap: 8 }}>
          <Text style={{ color: theme.text, fontWeight: "700" }}>Invites</Text>
          {invites.map((inv) => (
            <View key={inv.id} style={styles.joinRow}>
              <Text style={{ color: theme.textMuted, flex: 1 }}>
                {inv.avatar_emoji} {inv.nickname} invited you to {inv.room_code}
              </Text>
              <TouchableOpacity
                style={styles.buttonSecondary}
                onPress={() => handleAcceptInvite(inv)}
                disabled={busy}
              >
                <Text style={styles.buttonText}>Join</Text>
              </TouchableOpacity>
            </View>
          ))}
        </View>
      )}

      <View style={styles.joinRow}>
        <Text style={{ color: theme.textMuted }}>Starting stake</Text>
        <TextInput
          style={[styles.input, { width: 80 }]}
          keyboardType="number-pad"
          value={bootAmount}
          onChangeText={setBootAmount}
        />
      </View>
      <TouchableOpacity style={styles.button} onPress={handleCreate} disabled={busy}>
        <Text style={styles.buttonText}>➕ Create Room</Text>
      </TouchableOpacity>

      <View style={styles.joinRow}>
        <TextInput
          style={[styles.input, { flex: 1 }]}
          placeholder="Room code"
          placeholderTextColor={theme.textMuted}
          value={joinCode}
          onChangeText={setJoinCode}
          autoCapitalize="none"
        />
        <TouchableOpacity style={styles.buttonSecondary} onPress={handleJoin} disabled={busy}>
          <Text style={styles.buttonText}>Join</Text>
        </TouchableOpacity>
      </View>

      <View style={styles.joinRow}>
        <TextInput
          style={[styles.input, { flex: 1 }]}
          placeholder="Room code"
          placeholderTextColor={theme.textMuted}
          value={spectateCode}
          onChangeText={setSpectateCode}
          autoCapitalize="none"
        />
        <TouchableOpacity style={styles.buttonSecondary} onPress={handleSpectate} disabled={busy}>
          <Text style={styles.buttonText}>👁 Spectate</Text>
        </TouchableOpacity>
      </View>

      <TouchableOpacity onPress={logout} style={{ marginTop: 24 }}>
        <Text style={{ color: theme.textMuted }}>Log out</Text>
      </TouchableOpacity>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: theme.bg, padding: 24, justifyContent: "center", gap: 16 },
  title: { fontSize: 24, fontWeight: "800", color: theme.text, textAlign: "center", marginBottom: 8 },
  input: {
    backgroundColor: theme.card,
    borderWidth: 1,
    borderColor: theme.cardBorder,
    borderRadius: 12,
    paddingHorizontal: 16,
    paddingVertical: 12,
    color: theme.text,
  },
  avatarChoice: {
    width: 56,
    height: 56,
    borderRadius: 28,
    borderWidth: 2,
    alignItems: "center",
    justifyContent: "center",
  },
  button: {
    backgroundColor: theme.accent,
    paddingVertical: 14,
    borderRadius: 16,
    alignItems: "center",
  },
  buttonSecondary: {
    backgroundColor: theme.card,
    borderWidth: 1,
    borderColor: theme.cardBorder,
    paddingVertical: 12,
    paddingHorizontal: 18,
    borderRadius: 12,
    justifyContent: "center",
  },
  buttonSuccess: {
    backgroundColor: theme.green,
    paddingVertical: 12,
    borderRadius: 14,
    alignItems: "center",
  },
  buttonDisabled: { opacity: 0.5 },
  buttonText: { color: theme.text, fontWeight: "700", fontSize: 16 },
  joinRow: { flexDirection: "row", gap: 10 },
});
