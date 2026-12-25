// User types
export interface User {
  id: number;
  email: string;
  username: string;
  full_name?: string;
  birthday?: string;
  is_admin: boolean;
  is_active?: boolean;
  mfa_enabled: boolean;
  oauth_provider?: string | null;
  created_at: string;
  timezone?: string | null;
  country_code?: string | null;
  preferred_currency?: string | null;
  needs_location_setup?: boolean;
  tour_pending?: boolean;
  notify_birthday_reminders?: boolean;
  notify_list_updates_digest?: boolean;
  notify_group_added?: boolean;
  notify_reservation_reminders?: boolean;
  notify_reservation_push?: boolean;
  preferred_theme?: 'light' | 'dark' | null;
  avatar_url?: string | null;
  size_top?: string | null;
  size_bottom?: string | null;
  size_shoe?: string | null;
  gift_preferences?: string | null;
}

export interface AuthResponse {
  access_token: string;
  token_type: string;
  user: User;
  mfa_required?: boolean;
  mfa_challenge_token?: string;
}

export interface SetupStatus {
  setup_required: boolean;
  user_count: number;
  local_login_enabled: boolean;
  oauth_login_enabled: boolean;
  oauth_configured: boolean;
  oauth_provider_name: string;
  allow_public_registration: boolean;
}

export interface AuthConfig {
  local_login_enabled: boolean;
  oauth_login_enabled: boolean;
  oauth_configured: boolean;
  oauth_provider_name: string;
  allow_public_registration: boolean;
  oauth_end_session_url?: string;
}

export interface AuthSettings extends AuthConfig {}

export interface FetchTierSetting {
  key: string;
  env_var: string;
  label: string;
  help: string;
  secret: boolean;
  group: string | null;
  kind: 'url' | 'text' | 'select';
  options: Array<{ value: string; label: string }> | null;
  default_value: string | null;
  locked: boolean;
  is_set: boolean;
  env_value: string | null;
  admin_value: string;
  effective_value: string | null;
}

export interface ManagedSetting {
  key: string;
  env_var: string;
  label: string;
  help: string;
  kind: 'text' | 'url' | 'uri' | 'email' | 'port' | 'json';
  secret: boolean;
  locked: boolean;
  is_set: boolean;
  env_value: string | null;
  admin_value: string;
  effective_value: string | null;
}

export interface FetchTierTestResult {
  ok: boolean;
  detail: string;
}

export interface FetchTierOrderEntry {
  key: string;
  label: string;
}

export interface FetchTierOrder {
  order: string[];
  available: FetchTierOrderEntry[];
}

export type PermissionLevel = 'viewer' | 'editor' | 'manager';

export interface WishlistCollaborator {
  user_id: number;
  username: string;
  full_name?: string | null;
  avatar_url?: string | null;
  permission_level: PermissionLevel;
  added_at?: string;
}

// Wishlist types
export interface Wishlist {
  id: number;
  name: string;
  description?: string;
  icon?: string;
  is_public: boolean;
  owner?: string;
  owner_id?: number;
  is_owner?: boolean;
  can_edit?: boolean;
  permission_level?: PermissionLevel | 'owner' | null;
  item_count?: number;
  items?: Item[];
  created_at: string;
  managed_for_name?: string | null;
  group_shares?: Array<{ group_id: number; group_name: string }>;
  has_active_invite?: boolean;
  has_active_guest?: boolean;
}

export interface SharedWishlist extends Wishlist {
  can_edit: boolean;
  permission_level: PermissionLevel;
  shared_at: string;
}

export interface WishlistInvite {
  id: number;
  token: string;
  invite_url: string;
  can_edit: boolean;
  created_at: string;
  accepted_at?: string | null;
  revoked_at?: string | null;
}

export interface InviteDetails {
  id: number;
  token: string;
  wishlist_id: number;
  wishlist_name: string;
  wishlist_description?: string;
  owner: string;
  can_edit: boolean;
  already_shared: boolean;
  created_at: string;
}

export interface MoneyContribution {
  id: number;
  amount: number;
  message?: string | null;
  contributed_at: string;
  display_name: string;
}

// Item types
export interface Item {
  id: number;
  title: string;
  description?: string;
  url?: string;
  image_url?: string;
  price?: number;
  currency: string;
  priority: number;
  notes?: string;
  is_purchased: boolean;
  is_watched?: boolean;
  last_price_check?: string | null;
  created_at: string;
  // Currency conversion fields (present when user has preferred_currency set)
  converted_price?: number;
  display_currency?: string;
  quantity?: number;
  quantity_reserved?: number;
  quantity_purchased?: number;
  quantity_available?: number;
  my_reservation_quantity?: number;
  my_purchase_quantity?: number;
  is_fully_claimed?: boolean;
  url_status?: string | null;  // 'ok', 'broken', 'redirect', or null/undefined if not checked
  scraping_error?: string | null;
  // Money goal fields
  item_type?: 'regular' | 'money_goal' | 'voucher';
  goal_amount?: number | null;
  hide_goal_progress?: boolean;          // hides progress from OWNER (not contributors)
  contribution_end_date?: string | null; // ISO datetime; contributions close after this
  cap_at_goal?: boolean;                 // prevent contributions exceeding goal_amount
  contributions_total?: number | null;
  contributions_count?: number | null;
  my_contribution_amount?: number | null;
  contributions?: MoneyContribution[];  // owner-only
  // Voucher fields — vouchers are never locked, so buyers see a purchase log instead
  purchase_count?: number;
  purchase_history?: { purchased_at: string | null; quantity: number }[];
  // Recorded by the list owner or a co-owner when the item was bought. Name and email only reach people who can edit the list.
  marked_bought?: boolean;
  bought_by_me?: boolean;
  my_reservation_expires_at?: string | null;
  bought_by_name?: string | null;
  bought_by_email?: string | null;
  bought_marked_at?: string | null;
}

