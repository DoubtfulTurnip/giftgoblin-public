import { isBundledAndroid, nativeServerOrigin } from '../utils/serverConnection';
import axios, { AxiosInstance, AxiosError, InternalAxiosRequestConfig } from 'axios';
import {
  AuthResponse,
  AuthConfig,
  AuthSettings,
  FetchTierSetting,
  FetchTierTestResult,
  FetchTierOrder,
  SetupStatus,
  User,
  Wishlist,
  SharedWishlist,
  WishlistInvite,
  InviteDetails,
  Item,
  CreateItemRequest,
  Achievement,
  AchievementStats,
  SystemStats,
  AdminUser,
  Group,
  GroupMember,
  UserGroup,
  UserGroupDetail,
  ManagedSetting,
  WatchedItemsResponse,
} from '../types';
import type {
  SantaJoinInfo, SantaJoinBody, SantaJoinResult, SantaMe, SantaMeUpdate, SantaReveal,
  SantaOverview, SantaEventUpdate, SantaEventSummary, SantaParticipantBody,
  SantaParticipantAdded, SantaParticipantUpdated, SantaPersonalPath, SantaJoinLink,
  SantaNudgeKind, SantaNudgeResult, SantaLinkAccountsResult, SantaMyEvent, SantaExclusionResult,
} from '../types/santa';
import { cacheKey, clearLegacyOfflineCache, clearOfflineCache, isCacheable, loadCached, saveCached } from '../utils/offlineCache';
import { queryClient } from '../utils/queryClient';
import { markServerDown, markServerUp, markShowingSaved } from '../utils/connectivity';

const runtimeApiUrl = window.__APP_CONFIG__?.API_URL;
const envApiUrl = import.meta.env.VITE_API_URL;
const API_URL = isBundledAndroid() ? nativeServerOrigin() ?? '' : runtimeApiUrl || envApiUrl || 'http://localhost:8001';
const REQUEST_TIMEOUT_MS = 20000;
const LONG_REQUEST_TIMEOUT_MS = 200000;

function isServerUnreachable(error: AxiosError): boolean {
  if (!error.response) return true;
  return [502, 503, 504].includes(error.response.status);
}

export const UNREACHABLE_MESSAGE =
  "Can't reach GiftGoblin. Check your connection and try again.";

class ApiService {
  private api: AxiosInstance;
  private publicApi: AxiosInstance;
  private token: string | null = null;

  constructor() {
    this.api = axios.create({
      baseURL: API_URL,
      timeout: REQUEST_TIMEOUT_MS,
      headers: {
        'Content-Type': 'application/json',
      },
    });

    // Guests have no account: no auth header and no login redirect on 401.
    this.publicApi = axios.create({
      baseURL: API_URL,
      timeout: REQUEST_TIMEOUT_MS,
      headers: { 'Content-Type': 'application/json' },
    });

    // Load token from localStorage
    this.token = localStorage.getItem('access_token');
    clearLegacyOfflineCache();
    window.addEventListener('storage', event => {
      if ((event.key === 'access_token' || event.key === null) && localStorage.getItem('access_token') !== this.token) {
        this.clearSessionState();
        window.location.reload();
      }
    });

    // Add auth header interceptor
    this.api.interceptors.request.use((config) => {
      if (localStorage.getItem('access_token') !== this.token) {
        throw new Error('Your session changed. Reload to continue.');
      }
      if (this.token) {
        config.headers.Authorization = `Bearer ${this.token}`;
      }
      return config;
    });

    this.api.interceptors.response.use(
      async (response) => {
        const { config } = response;
        if (!this.isCurrentRequest(config)) throw new Error('Your session changed.');
        markServerUp();
        if (this.token && isCacheable(config.method, config.url) && !(config as any)._fromCache) {
          const key = await cacheKey(this.token, config.url as string, config.params);
          if (!this.isCurrentRequest(config)) throw new Error('Your session changed.');
          if (key) saveCached(key, response.data);
        }
        return response;
      },
      async (error: AxiosError) => {
        const originalRequest = error.config as any;
        if (originalRequest && !this.isCurrentRequest(originalRequest)) return Promise.reject(new Error('Your session changed.'));
        if (originalRequest && isServerUnreachable(error)) {
          markServerDown();
          if (this.token && isCacheable(originalRequest.method, originalRequest.url)) {
            const key = await cacheKey(this.token, originalRequest.url, originalRequest.params);
            if (!this.isCurrentRequest(originalRequest)) return Promise.reject(new Error('Your session changed.'));
            const cached = key ? loadCached(key) : null;
            if (cached) {
              markShowingSaved();
              return {
                data: cached.data,
                status: 200,
                statusText: 'OK (saved copy)',
                headers: {},
                config: { ...originalRequest, _fromCache: true },
                request: null,
              };
            }
          }
          error.message = UNREACHABLE_MESSAGE;
          return Promise.reject(error);
        }
        if (error.response) markServerUp();
        if (error.response?.status === 401 && originalRequest && !originalRequest._retry) {
          // No refresh endpoint exists — clear token and redirect to login.
          this.logout();
          const path = window.location.pathname;
          if (path !== '/santa' && !path.startsWith('/santa/') && !path.startsWith('/share/')) {
            window.location.href = '/login';
          }
        }
        return Promise.reject(error);
      }
    );
  }

  private isCurrentRequest(config: InternalAxiosRequestConfig): boolean {
    const expected = this.token ? `Bearer ${this.token}` : undefined;
    return config.headers.Authorization === expected && localStorage.getItem('access_token') === this.token;
  }

  private clearSessionState() {
    clearOfflineCache();
    queryClient.clear();
    sessionStorage.removeItem('gg_session');
  }

  setToken(token: string) {
    this.token = token;
    localStorage.setItem('access_token', token);
    this.clearSessionState();
  }

  logout() {
    this.token = null;
    localStorage.removeItem('access_token');
    this.clearSessionState();
  }

  isAuthenticated(): boolean {
    return !!this.token;
  }

  get axios() {
    return this.api;
  }

  // ============ AUTH ============
  async register(email: string, username: string, password: string, fullName?: string): Promise<{ message: string; user_id: number }> {
    const params = new URLSearchParams();
    params.append('email', email);
    params.append('username', username);
    params.append('password', password);
    if (fullName) params.append('full_name', fullName);

    const response = await this.api.post('/api/auth/register', params, {
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    });
    return response.data;
  }

  async login(email: string, password: string): Promise<AuthResponse> {
    const params = new URLSearchParams();
    params.append('username', email);
    params.append('password', password);

    const response = await this.api.post<AuthResponse>('/api/auth/login', params, {
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    });

    if (response.data.access_token) {
      this.setToken(response.data.access_token);
    }
    return response.data;
  }

