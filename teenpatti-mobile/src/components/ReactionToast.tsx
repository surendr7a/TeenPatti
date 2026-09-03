import React, { useEffect, useRef } from "react";
import { Animated, StyleSheet, Text } from "react-native";

import { theme } from "../theme";

export type ReactionToastData = { name: string; emoji: string; key: number };

/** A brief floating "name + emoji" toast, shown when a reaction comes in
 * over the room WebSocket. Simpler than the web version's per-seat
 * floating emoji (which needs DOM layout measurement) but the same idea:
 * ephemeral, no navigation/refetch triggered. */
export default function ReactionToast({ data }: { data: ReactionToastData | null }) {
  const opacity = useRef(new Animated.Value(0)).current;
  const translateY = useRef(new Animated.Value(0)).current;

  useEffect(() => {
    if (!data) return;
    opacity.setValue(0);
    translateY.setValue(0);
    Animated.sequence([
      Animated.timing(opacity, { toValue: 1, duration: 150, useNativeDriver: true }),
      Animated.delay(1000),
      Animated.parallel([
        Animated.timing(opacity, { toValue: 0, duration: 400, useNativeDriver: true }),
        Animated.timing(translateY, { toValue: -20, duration: 400, useNativeDriver: true }),
      ]),
    ]).start();
  }, [data?.key]);

  if (!data) return null;

  return (
    <Animated.View
      pointerEvents="none"
      style={[styles.container, { opacity, transform: [{ translateY }] }]}
    >
      <Text style={styles.text}>
        {data.emoji} {data.name}
      </Text>
    </Animated.View>
  );
}

const styles = StyleSheet.create({
  container: {
    position: "absolute",
    top: 8,
    alignSelf: "center",
    backgroundColor: theme.card,
    borderWidth: 1,
    borderColor: theme.cardBorder,
    borderRadius: 999,
    paddingHorizontal: 14,
    paddingVertical: 6,
    zIndex: 50,
  },
  text: { color: theme.text, fontWeight: "700" },
});
