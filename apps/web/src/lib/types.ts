export interface DomainToggles {
  m1_core: boolean;
  m2_progression: boolean;
  m2_items_gacha: boolean;
  m2_monetization: boolean;
  m2_liveops: boolean;
  m2_community: boolean;
  m3_lore: boolean;
  m4_qa: boolean;
}

export interface WorldConfig {
  user_count: number;
  daily_login_rate: number;
  quest_reward_gold: number;
  shop_price_gold: number;
  purchase_probability: number;
  game_version: string;
  gacha_pull_probability: number;
  iap_purchase_probability: number;
  base_refund_rate: number;
  domains: DomainToggles;
}

export interface WorldPublic {
  world_id: string;
  name: string;
  epoch_start_utc: string;
  next_day_index: number;
}

export interface WorldAdmin extends WorldPublic {
  seed: number;
  config: WorldConfig;
}

export interface DailyMetric {
  day_index: number;
  dau: number;
  sessions: number;
  currency_supply: number;
  currency_sink: number;
}

export interface GameEvent {
  seq: number;
  event_id: string;
  event_type: string;
  virtual_tick: number;
  user_id: string | null;
  game_version: string;
  payload: Record<string, unknown>;
}

export type IncidentType =
  | "activity_drop"
  | "reward_duplicate"
  | "farming"
  | "refund_spike"
  | "gacha_rate_mismatch"
  | "canon_conflict"
  | "timeline_error"
  | "missing_source"
  | "api_5xx"
  | "timeout"
  | "duplicate_request"
  | "regression_after_patch"
  | "flaky_test";

export interface IncidentItem {
  incident_id: string;
  world_id: string;
  type: IncidentType;
  start_day: number;
  end_day: number;
  params: Record<string, unknown>;
  cancelled: boolean;
  created_at: string;
}

export const DEFAULT_WORLD_CONFIG: WorldConfig = {
  user_count: 100,
  daily_login_rate: 0.6,
  quest_reward_gold: 100,
  shop_price_gold: 80,
  purchase_probability: 0.4,
  game_version: "1.0.0",
  gacha_pull_probability: 0.35,
  iap_purchase_probability: 0.12,
  base_refund_rate: 0.02,
  domains: {
    m1_core: true,
    m2_progression: true,
    m2_items_gacha: true,
    m2_monetization: true,
    m2_liveops: true,
    m2_community: true,
    m3_lore: true,
    m4_qa: true,
  },
};