  async verifyMfa(mfaChallengeToken: string, token: string): Promise<AuthResponse> {
    const params = new URLSearchParams();
    params.append('mfa_challenge_token', mfaChallengeToken);
    params.append('token', token);

    const response = await this.api.post<AuthResponse>('/api/auth/verify-mfa', params, {
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    });

    if (response.data.access_token) {
      this.setToken(response.data.access_token);
    }
    return response.data;
  }

  async setupMfa(): Promise<{ secret: string; qr_code: string; uri: string }> {
    const response = await this.api.post('/api/auth/mfa/setup');
    return response.data;
  }

  async enableMfa(token: string): Promise<{ message: string }> {
    const params = new URLSearchParams();
    params.append('token', token);
    const response = await this.api.post('/api/auth/mfa/enable', params, {
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    });
    return response.data;
  }

  async disableMfa(token: string): Promise<{ message: string }> {
    const params = new URLSearchParams();
    params.append('token', token);
    const response = await this.api.post('/api/auth/mfa/disable', params, {
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    });
    return response.data;
  }

  async getOAuthUrl(codeChallenge: string, client: 'web' | 'app'): Promise<{ auth_url: string }> {
    const response = await this.api.get('/api/auth/oauth/authorize', {
      params: { client, code_challenge: codeChallenge },
    });
    return response.data;
  }

  async oauthCallback(code: string, state: string, codeVerifier?: string): Promise<AuthResponse> {
    const params = new URLSearchParams();
    params.append('code', code);
    params.append('state', state);
    if (codeVerifier) params.append('code_verifier', codeVerifier);
    const response = await this.api.post<AuthResponse>('/api/auth/oauth/callback', params, {
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    });

    if (response.data.access_token) {
      this.setToken(response.data.access_token);
    }
    return response.data;
  }

  async pingServer(): Promise<void> {
    await this.api.get('/api/auth/config', { timeout: 8000 });
  }

  async getCurrentUser(): Promise<User> {
    const response = await this.api.get<User>('/api/auth/me');
    return response.data;
  }

  async getAuthConfig(): Promise<AuthConfig> {
    const response = await this.api.get<AuthConfig>('/api/auth/config');
    return response.data;
  }

  async getSetupStatus(): Promise<SetupStatus> {
    const response = await this.api.get<SetupStatus>('/api/auth/setup/status');
    return response.data;
  }

  async initializeSetup(
    email: string,
    username: string,
    password: string,
    fullName?: string
  ): Promise<AuthResponse> {
    const params = new URLSearchParams();
    params.append('email', email);
    params.append('username', username);
    params.append('password', password);
    if (fullName) params.append('full_name', fullName);

    const response = await this.api.post<AuthResponse>('/api/auth/setup/initialize', params, {
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    });

    if (response.data.access_token) {
      this.setToken(response.data.access_token);
    }

    return response.data;
  }

  // ============ USERS ============
  async getUserProfile(userId: number): Promise<any> {
    const response = await this.api.get<any>(`/api/users/${userId}`);
    return response.data;
  }

  async getMyProfile(): Promise<User> {
    const response = await this.api.get<User>('/api/users/me');
    return response.data;
  }

  async updateProfile(
    fullName?: string,
    birthday?: string,
    timezone?: string,
    countryCode?: string,
    preferredCurrency?: string,
    notifyBirthdayReminders?: boolean,
    notifyListUpdatesDigest?: boolean,
    avatarUrl?: string,
    sizeTop?: string,
    sizeBottom?: string,
    sizeShoe?: string,
    giftPreferences?: string,
    preferredTheme?: string,
    notifyGroupAdded?: boolean,
    notifyReservationReminders?: boolean,
    profileVisible?: boolean,
    notifyReservationPush?: boolean,
  ): Promise<{ message: string; user: User }> {
    const params = new URLSearchParams();
    if (fullName !== undefined) params.append('full_name', fullName);
    if (birthday !== undefined) params.append('birthday', birthday);
    if (timezone !== undefined) params.append('timezone', timezone);
    if (countryCode !== undefined) params.append('country_code', countryCode);
    if (preferredCurrency !== undefined) params.append('preferred_currency', preferredCurrency);
    if (notifyBirthdayReminders !== undefined) params.append('notify_birthday_reminders', String(notifyBirthdayReminders));
    if (notifyListUpdatesDigest !== undefined) params.append('notify_list_updates_digest', String(notifyListUpdatesDigest));
    if (notifyGroupAdded !== undefined) params.append('notify_group_added', String(notifyGroupAdded));
    if (notifyReservationReminders !== undefined) params.append('notify_reservation_reminders', String(notifyReservationReminders));
    if (notifyReservationPush !== undefined) params.append('notify_reservation_push', String(notifyReservationPush));
    if (avatarUrl !== undefined) params.append('avatar_url', avatarUrl);
    if (sizeTop !== undefined) params.append('size_top', sizeTop);
    if (sizeBottom !== undefined) params.append('size_bottom', sizeBottom);
    if (sizeShoe !== undefined) params.append('size_shoe', sizeShoe);
    if (giftPreferences !== undefined) params.append('gift_preferences', giftPreferences);
    if (preferredTheme !== undefined) params.append('preferred_theme', preferredTheme);
    if (profileVisible !== undefined) params.append('profile_visible', String(profileVisible));

    const response = await this.api.put('/api/users/me', params, {
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    });
    return response.data;
  }

  async listUsers(): Promise<User[]> {
    const response = await this.api.get<User[]>('/api/users/');
    return response.data;
  }

  // ============ WISHLISTS ============
  async createWishlist(name: string, description?: string, isPublic: boolean = false, managedForName?: string, icon?: string): Promise<{ message: string; wishlist_id: number; new_achievements?: any[] }> {
    const params = new URLSearchParams();
    params.append('name', name);
    if (description) params.append('description', description);
    params.append('is_public', isPublic.toString());
    if (managedForName) params.append('managed_for_name', managedForName);
    if (icon) params.append('icon', icon);

    const response = await this.api.post('/api/lists/', params, {
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    });
    return response.data;
  }

  async getMyWishlists(): Promise<Wishlist[]> {
    const response = await this.api.get<Wishlist[]>('/api/lists/');
    return response.data;
  }

  async getSharedWishlists(): Promise<SharedWishlist[]> {
    const response = await this.api.get<SharedWishlist[]>('/api/lists/shared');
    return response.data;
  }

  async getWishlist(id: number): Promise<Wishlist> {
    const response = await this.api.get<Wishlist>(`/api/lists/${id}`);
    return response.data;
  }

  async updateWishlist(id: number, name?: string, description?: string, isPublic?: boolean, managedForName?: string, icon?: string): Promise<{ message: string }> {
    const params = new URLSearchParams();
    if (name) params.append('name', name);
    if (description !== undefined) params.append('description', description);
    if (isPublic !== undefined) params.append('is_public', isPublic.toString());
    if (managedForName !== undefined) params.append('managed_for_name', managedForName);
    if (icon !== undefined) params.append('icon', icon);

    const response = await this.api.put(`/api/lists/${id}`, params, {
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    });
    return response.data;
  }

