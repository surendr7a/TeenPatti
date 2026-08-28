import * as SecureStore from "expo-secure-store";
import { Platform } from "react-native";

/** expo-secure-store has no web implementation. Native builds (the real
 * target) always use the Keychain/Keystore-backed SecureStore; `expo start
 * --web` (used only for local screen-flow verification, see README) falls
 * back to localStorage so the app doesn't crash in a browser tab. */
const isWeb = Platform.OS === "web";

export async function getItem(key: string): Promise<string | null> {
  if (isWeb) return window.localStorage.getItem(key);
  return SecureStore.getItemAsync(key);
}

export async function setItem(key: string, value: string): Promise<void> {
  if (isWeb) {
    window.localStorage.setItem(key, value);
    return;
  }
  await SecureStore.setItemAsync(key, value);
}

export async function deleteItem(key: string): Promise<void> {
  if (isWeb) {
    window.localStorage.removeItem(key);
    return;
  }
  await SecureStore.deleteItemAsync(key);
}
