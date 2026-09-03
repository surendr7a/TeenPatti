import { apiFetch } from "./client";
import type { BettingResponse } from "./types";

export function getBettingState(roomCode: string) {
  return apiFetch<BettingResponse>(`/rooms/${roomCode}/betting/`);
}

export function seeCards(roomCode: string) {
  return apiFetch<BettingResponse>(`/rooms/${roomCode}/see/`, { method: "POST" });
}

export function chaal(roomCode: string) {
  return apiFetch<BettingResponse>(`/rooms/${roomCode}/chaal/`, { method: "POST" });
}

export function raiseBet(roomCode: string, newStake: number) {
  return apiFetch<BettingResponse>(`/rooms/${roomCode}/raise/`, {
    method: "POST",
    body: { new_stake: newStake },
  });
}

export function fold(roomCode: string) {
  return apiFetch<BettingResponse>(`/rooms/${roomCode}/fold/`, { method: "POST" });
}

export function show(roomCode: string) {
  return apiFetch<BettingResponse>(`/rooms/${roomCode}/show/`, { method: "POST" });
}