  async deleteWishlist(id: number): Promise<{ message: string }> {
    const response = await this.api.delete(`/api/lists/${id}`);
    return response.data;
  }

  async shareWishlist(wishlistId: number, userId: number, canEdit: boolean = false): Promise<{ message: string }> {
    const params = new URLSearchParams();
    params.append('user_id', userId.toString());
    params.append('can_edit', canEdit.toString());

    const response = await this.api.post(`/api/lists/${wishlistId}/share`, params, {
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    });
    return response.data;
  }

  async unshareWishlist(wishlistId: number, userId: number): Promise<{ message: string }> {
    const response = await this.api.delete(`/api/lists/${wishlistId}/share/${userId}`);
    return response.data;
  }

  async shareWishlistWithGroup(wishlistId: number, groupId: number): Promise<{ message: string; added: number; skipped: number }> {
    const response = await this.api.post(`/api/lists/${wishlistId}/share-with-group/${groupId}`);
    return response.data;
  }

  async unshareWishlistFromGroup(wishlistId: number, groupId: number): Promise<{ message: string; removed: number }> {
    const response = await this.api.delete(`/api/lists/${wishlistId}/share-with-group/${groupId}`);
    return response.data;
  }

  async bulkShareWithGroup(
    groupId: number,
    wishlistIds: number[]
  ): Promise<{ group_name: string; total: number; results: Array<{ wishlist_id: number; status: string; added?: number; skipped?: number }> }> {
    const params = new URLSearchParams();
    wishlistIds.forEach(id => params.append('wishlist_ids', String(id)));
    const response = await this.api.post(`/api/lists/bulk-share-with-group/${groupId}`, params, {
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    });
    return response.data;
  }

  async listWishlistInvites(wishlistId: number): Promise<WishlistInvite[]> {
    const response = await this.api.get<WishlistInvite[]>(`/api/lists/${wishlistId}/invites`);
    return response.data;
  }

  async createWishlistInvite(wishlistId: number, canEdit: boolean = false): Promise<WishlistInvite> {
    const params = new URLSearchParams();
    params.append('can_edit', canEdit.toString());

    const response = await this.api.post<WishlistInvite>(`/api/lists/${wishlistId}/invites`, params, {
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    });
    return response.data;
  }

  async revokeWishlistInvite(wishlistId: number, inviteId: number): Promise<{ message: string }> {
    const response = await this.api.delete(`/api/lists/${wishlistId}/invites/${inviteId}`);
    return response.data;
  }

  async getInviteDetails(token: string): Promise<InviteDetails> {
    const response = await this.api.get<InviteDetails>(`/api/lists/invites/${token}`);
    return response.data;
  }

  async acceptInvite(token: string): Promise<{ message: string; wishlist_id: number }> {
    const response = await this.api.post<{ message: string; wishlist_id: number }>(`/api/lists/invites/${token}/accept`);
    return response.data;
  }

  // ============ ITEMS ============
  async createItem(data: CreateItemRequest): Promise<{ message: string; item_id: number; new_achievements?: any[] }> {
    const params = new URLSearchParams();
    params.append('wishlist_id', data.wishlist_id.toString());
    params.append('title', data.title);
    if (data.description) params.append('description', data.description);
    if (data.url) params.append('url', data.url);
    if (data.price) params.append('price', data.price.toString());
    if (data.currency) params.append('currency', data.currency);
    if (data.priority) params.append('priority', data.priority.toString());
    if (data.notes) params.append('notes', data.notes);
    if (data.image_url) params.append('image_url', data.image_url);
    if (data.item_type) params.append('item_type', data.item_type);
    if (data.goal_amount !== undefined && data.goal_amount !== null) params.append('goal_amount', data.goal_amount.toString());
    if (data.hide_goal_progress !== undefined) params.append('hide_goal_progress', data.hide_goal_progress.toString());
    if (data.contribution_end_date !== undefined && data.contribution_end_date !== null) params.append('contribution_end_date', data.contribution_end_date);
    if (data.cap_at_goal !== undefined) params.append('cap_at_goal', data.cap_at_goal.toString());

    const response = await this.api.post('/api/items/', params, {
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    });
    return response.data;
  }

  async getItem(id: number): Promise<Item> {
    const response = await this.api.get<Item>(`/api/items/${id}`);
    return response.data;
  }

  async updateItem(id: number, data: Partial<CreateItemRequest>): Promise<{ message: string }> {
    const params = new URLSearchParams();
    if (data.title) params.append('title', data.title);
    if (data.description !== undefined) params.append('description', data.description);
    if (data.url !== undefined) params.append('url', data.url);
    if (data.price !== undefined && data.price !== null) params.append('price', data.price.toString());
    if (data.currency) params.append('currency', data.currency);
    if (data.priority !== undefined && data.priority !== null) params.append('priority', data.priority.toString());
    if (data.notes !== undefined) params.append('notes', data.notes);
    if (data.image_url !== undefined) params.append('image_url', data.image_url);
    if (data.item_type !== undefined) params.append('item_type', data.item_type);
    if (data.goal_amount !== undefined && data.goal_amount !== null) params.append('goal_amount', data.goal_amount.toString());
    if (data.hide_goal_progress !== undefined) params.append('hide_goal_progress', data.hide_goal_progress.toString());
    if (data.contribution_end_date !== undefined && data.contribution_end_date !== null) params.append('contribution_end_date', data.contribution_end_date);
    if (data.cap_at_goal !== undefined) params.append('cap_at_goal', data.cap_at_goal.toString());

    const response = await this.api.put(`/api/items/${id}`, params, {
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    });
    return response.data;
  }

  async fetchUrlMetadata(url: string): Promise<{ job_id: string }> {
    const response = await this.api.post('/api/items/fetch-url', { url }, { timeout: LONG_REQUEST_TIMEOUT_MS });
    return response.data;
  }

  async fetchUrlStatus(jobId: string): Promise<{ status: string; result?: { title?: string; description?: string; image_url?: string; price?: number; currency?: string; _method?: string }; detail?: string }> {
    const response = await this.api.get(`/api/items/fetch-status/${jobId}`);
    return response.data;
  }

  async deleteItem(id: number): Promise<{ message: string }> {
    const response = await this.api.delete(`/api/items/${id}`);
    return response.data;
  }

  async watchItem(itemId: number): Promise<{ message: string }> {
    const response = await this.api.post(`/api/items/${itemId}/watch`);
    return response.data;
  }

  async unwatchItem(itemId: number): Promise<{ message: string }> {
    const response = await this.api.delete(`/api/items/${itemId}/watch`);
    return response.data;
  }

