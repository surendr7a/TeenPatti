import { apiFetch } from "./client";
import type { Achievement, DailyBonusResult, HandHistoryEntry, LeaderboardRow } from "./types";

export function getLeaderboard() {
  return apiFetch<LeaderboardRow[]>("/leaderboard/top/");
}

export function getAchievements() {
  return apiFetch<Achievement[]>("/achievements/");
}

export function claimDailyBonus() {
  return apiFetch<DailyBonusResult>("/daily-bonus/", { method: "POST" });
}

export function getHandHistory() {
  return apiFetch<HandHistoryEntry[]>("/history/mine/");
}
