export interface GuestItem {
  id: number;
  title: string;
  description?: string | null;
  url?: string | null;
  image_url?: string | null;
  price?: number | null;
  currency?: string | null;
  priority: number;
  quantity?: number;
  quantity_available?: number;
  is_fully_claimed?: boolean;
  my_claim?: { claim_type: 'reserve' | 'purchase'; quantity: number; guest_name: string | null; expires_at?: string | null } | null;
  other_claims?: Array<{ claim_type: string; guest_name: string; quantity: number }>;
  item_type?: string;
  goal_amount?: number | null;
  contribution_end_date?: string | null;
  cap_at_goal?: boolean;
  contributions_total?: number;
  contributions_count?: number;
  my_contribution_amount?: number;
}

export interface GuestWishlist {
  id: number;
  name: string;
  description?: string | null;
  owner?: string | null;
  share_label?: string | null;
  items: GuestItem[];
}

export interface GuestContribution {
  id: number;
  item_id: number;
  amount: number;
}

export type ClaimEntryKind = 'reserve' | 'purchase' | 'contribution';

/** One line in "My claims". */
export interface ClaimEntry {
  key: string;
  kind: ClaimEntryKind;
  itemId: number;
  title: string;
  quantity: number;
  amount?: number;
  currency?: string;
  contributionId?: number;
}