  async getWatchedItems(): Promise<WatchedItemsResponse> {
    const response = await this.api.get('/api/items/watched');
    return response.data;
  }

  async setWatchTarget(itemId: number, targetPrice: number | null): Promise<{ message: string; target_price: number | null }> {
    const response = await this.api.patch(`/api/items/${itemId}/watch`, { target_price: targetPrice });
    return response.data;
  }

  async getPriceHistory(itemId: number): Promise<{ currency: string; history: Array<{ price: number; recorded_at: string }> }> {
    const response = await this.api.get(`/api/items/${itemId}/price-history`);
    return response.data;
  }

  async purchaseItem(itemId: number, purchasePrice?: number, notes?: string): Promise<{ message: string }> {
    const params = new URLSearchParams();
    if (purchasePrice) params.append('purchase_price', purchasePrice.toString());
    if (notes) params.append('notes', notes);

    const response = await this.api.post(`/api/items/${itemId}/purchase`, params, {
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    });
    return response.data;
  }

  async unpurchaseItem(itemId: number): Promise<{ message: string }> {
    const response = await this.api.delete(`/api/items/${itemId}/purchase`);
    return response.data;
  }

  async markItemBought(
    itemId: number,
    opts: { name?: string; email?: string; bySelf?: boolean },
  ): Promise<{ message: string; new_achievements?: any[] }> {
    const params = new URLSearchParams();
    if (opts.bySelf) {
      params.append('bought_by_self', 'true');
    } else {
      params.append('bought_by_name', opts.name || '');
      if (opts.email) params.append('bought_by_email', opts.email);
    }
    const response = await this.api.post(`/api/items/${itemId}/mark-bought`, params, {
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    });
    return response.data;
  }

  async unmarkItemBought(itemId: number): Promise<{ message: string }> {
    const response = await this.api.delete(`/api/items/${itemId}/mark-bought`);
    return response.data;
  }

  async contributeToItem(itemId: number, amount: number, message?: string, isAnonymous?: boolean): Promise<{ message: string; contribution_id: number; contributions_total: number; contributions_count: number }> {
    const params = new URLSearchParams();
    params.append('amount', amount.toString());
    if (message) params.append('message', message);
    params.append('is_anonymous', (isAnonymous ?? false).toString());
    const response = await this.api.post(`/api/items/${itemId}/contribute`, params, {
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    });
    return response.data;
  }

  async removeContribution(itemId: number, contributionId: number): Promise<{ message: string; contributions_total: number; contributions_count: number }> {
    const response = await this.api.delete(`/api/items/${itemId}/contributions/${contributionId}`);
    return response.data;
  }

  async guestContribute(shareToken: string, itemId: number, amount: number, message?: string, isAnonymous?: boolean, guestSessionToken?: string, guestName?: string): Promise<{ message: string; contribution_id: number; contributions_total: number; contributions_count: number }> {
    const params = new URLSearchParams();
    params.append('amount', amount.toString());
    if (message) params.append('message', message);
    params.append('is_anonymous', (isAnonymous ?? false).toString());
    if (guestSessionToken) params.append('guest_session_token', guestSessionToken);
    if (guestName) params.append('guest_name', guestName);
    const response = await this.api.post(`/api/guest/${shareToken}/items/${itemId}/contribute`, params, {
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    });
    return response.data;
  }

  async guestRemoveContribution(shareToken: string, contributionId: number, guestSessionToken: string): Promise<{ message: string; contributions_total: number; contributions_count: number }> {
    const params = new URLSearchParams();
    params.append('guest_session_token', guestSessionToken);
    const response = await this.api.delete(`/api/guest/${shareToken}/contributions/${contributionId}`, {
      data: params,
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    });
    return response.data;
  }

  async getGuestMyContributions(shareToken: string, guestSessionToken: string): Promise<Array<{ id: number; item_id: number; amount: number }>> {
    const response = await this.publicApi.get(`/api/guest/${shareToken}/my-contributions?session=${encodeURIComponent(guestSessionToken)}`);
    return response.data;
  }

  // ============ ACHIEVEMENTS ============
  async getAchievements(): Promise<Achievement[]> {
    const response = await this.api.get<Achievement[]>('/api/achievements/');
    return response.data;
  }

  async getMyAchievements(): Promise<{ achievement: Achievement; completed_at: string }[]> {
    const response = await this.api.get('/api/achievements/me');
    return response.data;
  }

  async getAchievementStats(): Promise<AchievementStats> {
    const response = await this.api.get<AchievementStats>('/api/achievements/stats');
    return response.data;
  }

  // ============ ADMIN ============
  async getAdminUsers(): Promise<AdminUser[]> {
    const response = await this.api.get<AdminUser[]>('/api/admin/users');
    return response.data;
  }

  async activateUser(userId: number): Promise<{ message: string }> {
    const response = await this.api.put(`/api/admin/users/${userId}/activate`);
    return response.data;
  }

  async deactivateUser(userId: number): Promise<{ message: string }> {
    const response = await this.api.put(`/api/admin/users/${userId}/deactivate`);
    return response.data;
  }

  async makeAdmin(userId: number): Promise<{ message: string }> {
    const response = await this.api.put(`/api/admin/users/${userId}/make-admin`);
    return response.data;
  }

  async adminUpdateUserProfile(userId: number, data: {
    full_name?: string;
    birthday?: string;
    timezone?: string;
    country_code?: string;
    preferred_currency?: string;
    avatar_url?: string;
  }): Promise<{ message: string }> {
    const params = new URLSearchParams();
    if (data.full_name !== undefined) params.append('full_name', data.full_name);
    if (data.birthday !== undefined) params.append('birthday', data.birthday);
    if (data.timezone !== undefined) params.append('timezone', data.timezone);
    if (data.country_code !== undefined) params.append('country_code', data.country_code);
    if (data.preferred_currency !== undefined) params.append('preferred_currency', data.preferred_currency);
    if (data.avatar_url !== undefined) params.append('avatar_url', data.avatar_url);
    const response = await this.api.patch(`/api/admin/users/${userId}/profile`, params, {
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    });
    return response.data;
  }

  async getSystemStats(): Promise<SystemStats> {
    const response = await this.api.get<SystemStats>('/api/admin/stats');
    return response.data;
  }

  async getAdminErrors(): Promise<Record<string, Array<{ ts: number; msg: string; url?: string; subject?: string }>>> {
    const response = await this.api.get('/api/admin/errors');
    return response.data;
  }

  async clearAdminErrors(): Promise<void> {
    await this.api.delete('/api/admin/errors');
  }

  async finishTour(completed: boolean): Promise<void> {
    await this.api.post('/api/users/me/tour/finish', { completed });
  }

  async scheduleUserTour(userId: number): Promise<{ message: string }> {
    const response = await this.api.post(`/api/admin/users/${userId}/tour`);
    return response.data;
  }

