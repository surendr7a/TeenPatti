import * as Haptics from "expo-haptics";
import { Platform } from "react-native";

/** expo-haptics has no real effect on web, but wrap every call anyway so a
 * haptics failure (unsupported device, permissions, etc.) never blocks the
 * actual game action it's attached to -- haptics are a nice-to-have. */
function safe(fn: () => Promise<void> | void) {
  if (Platform.OS === "web") return;
  try {
    fn();
  } catch {
    // ignore
  }
}

export function hapticChip() {
  safe(() => Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Light));
}

export function hapticFold() {
  safe(() => Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Medium));
}

export function hapticWin() {
  safe(() => Haptics.notificationAsync(Haptics.NotificationFeedbackType.Success));
}
