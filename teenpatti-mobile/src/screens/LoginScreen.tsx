import React, { useState } from "react";
import { ActivityIndicator, Alert, StyleSheet, Text, TouchableOpacity, View } from "react-native";

import { useAuth } from "../auth/AuthContext";
import { useAuth0Login } from "../auth/useAuth0Login";
import { theme } from "../theme";

export default function LoginScreen() {
  const { login, ready } = useAuth0Login();
  const { loginWithAuth0IdToken } = useAuth();
  const [busy, setBusy] = useState(false);

  const handleLogin = async () => {
    setBusy(true);
    try {
      const idToken = await login();
      if (idToken) {
        await loginWithAuth0IdToken(idToken);
      }
    } catch (err) {
      Alert.alert("Login failed", err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <View style={styles.container}>
      <Text style={styles.title}>🂡❤️ Teen Patti</Text>
      <Text style={styles.subtitle}>Log in to play</Text>
      <TouchableOpacity
        style={[styles.button, (!ready || busy) && styles.buttonDisabled]}
        onPress={handleLogin}
        disabled={!ready || busy}
      >
        {busy ? (
          <ActivityIndicator color={theme.text} />
        ) : (
          <Text style={styles.buttonText}>🔒 Log in with Auth0</Text>
        )}
      </TouchableOpacity>
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: theme.bg,
    alignItems: "center",
    justifyContent: "center",
    padding: 24,
    gap: 16,
  },
  title: { fontSize: 32, fontWeight: "800", color: theme.text },
  subtitle: { fontSize: 16, color: theme.textMuted, marginBottom: 16 },
  button: {
    backgroundColor: theme.accent,
    paddingVertical: 14,
    paddingHorizontal: 28,
    borderRadius: 16,
  },
  buttonDisabled: { opacity: 0.5 },
  buttonText: { color: theme.text, fontWeight: "700", fontSize: 16 },
});