  async getAdminFetchTierStatus() {
    const response = await this.api.get('/api/admin/settings/fetch/status');
    return response.data;
  }

  async getAdminFetchFailures() {
    const response = await this.api.get('/api/admin/fetch-failures');
    return response.data;
  }

  async clearAdminFetchFailures(): Promise<void> {
    await this.api.delete('/api/admin/fetch-failures');
  }

  async getAdminFetchLog(): Promise<Array<{ ts: number; url: string; method: string; success: boolean }>> {
    const response = await this.api.get('/api/admin/fetch-log');
    return response.data;
  }

  async getAdminAuthSettings(): Promise<AuthSettings> {
    const response = await this.api.get<AuthSettings>('/api/admin/settings/auth');
    return response.data;
  }

  async updateAdminAuthSettings(data: AuthSettings): Promise<AuthSettings> {
    const params = new URLSearchParams();
    params.append('local_login_enabled', String(data.local_login_enabled));
    params.append('oauth_login_enabled', String(data.oauth_login_enabled));
    params.append('oauth_provider_name', data.oauth_provider_name);
    params.append('allow_public_registration', String(data.allow_public_registration));

    const response = await this.api.put<AuthSettings>('/api/admin/settings/auth', params, {
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    });
    return response.data;
  }

  async getAdminOAuthSettings(): Promise<ManagedSetting[]> {
    const response = await this.api.get<ManagedSetting[]>('/api/admin/settings/oauth');
    return response.data;
  }

  async updateAdminOAuthSettings(data: Record<string, string>): Promise<ManagedSetting[]> {
    return this.putManagedSettings('/api/admin/settings/oauth', data);
  }

  async getAdminEmailSettings(): Promise<ManagedSetting[]> {
    const response = await this.api.get<ManagedSetting[]>('/api/admin/settings/email');
    return response.data;
  }

  async updateAdminEmailSettings(data: Record<string, string>): Promise<ManagedSetting[]> {
    return this.putManagedSettings('/api/admin/settings/email', data);
  }

  async sendAdminTestEmail(): Promise<{ ok: boolean; detail: string }> {
    const response = await this.api.post<{ ok: boolean; detail: string }>('/api/admin/settings/email/test');
    return response.data;
  }

  async getAdminPushSettings(): Promise<ManagedSetting[]> {
    const response = await this.api.get<ManagedSetting[]>('/api/admin/settings/push');
    return response.data;
  }

  async updateAdminPushSettings(data: Record<string, string>): Promise<ManagedSetting[]> {
    return this.putManagedSettings('/api/admin/settings/push', data);
  }

  async sendAdminTestPush(): Promise<{ ok: boolean; detail: string }> {
    const response = await this.api.post<{ ok: boolean; detail: string }>('/api/admin/settings/push/test');
    return response.data;
  }

  async getWebPushKey(): Promise<string> {
    const response = await this.api.get<{ public_key: string }>('/api/notifications/web-push/key');
    return response.data.public_key;
  }

  async registerWebPush(subscription: { endpoint: string; keys: { p256dh: string; auth: string } }): Promise<void> {
    await this.api.post('/api/notifications/web-push/subscription', subscription);
  }

  async unregisterWebPush(endpoint: string): Promise<void> {
    await this.api.delete('/api/notifications/web-push/subscription', { data: { endpoint } });
  }

  async sendPhoneTest(): Promise<{ ok: boolean; detail: string }> {
    const response = await this.api.post<{ ok: boolean; detail: string }>('/api/notifications/test/phone');
    return response.data;
  }

  async sendBrowserTest(endpoint?: string): Promise<{ ok: boolean; detail: string }> {
    const response = await this.api.post<{ ok: boolean; detail: string }>('/api/notifications/test/browser', { endpoint: endpoint ?? null });
    return response.data;
  }

  async registerDevice(token: string): Promise<void> {
    await this.api.post('/api/notifications/devices', { token, platform: 'android' });
  }

  async unregisterDevice(token: string): Promise<void> {
    await this.api.delete('/api/notifications/devices', { data: { token } });
  }

  private async putManagedSettings(path: string, data: Record<string, string>): Promise<ManagedSetting[]> {
    const params = new URLSearchParams();
    Object.entries(data).forEach(([key, value]) => params.append(key, value ?? ''));
    const response = await this.api.put<ManagedSetting[]>(path, params, {
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    });
    return response.data;
  }

  async getAdminFetchSettings(): Promise<FetchTierSetting[]> {
    const response = await this.api.get<FetchTierSetting[]>('/api/admin/settings/fetch');
    return response.data;
  }

  async updateAdminFetchSettings(data: Record<string, string>): Promise<FetchTierSetting[]> {
    const params = new URLSearchParams();
    Object.entries(data).forEach(([key, value]) => params.append(key, value ?? ''));

    const response = await this.api.put<FetchTierSetting[]>('/api/admin/settings/fetch', params, {
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    });
    return response.data;
  }

  async testAdminFetchTier(group: string, url: string, secret?: string): Promise<FetchTierTestResult> {
    const response = await this.api.post<FetchTierTestResult>('/api/admin/settings/fetch/test', {
      group,
      url,
      secret: secret || null,
    });
    return response.data;
  }

  async getAdminFetchTierOrder(): Promise<FetchTierOrder> {
    const response = await this.api.get<FetchTierOrder>('/api/admin/settings/fetch/order');
    return response.data;
  }

  async updateAdminFetchTierOrder(order: string[]): Promise<FetchTierOrder> {
    const response = await this.api.put<FetchTierOrder>('/api/admin/settings/fetch/order', { order });
    return response.data;
  }

  async getAdminGroups(): Promise<Group[]> {
    const response = await this.api.get<Group[]>('/api/admin/groups');
    return response.data;
  }

  async createGroup(name: string, description?: string): Promise<{ message: string; group_id: number }> {
    const params = new URLSearchParams();
    params.append('name', name);
    if (description) params.append('description', description);
    const response = await this.api.post('/api/admin/groups', params, {
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    });
    return response.data;
  }

  async deleteGroup(groupId: number): Promise<{ message: string }> {
    const response = await this.api.delete(`/api/admin/groups/${groupId}`);
    return response.data;
  }

  async getGroupMembers(groupId: number): Promise<GroupMember[]> {
    const response = await this.api.get<GroupMember[]>(`/api/admin/groups/${groupId}/members`);
    return response.data;
  }

  async addGroupMember(groupId: number, userId: number): Promise<{ message: string }> {
    const params = new URLSearchParams();
    params.append('user_id', userId.toString());
    const response = await this.api.post(`/api/admin/groups/${groupId}/members`, params, {
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    });
    return response.data;
  }

