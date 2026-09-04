import { apiFetch } from "./client";
import type { Achievement, DailyBonusResult, LeaderboardRow } from "./types";

export function getLeaderboard() {
  return apiFetch<LeaderboardRow[]>("/leaderboard/top/");
}

export function getAchievements() {
  return apiFetch<Achievement[]>("/achievements/");
}

export function claimDailyBonus() {
  return apiFetch<DailyBonusResult>("/daily-bonus/", { method: "POST" });
}