export interface CreateItemRequest {
  wishlist_id: number;
  title: string;
  description?: string;
  url?: string;
  image_url?: string;
  price?: number;
  currency?: string;
  priority?: number;
  notes?: string;
  item_type?: 'regular' | 'money_goal' | 'voucher';
  goal_amount?: number;
  hide_goal_progress?: boolean;
  contribution_end_date?: string | null;
  cap_at_goal?: boolean;
}

// Achievement types
export interface Achievement {
  id: number;
  name: string;
  description: string;
  icon?: string;
  category: string;
  tier: 'bronze' | 'silver' | 'gold' | 'platinum';
  points: number;
  is_hidden: boolean;
  requirement_value?: number | null;
  progress: number;
  is_completed: boolean;
  completed_at?: string;
}

export interface AchievementStats {
  total_achievements: number;
  completed_achievements: number;
  completion_percentage: number;
  total_points: number;
  earned_points: number;
}

// Admin types
export interface SystemStats {
  total_users: number;
  active_users: number;
  admin_users: number;
  total_wishlists: number;
  total_items: number;
  purchased_items: number;
  total_achievements_earned: number;
  total_groups: number;
  secret_santa_events: number;
  active_reservations: number;
}

export interface AdminUser extends User {
  is_active: boolean;
  oauth_provider?: string;
  last_login?: string;
}

// Admin group types (used on admin panel)
export interface Group {
  id: number;
  name: string;
  description?: string;
  member_count: number;
  created_at: string;
}

export interface GroupMember {
  user_id: number;
  username: string;
  full_name?: string | null;
  avatar_url?: string | null;
  email: string;
  joined_at: string;
}

// User-facing group types
export interface ItemSuggestion {
  id: number;
  wishlist_id: number;
  suggested_by_id: number;
  title: string;
  description?: string;
  url?: string;
  image_url?: string;
  price?: number;
  currency?: string;
  notes?: string;
  created_at: string;
}

export interface UserGroup {
  id: number;
  name: string;
  description?: string;
  member_count: number;
  is_owner: boolean;
  created_at: string;
}

export interface UserGroupMember {
  user_id: number;
  username: string;
  full_name?: string;
  avatar_url?: string | null;
  email?: string;
  joined_at: string;
}

export interface UserGroupDetail extends UserGroup {
  members: UserGroupMember[];
}

// API response types
export interface ApiError {
  detail: string;
}

export interface GuestWishlistShare {
  id: number;
  token: string;
  label?: string;
  guest_url: string;
  created_at: string;
  is_active: boolean;
}

export interface AppNotification {
  id: number;
  title: string;
  body?: string | null;
  link?: string | null;
  is_read: boolean;
  created_at: string;
}

export interface PublicBugReport {
  id: number;
  title?: string | null;
  description: string;
  report_type: 'bug' | 'feature';
  status: string;
  created_at: string;
  vote_count: number;
  my_vote: boolean;
}

export interface GroupWishlist {
  id: number;
  name: string;
  description?: string;
  owner: string;
  owner_full_name?: string | null;
  owner_avatar_url?: string | null;
  is_own: boolean;
  item_count: number;
  shared_at: string;
}

export interface PricePoint {
  price: number;
  recorded_at: string;
}

export interface WatchedItem {
  item_id: number;
  title: string;
  url?: string | null;
  image_url?: string | null;
  currency: string;
  price: number | null;
  wishlist_id: number;
  wishlist_name: string;
  owner_name?: string | null;
  is_owner: boolean;
  last_price_check: string | null;
  scraping_error: string | null;
  last_recorded_at?: string | null;
  watched_since: string | null;
  target_price: number | null;
  target_reached: boolean;
  check_count: number;
  first_price: number | null;
  first_recorded_at: string | null;
  lowest_price: number | null;
  lowest_at: string | null;
  highest_price: number | null;
  change_since_first_pct: number | null;
  last_change_pct: number | null;
  last_change_at: string | null;
  recent_drop: boolean;
  is_lowest: boolean;
  near_lowest: boolean;
  sparkline: PricePoint[];
}

export interface WatchedItemsResponse {
  summary: { watching: number; drops_this_week: number; near_lowest: number };
  items: WatchedItem[];
}