  async removeGroupMember(groupId: number, userId: number): Promise<{ message: string }> {
    const response = await this.api.delete(`/api/admin/groups/${groupId}/members/${userId}`);
    return response.data;
  }

  async createBackup(): Promise<{ message: string; filename: string; download_url: string }> {
    const response = await this.api.post('/api/admin/backup');
    return response.data;
  }

  async listBackups(): Promise<{ backups: { filename: string; size: number; created_at: string }[] }> {
    const response = await this.api.get('/api/admin/backup/list');
    return response.data;
  }

  getBackupDownloadUrl(filename: string): string {
    return `${API_URL}/api/admin/backup/download/${filename}`;
  }

  // ============ USER GROUPS ============
  async getMyGroups(): Promise<UserGroup[]> {
    const response = await this.api.get<UserGroup[]>('/api/groups/');
    return response.data;
  }

  async createUserGroup(name: string, description?: string): Promise<{ message: string; group_id: number; group: UserGroup }> {
    const params = new URLSearchParams();
    params.append('name', name);
    if (description) params.append('description', description);
    const response = await this.api.post('/api/groups/', params, {
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    });
    return response.data;
  }

  async getUserGroup(groupId: number): Promise<UserGroupDetail> {
    const response = await this.api.get<UserGroupDetail>(`/api/groups/${groupId}`);
    return response.data;
  }

  async getGroupWishlists(groupId: number): Promise<import('../types').GroupWishlist[]> {
    const response = await this.api.get(`/api/groups/${groupId}/wishlists`);
    return response.data;
  }

  async updateUserGroup(groupId: number, name?: string, description?: string): Promise<{ message: string }> {
    const params = new URLSearchParams();
    if (name) params.append('name', name);
    if (description !== undefined) params.append('description', description);
    const response = await this.api.put(`/api/groups/${groupId}`, params, {
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    });
    return response.data;
  }

  async deleteUserGroup(groupId: number): Promise<{ message: string }> {
    const response = await this.api.delete(`/api/groups/${groupId}`);
    return response.data;
  }

  async addUserGroupMember(groupId: number, usernameOrEmail: string): Promise<{ message: string }> {
    const params = new URLSearchParams();
    params.append('username_or_email', usernameOrEmail);
    const response = await this.api.post(`/api/groups/${groupId}/members`, params, {
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    });
    return response.data;
  }

  async removeUserGroupMember(groupId: number, userId: number): Promise<{ message: string }> {
    const response = await this.api.delete(`/api/groups/${groupId}/members/${userId}`);
    return response.data;
  }

  async leaveGroup(groupId: number): Promise<{ message: string; group_deleted?: boolean }> {
    const response = await this.api.post(`/api/groups/${groupId}/leave`);
    return response.data;
  }

  // ============ SECRET SANTA ============
  async createSecretSanta(
    groupId: number,
    name: string,
    budget?: number,
    currency?: string,
    extra: { description?: string; auto_end_year?: number } = {}
  ): Promise<any> {
    const params = new URLSearchParams();
    params.append('name', name);
    if (budget != null) params.append('budget', String(budget));
    if (currency) params.append('currency', currency);
    if (extra.description) params.append('description', extra.description);
    if (extra.auto_end_year != null) params.append('auto_end_year', String(extra.auto_end_year));
    const response = await this.api.post(`/api/groups/${groupId}/secret-santa`, params, {
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    });
    return response.data;
  }

  async listSecretSantas(groupId: number): Promise<any[]> {
    const response = await this.api.get(`/api/groups/${groupId}/secret-santa`);
    return response.data;
  }

  async getSecretSanta(groupId: number, eventId: number): Promise<any> {
    const response = await this.api.get(`/api/groups/${groupId}/secret-santa/${eventId}`);
    return response.data;
  }

  async addSecretSantaExclusion(groupId: number, eventId: number, userAId: number, userBId: number): Promise<any> {
    const params = new URLSearchParams();
    params.append('user_a_id', String(userAId));
    params.append('user_b_id', String(userBId));
    const response = await this.api.post(`/api/groups/${groupId}/secret-santa/${eventId}/exclusions`, params, {
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    });
    return response.data;
  }

  async removeSecretSantaExclusion(groupId: number, eventId: number, exclusionId: number): Promise<any> {
    const response = await this.api.delete(`/api/groups/${groupId}/secret-santa/${eventId}/exclusions/${exclusionId}`);
    return response.data;
  }

  async drawSecretSanta(groupId: number, eventId: number): Promise<any> {
    const response = await this.api.post(`/api/groups/${groupId}/secret-santa/${eventId}/draw`);
    return response.data;
  }

  async getMySecretSantaAssignment(groupId: number, eventId: number): Promise<any> {
    const response = await this.api.get(`/api/groups/${groupId}/secret-santa/${eventId}/my-assignment`);
    return response.data;
  }

  async secretSantaOptOut(groupId: number, eventId: number): Promise<any> {
    const response = await this.api.post(`/api/groups/${groupId}/secret-santa/${eventId}/opt-out`);
    return response.data;
  }

  async secretSantaOptIn(groupId: number, eventId: number): Promise<any> {
    const response = await this.api.delete(`/api/groups/${groupId}/secret-santa/${eventId}/opt-out`);
    return response.data;
  }

  async endSecretSantaEvent(groupId: number, eventId: number): Promise<SantaEventSummary> {
    const response = await this.api.post('/api/groups/' + groupId + '/secret-santa/' + eventId + '/end');
    return response.data;
  }

  async cancelSecretSantaEvent(groupId: number, eventId: number, notify = false): Promise<any> {
    const query = notify ? '?notify=true' : '';
    const response = await this.api.delete(`/api/groups/${groupId}/secret-santa/${eventId}${query}`);
    return response.data;
  }

  // ============ SECRET SANTA (PUBLIC) ============
  async santaGetJoin(joinToken: string): Promise<SantaJoinInfo> {
    const response = await this.publicApi.get(`/api/santa/join/${encodeURIComponent(joinToken)}`);
    return response.data;
  }

  async santaJoin(joinToken: string, body: SantaJoinBody): Promise<SantaJoinResult> {
    const url = `/api/santa/join/${encodeURIComponent(joinToken)}`;
    // Joining with an account needs the bearer token; guests never send one.
    const client = body.as_account ? this.api : this.publicApi;
    const response = await client.post(url, body);
    return response.data;
  }

  private santaAuth() {
    const stored = localStorage.getItem('access_token');
    return stored ? { headers: { Authorization: `Bearer ${stored}` } } : {};
  }

  async santaGetMe(token: string): Promise<SantaMe> {
    const response = await this.publicApi.get(`/api/santa/me/${encodeURIComponent(token)}`, this.santaAuth());
    return response.data;
  }

  async santaPatchMe(token: string, body: SantaMeUpdate): Promise<{ ok: boolean; display_name: string }> {
    const response = await this.publicApi.patch(`/api/santa/me/${encodeURIComponent(token)}`, body, this.santaAuth());
    return response.data;
  }

