import { apiFetch } from "./client";
import type { RevealState } from "./types";

export function getReveal(roomCode: string) {
  return apiFetch<RevealState>(`/rooms/${roomCode}/reveal/`);
}
