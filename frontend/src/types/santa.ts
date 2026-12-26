export type SantaEventStatus = 'pending' | 'drawn' | 'complete' | 'ended';
export type SantaParticipantStatus = 'in' | 'opted_out' | 'removed';
export type SantaAssignmentState = 'none' | 'hidden' | 'locked';

export interface SantaAbout {
  likes?: string | null;
  dislikes?: string | null;
  notes?: string | null;
}

export interface SantaEventInfo {
  id: number;
  name: string;
  status: SantaEventStatus;
  budget: number | null;
  currency: string | null;
  draw_date: string | null;
  description: string | null;
  organiser_name: string | null;
}

export interface SantaJoinInfo {
  id: number;
  status: SantaEventStatus;
  name: string;
  organiser_name: string | null;
  budget: number | null;
  currency: string | null;
  draw_date: string | null;
  description: string | null;
  joined_count: number;
  join_open: boolean;
}

export interface SantaJoinBody {
  display_name?: string;
  email?: string | null;
  about?: SantaAbout | null;
  pin?: string | null;
  as_account?: boolean;
}

export interface SantaJoinResult {
  token: string;
  personal_path: string;
  display_name: string;
}

export interface SantaProgress {
  in_count: number;
  opted_out_count: number;
  opened_count: number;
  revealed_count: number;
}

export interface SantaRosterEntry {
  display_name: string;
  status: SantaParticipantStatus;
}

export interface SantaMeDetails {
  display_name: string;
  email: string | null;
  email_nudges: boolean;
  has_pin: boolean;
  about: { likes: string | null; dislikes: string | null; notes: string | null };
  link_saved: boolean;
  is_account: boolean;
  email_locked?: boolean;
  can_share_wishlist: boolean;
  wishlist_id: number | null;
  wishlist_ids: number[];
  status: SantaParticipantStatus;
}

export interface SantaMe {
  event: SantaEventInfo;
  me: SantaMeDetails;
  roster: SantaRosterEntry[];
  progress: SantaProgress;
  assignment: { state: SantaAssignmentState };
}

export interface SantaMeUpdate {
  display_name?: string;
  email?: string | null;
  email_nudges?: boolean;
  about?: SantaAbout;
  wishlist_id?: number | null;
  wishlist_ids?: number[];
}

export interface SantaReveal {
  receiver: {
    id: number;
    display_name: string;
    likes: string | null;
    dislikes: string | null;
    notes: string | null;
    wishlist_share_path: string | null;
    wishlists: { name: string; path: string }[];
  };
}

export interface SantaParticipantSummary {
  id: number;
  display_name: string;
  source: string;
  status: SantaParticipantStatus;
  opened: boolean;
  revealed: boolean;
  has_email: boolean;
  has_account: boolean;
  /** The email the person typed themselves; never the account email. */
  email: string | null;
  /** Set when the person is linked to a GiftGoblin account. */
  account: SantaLinkedAccount | null;
}

export interface SantaLinkedAccount {
  /** Only filled when the account belongs to a member of this group. */
  username: string | null;
}

export interface SantaLinkAccountsResult {
  linked: number;
}

export interface SantaMyEvent {
  id: number;
  name: string;
  status: SantaEventStatus;
  budget: number | null;
  currency: string | null;
  draw_date: string | null;
  created_at: string;
  group: { id: number; name: string };
  is_organiser: boolean;
  /** Whether the current user is a member of the event's group. */
  is_member: boolean;
  my_status: 'in' | 'opted_out' | null;
}

export interface SantaExclusionSide {
  id: number;
  display_name: string;
}

export interface SantaOverviewExclusion {
  id: number;
  a: SantaExclusionSide;
  b: SantaExclusionSide;
}

export interface SantaEventSummary {
  auto_end_at?: string | null;
  auto_end_timezone?: string | null;
  ended_at?: string | null;
  id: number;
  name: string;
  budget: number | null;
  currency: string | null;
  status: SantaEventStatus;
  draw_date: string | null;
  description: string | null;
}

export interface SantaOverview {
  event: SantaEventSummary;
  join_path: string | null;
  join_enabled: boolean;
  participants: SantaParticipantSummary[];
  exclusions: SantaOverviewExclusion[];
  progress: SantaProgress;
  notify_count: number;
}

export interface SantaEventUpdate {
  auto_end_year?: number | null;
  name?: string;
  budget?: number | null;
  currency?: string | null;
  draw_date?: string | null;
  description?: string | null;
}

export interface SantaParticipantBody {
  display_name?: string;
  email?: string | null;
}

export interface SantaParticipantAdded {
  id: number;
  display_name: string;
  personal_path: string;
}

export interface SantaParticipantUpdated {
  id: number;
  display_name: string;
  has_email: boolean;
}

export interface SantaJoinLink {
  join_path: string;
  join_enabled: boolean;
}

export interface SantaPersonalPath {
  personal_path: string;
}

export type SantaNudgeKind = 'not_opened' | 'gift_reminder' | 'draw_done';

export interface SantaNudgeResult {
  sent: number;
  skipped: number;
}

export interface SantaExclusionResult {
  id: number;
  user_a_id: number | null;
  user_b_id: number | null;
  participant_a_id: number;
  participant_b_id: number;
}

export interface SantaPerson {
  eventId: number;
  name: string;
  token: string;
  eventName: string;
  /** Set when the person joined as, or opened the page from, a signed-in account. */
  userId?: number;
}