  async santaSetPin(token: string, pin: string, currentPin?: string): Promise<{ has_pin: boolean }> {
    const response = await this.publicApi.put(`/api/santa/me/${encodeURIComponent(token)}/pin`, {
      pin,
      current_pin: currentPin,
    });
    return response.data;
  }

  async santaClearPin(token: string, pin: string): Promise<{ has_pin: boolean }> {
    const response = await this.publicApi.delete(`/api/santa/me/${encodeURIComponent(token)}/pin`, {
      data: { pin },
    });
    return response.data;
  }

  async santaReveal(token: string, pin?: string): Promise<SantaReveal> {
    const response = await this.publicApi.post(`/api/santa/me/${encodeURIComponent(token)}/reveal`, {
      pin: pin ?? null,
    });
    return response.data;
  }

  async santaOptOut(token: string): Promise<{ status: string }> {
    const response = await this.publicApi.post(`/api/santa/me/${encodeURIComponent(token)}/opt-out`);
    return response.data;
  }

  async santaOptIn(token: string): Promise<{ status: string }> {
    const response = await this.publicApi.post(`/api/santa/me/${encodeURIComponent(token)}/opt-in`);
    return response.data;
  }

  async santaLinkSaved(token: string): Promise<{ link_saved: boolean }> {
    const response = await this.publicApi.post(`/api/santa/me/${encodeURIComponent(token)}/link-saved`);
    return response.data;
  }

  async santaEmailLink(token: string): Promise<{ sent: boolean }> {
    const response = await this.publicApi.post(`/api/santa/me/${encodeURIComponent(token)}/email-link`);
    return response.data;
  }

  // ============ SECRET SANTA (ORGANISER) ============
  async getSantaOverview(groupId: number, eventId: number): Promise<SantaOverview> {
    const response = await this.api.get(`/api/groups/${groupId}/secret-santa/${eventId}/overview`);
    return response.data;
  }

  async patchSantaEvent(groupId: number, eventId: number, body: SantaEventUpdate): Promise<SantaEventSummary> {
    const response = await this.api.patch(`/api/groups/${groupId}/secret-santa/${eventId}`, body);
    return response.data;
  }

  async addSantaParticipant(groupId: number, eventId: number, body: SantaParticipantBody): Promise<SantaParticipantAdded> {
    const response = await this.api.post(`/api/groups/${groupId}/secret-santa/${eventId}/participants`, body);
    return response.data;
  }

  async patchSantaParticipant(
    groupId: number,
    eventId: number,
    participantId: number,
    body: SantaParticipantBody
  ): Promise<SantaParticipantUpdated> {
    const response = await this.api.patch(
      `/api/groups/${groupId}/secret-santa/${eventId}/participants/${participantId}`,
      body
    );
    return response.data;
  }

  async deleteSantaParticipant(groupId: number, eventId: number, participantId: number): Promise<{ message: string }> {
    const response = await this.api.delete(
      `/api/groups/${groupId}/secret-santa/${eventId}/participants/${participantId}`
    );
    return response.data;
  }

  async regenerateSantaLink(groupId: number, eventId: number, participantId: number): Promise<SantaPersonalPath> {
    const response = await this.api.post(
      `/api/groups/${groupId}/secret-santa/${eventId}/participants/${participantId}/regenerate-link`
    );
    return response.data;
  }

  async emailSantaLink(groupId: number, eventId: number, participantId: number): Promise<{ sent: boolean }> {
    const response = await this.api.post(
      `/api/groups/${groupId}/secret-santa/${eventId}/participants/${participantId}/email-link`
    );
    return response.data;
  }

  async rotateSantaJoinLink(groupId: number, eventId: number): Promise<SantaJoinLink> {
    const response = await this.api.post(`/api/groups/${groupId}/secret-santa/${eventId}/join-link/rotate`);
    return response.data;
  }

  async setSantaJoinEnabled(groupId: number, eventId: number, enabled: boolean): Promise<SantaJoinLink> {
    const response = await this.api.patch(`/api/groups/${groupId}/secret-santa/${eventId}/join-link`, {
      join_enabled: enabled,
    });
    return response.data;
  }

  async nudgeSanta(groupId: number, eventId: number, kind: SantaNudgeKind): Promise<SantaNudgeResult> {
    const response = await this.api.post(`/api/groups/${groupId}/secret-santa/${eventId}/nudge`, { kind });
    return response.data;
  }

  async linkSantaAccounts(groupId: number, eventId: number): Promise<SantaLinkAccountsResult> {
    const response = await this.api.post(`/api/groups/${groupId}/secret-santa/${eventId}/link-accounts`);
    return response.data;
  }

  async getMyEvents(): Promise<SantaMyEvent[]> {
    const response = await this.api.get('/api/events');
    return response.data;
  }

  async getMySantaLink(groupId: number, eventId: number): Promise<SantaPersonalPath> {
    const response = await this.api.post(`/api/groups/${groupId}/secret-santa/${eventId}/my-link`);
    return response.data;
  }

  async addSantaExclusion(
    groupId: number,
    eventId: number,
    participantAId: number,
    participantBId: number
  ): Promise<SantaExclusionResult> {
    const params = new URLSearchParams();
    params.append('participant_a_id', String(participantAId));
    params.append('participant_b_id', String(participantBId));
    const response = await this.api.post(`/api/groups/${groupId}/secret-santa/${eventId}/exclusions`, params, {
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    });
    return response.data;
  }

  async removeSantaExclusion(groupId: number, eventId: number, exclusionId: number): Promise<{ message: string }> {
    const response = await this.api.delete(`/api/groups/${groupId}/secret-santa/${eventId}/exclusions/${exclusionId}`);
    return response.data;
  }

  // ============ RESERVATIONS ============
  async reserveItem(itemId: number, quantity: number = 1): Promise<any> {
    const params = new URLSearchParams();
    params.append('quantity', String(quantity));
    const response = await this.api.post(`/api/items/${itemId}/reserve`, params, {
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    });
    return response.data;
  }

  async unreserveItem(itemId: number): Promise<any> {
    const response = await this.api.delete(`/api/items/${itemId}/reserve`);
    return response.data;
  }

  // ============ SUGGESTIONS ============
  async getWishlistSuggestions(wishlistId: number): Promise<any[]> {
    const response = await this.api.get(`/api/wishlists/${wishlistId}/suggestions`);
    return response.data;
  }

  async addWishlistSuggestion(wishlistId: number, data: {
    title: string;
    description?: string;
    url?: string;
    image_url?: string;
    price?: number;
    currency?: string;
    notes?: string;
  }): Promise<any> {
    const params = new URLSearchParams();
    params.append('title', data.title);
    if (data.description) params.append('description', data.description);
    if (data.url) params.append('url', data.url);
    if (data.image_url) params.append('image_url', data.image_url);
    if (data.price != null) params.append('price', String(data.price));
    if (data.currency) params.append('currency', data.currency);
    if (data.notes) params.append('notes', data.notes);
    const response = await this.api.post(`/api/wishlists/${wishlistId}/suggestions`, params, {
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    });
    return response.data;
  }

  async deleteWishlistSuggestion(wishlistId: number, suggestionId: number): Promise<void> {
    await this.api.delete(`/api/wishlists/${wishlistId}/suggestions/${suggestionId}`);
  }

  async promoteWishlistSuggestion(wishlistId: number, suggestionId: number): Promise<any> {
    const response = await this.api.post(`/api/wishlists/${wishlistId}/suggestions/${suggestionId}/promote`);
    return response.data;
  }

  // ============ GUEST SHARING ============
  async createGuestShare(wishlistId: number, label?: string): Promise<{ id: number; token: string; label?: string; guest_url: string; created_at: string; is_active: boolean }> {
    const params = new URLSearchParams();
    if (label) params.append('label', label);
    const response = await this.api.post(`/api/lists/${wishlistId}/guest-shares`, params, {
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    });
    return response.data;
  }

  async getGuestShares(wishlistId: number): Promise<Array<{ id: number; token: string; label?: string; guest_url: string; created_at: string; is_active: boolean; claim_count?: number }>> {
    const response = await this.api.get(`/api/lists/${wishlistId}/guest-shares`);
    return response.data;
  }

  async deactivateGuestShare(wishlistId: number, shareId: number): Promise<void> {
    await this.api.delete(`/api/lists/${wishlistId}/guest-shares/${shareId}`);
  }

  async getCollaborators(wishlistId: number): Promise<import('../types').WishlistCollaborator[]> {
    const response = await this.api.get(`/api/lists/${wishlistId}/collaborators`);
    return response.data;
  }

  async addCollaborator(wishlistId: number, usernameOrEmail: string, permissionLevel: import('../types').PermissionLevel): Promise<import('../types').WishlistCollaborator> {
    const params = new URLSearchParams();
    params.append('username_or_email', usernameOrEmail);
    params.append('permission_level', permissionLevel);
    const response = await this.api.post(`/api/lists/${wishlistId}/collaborators`, params, {
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    });
    return response.data;
  }

  async updateCollaboratorPermission(wishlistId: number, userId: number, permissionLevel: import('../types').PermissionLevel): Promise<{ message: string }> {
    const params = new URLSearchParams();
    params.append('permission_level', permissionLevel);
    const response = await this.api.put(`/api/lists/${wishlistId}/collaborators/${userId}`, params, {
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    });
    return response.data;
  }

  async removeCollaborator(wishlistId: number, userId: number): Promise<{ message: string }> {
    const response = await this.api.delete(`/api/lists/${wishlistId}/collaborators/${userId}`);
    return response.data;
  }

  async getGuestWishlist(token: string, sessionToken: string): Promise<any> {
    const response = await this.publicApi.get(`/api/guest/${token}?session=${encodeURIComponent(sessionToken)}`);
    return response.data;
  }

  async guestClaimItem(token: string, itemId: number, claimType: string, guestSessionToken: string, guestName?: string, quantity: number = 1): Promise<any> {
    const params = new URLSearchParams();
    params.append('claim_type', claimType);
    params.append('guest_session_token', guestSessionToken);
    if (guestName) params.append('guest_name', guestName);
    params.append('quantity', String(quantity));
    const response = await this.publicApi.post(`/api/guest/${token}/items/${itemId}/claim`, params, {
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    });
    return response.data;
  }

  async guestUnclaimItem(token: string, itemId: number, guestSessionToken: string): Promise<void> {
    const params = new URLSearchParams();
    params.append('guest_session_token', guestSessionToken);
    await this.publicApi.delete(`/api/guest/${token}/items/${itemId}/claim`, {
      data: params,
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    });
  }

  // ============ NOTIFICATIONS ============
  async getNotifications(): Promise<import('../types').AppNotification[]> {
    const response = await this.api.get('/api/notifications');
    return response.data;
  }

  async markNotificationRead(id: number): Promise<void> {
    await this.api.patch(`/api/notifications/${id}/read`);
  }

  async markAllNotificationsRead(): Promise<void> {
    await this.api.post('/api/notifications/read-all');
  }

  async dismissNotification(id: number): Promise<void> {
    await this.api.delete(`/api/notifications/${id}`);
  }

  async dismissAllNotifications(): Promise<void> {
    await this.api.delete('/api/notifications');
  }

  // ============ PUBLIC BUGS ============
  async getPublicBugs(): Promise<import('../types').PublicBugReport[]> {
    const response = await this.api.get('/api/bugs/public');
    return response.data;
  }

  async getUserAchievements(userId: number): Promise<Array<{ name: string; icon: string; tier: string; points: number; completed_at: string }>> {
    const response = await this.api.get(`/api/achievements/user/${userId}`);
    return response.data;
  }

  async voteBugReport(bugId: number): Promise<{ vote_count: number; my_vote: boolean }> {
    const response = await this.api.post(`/api/bugs/${bugId}/vote`);
    return response.data;
  }

  async unvoteBugReport(bugId: number): Promise<{ vote_count: number; my_vote: boolean }> {
    const response = await this.api.delete(`/api/bugs/${bugId}/vote`);
    return response.data;
  }

  // ============ ADMIN — LINK MANAGEMENT ============
  async getAdminGuestShares(): Promise<any[]> {
    const response = await this.api.get('/api/admin/guest-shares');
    return response.data;
  }

  async deactivateAdminGuestShare(shareId: number): Promise<void> {
    await this.api.patch(`/api/admin/guest-shares/${shareId}/deactivate`);
  }

  async getAdminGuestClaims(shareId?: number): Promise<any[]> {
    const params = shareId ? { share_id: shareId } : {};
    const response = await this.api.get('/api/admin/guest-claims', { params });
    return response.data;
  }

  async getAdminInviteLinks(): Promise<any[]> {
    const response = await this.api.get('/api/admin/invite-links');
    return response.data;
  }

  async revokeAdminInviteLink(inviteId: number): Promise<void> {
    await this.api.delete(`/api/admin/invite-links/${inviteId}`);
  }

  async confirmGuestManagementLink(shareToken: string, sessionToken: string): Promise<void> {
    const params = new URLSearchParams();
    params.append('guest_session_token', sessionToken);
    await this.api.post(`/api/guest/${shareToken}/confirm-link`, params, {
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    });
  }

  async getVersion(): Promise<{ version: string; sha: string }> {
    const response = await this.api.get('/api/version');
    return response.data;
  }

}

export const api = new ApiService();
export default api;
