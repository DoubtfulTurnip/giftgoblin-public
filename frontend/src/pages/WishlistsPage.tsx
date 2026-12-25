import { WishlistTransfer } from '../components/WishlistTransfer';
import React, { useState, useEffect, useMemo } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { Link2, ExternalLink, Gift, Plus } from 'lucide-react';
import { WishlistCardSkeleton } from '../components/Skeleton';
import { IconPicker } from '../components/IconPicker';
import { useNavigate } from 'react-router-dom';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Layout, EmptyState } from '../components/Layout';
import { Card, CardContent, Button, Input, Textarea, Modal, LoadingSpinner, Badge, Alert } from '../components/ui';
import api from '../services/api';
import { useToast } from '../context/ToastContext';
import { confettiPop } from '../utils/confetti';
import { Wishlist, UserGroup, SharedWishlist } from '../types';

export function WishlistsPage() {
  const { addToast } = useToast();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [searchParams, setSearchParams] = useSearchParams();

  const activeTab = searchParams.get('tab') === 'shared' ? 'shared' : 'mine';

  const setTab = (tab: 'mine' | 'shared') => {
    if (tab === 'mine') {
      setSearchParams({}, { replace: true });
    } else {
      setSearchParams({ tab: 'shared' }, { replace: true });
    }
  };

  // Create modal
  const showCreateModal = activeTab === 'mine' && searchParams.get('create') === '1';
  const setShowCreateModal = (open: boolean) => {
    const next = new URLSearchParams(searchParams);
    if (open) next.set('create', '1');
    else next.delete('create');
    setSearchParams(next, { replace: !open });
  };
  const [newWishlist, setNewWishlist] = useState({ name: '', description: '', icon: '📋', is_public: false, managed_for_name: '' });
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState('');

  // Selection / bulk share
  const [selectionMode, setSelectionMode] = useState(false);
  const [selectedIds, setSelectedIds] = useState<Set<number>>(new Set());
  const [groups, setGroups] = useState<UserGroup[]>([]);
  const [bulkGroupId, setBulkGroupId] = useState<number | ''>('');
  const [bulkSharing, setBulkSharing] = useState(false);
  const [bulkResult, setBulkResult] = useState<{ type: 'success' | 'error'; text: string } | null>(null);

  const [searchQuery, setSearchQuery] = useState('');
  const [filterType, setFilterType] = useState<'all' | 'public' | 'private' | 'shared'>('all');

  const { data: wishlists = [], isLoading: loadingMine } = useQuery({
    queryKey: ['wishlists'],
    queryFn: () => api.getMyWishlists(),
  });

  const { data: sharedWishlists = [], isLoading: loadingShared } = useQuery({
    queryKey: ['sharedWishlists'],
    queryFn: () => api.getSharedWishlists(),
  });

  const filteredWishlists = useMemo(() => {
    let result = wishlists;
    if (searchQuery.trim()) {
      const q = searchQuery.toLowerCase();
      result = result.filter(w =>
        w.name.toLowerCase().includes(q) ||
        (w.description || '').toLowerCase().includes(q)
      );
    }
    if (filterType === 'public') result = result.filter(w => w.is_public);
    if (filterType === 'private') result = result.filter(w => !w.is_public);
    if (filterType === 'shared') result = result.filter(w => (w.group_shares?.length ?? 0) > 0);
    return result;
  }, [wishlists, searchQuery, filterType]);

  const groupedShared = useMemo(() => {
    const groups: Record<string, SharedWishlist[]> = {};
    sharedWishlists.forEach(wishlist => {
      const owner = wishlist.owner || 'Unknown';
      if (!groups[owner]) groups[owner] = [];
      groups[owner].push(wishlist);
    });
    return Object.entries(groups).sort(([a], [b]) => a.localeCompare(b));
  }, [sharedWishlists]);

  useEffect(() => {
    if (selectionMode && groups.length === 0) {
      api.getMyGroups().then(setGroups).catch(() => {});
    }
    if (!selectionMode) {
      setSelectedIds(new Set());
      setBulkGroupId('');
      setBulkResult(null);
    }
  }, [selectionMode]);

  const toggleSelect = (id: number) => {
    setSelectedIds(prev => {
      const next = new Set(prev);
      next.has(id) ? next.delete(id) : next.add(id);
      return next;
    });
  };

  const handleBulkShare = async () => {
    if (!bulkGroupId || selectedIds.size === 0) return;
    setBulkSharing(true);
    setBulkResult(null);
    try {
      const result = await api.bulkShareWithGroup(Number(bulkGroupId), Array.from(selectedIds));
      const notFound = result.results.filter(r => r.status === 'not_found').length;
      setBulkResult({
        type: 'success',
        text: `Shared ${result.total} wishlist${result.total !== 1 ? 's' : ''} with ${result.group_name}${notFound > 0 ? ` (${notFound} skipped — not your wishlists)` : ''}.`,
      });
      queryClient.invalidateQueries({ queryKey: ['wishlists'] });
      setSelectedIds(new Set());
    } catch {
      setBulkResult({ type: 'error', text: 'Could not complete bulk share. Try again.' });
    } finally {
      setBulkSharing(false);
    }
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setCreating(true);
    setError('');
    try {
      const result = await api.createWishlist(
        newWishlist.name,
        newWishlist.description || undefined,
        newWishlist.is_public,
        newWishlist.managed_for_name || undefined,
        newWishlist.icon
      );
      confettiPop();
      setShowCreateModal(false);
      setNewWishlist({ name: '', description: '', icon: '📋', is_public: false, managed_for_name: '' });
      result?.new_achievements?.forEach((a: any) => addToast({ icon: a.icon, message: `${a.name} (+${a.points} pts)`, variant: 'achievement' }));
      const sess = JSON.parse(sessionStorage.getItem('gg_session') || '{}');
      sess.wishlists_created = (sess.wishlists_created || 0) + 1;
      sessionStorage.setItem('gg_session', JSON.stringify(sess));
      queryClient.invalidateQueries({ queryKey: ['wishlists'] });
      navigate(`/wishlists/${result.wishlist_id}`);
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to create wishlist');
    } finally {
      setCreating(false);
    }
  };

  const isLoading = activeTab === 'mine' ? loadingMine : loadingShared;

  if (isLoading) {
    return (
      <Layout>
        <div className="flex items-start justify-between gap-4 mb-6">
          <div className="h-9 w-36 rounded-lg bg-surface-overlay animate-pulse" />
          <div className="h-9 w-32 rounded-lg bg-surface-overlay animate-pulse" />
        </div>
        <div className="h-11 rounded-xl bg-surface-overlay animate-pulse mb-6" />
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {[...Array(6)].map((_, i) => <WishlistCardSkeleton key={i} />)}
        </div>
      </Layout>
    );
  }

  return (
    <Layout>
      <header className="relative isolate mb-6 overflow-hidden rounded-3xl border border-goblin-300/60 bg-goblin-50 px-5 py-6 dark:border-goblin-700/70 dark:bg-goblin-950 sm:px-8 sm:py-8">
        <Gift aria-hidden="true" strokeWidth={0.75} className="pointer-events-none absolute -bottom-10 -right-4 -z-10 h-44 w-44 -rotate-12 text-goblin-700/10 dark:text-goblin-300/15" />
        <h1 className="font-display text-3xl font-bold tracking-tight text-text-primary sm:text-4xl">Wishlists</h1>
        {activeTab === 'mine' && (
          <div className="mt-4 flex flex-wrap items-center gap-2">
            <Button className="min-h-11" onClick={() => setShowCreateModal(true)}>
              <Plus size={18} aria-hidden="true" className="mr-1.5" /> Create wishlist
            </Button>
            <WishlistTransfer />
            {wishlists.length > 0 && (
              <Button variant="secondary" className="min-h-11" onClick={() => setSelectionMode(v => !v)}>
                {selectionMode ? 'Cancel selection' : 'Select lists'}
              </Button>
            )}
          </div>
        )}
      </header>

      {/* Tab switcher */}
      <div className="flex rounded-xl border border-border bg-surface-overlay p-1 mb-6">
        <button
          onClick={() => setTab('mine')}
          className={`flex-1 py-2.5 px-4 rounded-lg text-sm font-medium transition-colors duration-150 min-h-[44px] ${
            activeTab === 'mine'
              ? 'bg-goblin-600 text-white shadow-sm'
              : 'text-text-secondary hover:text-text-primary'
          }`}
        >
          My Wishlists
        </button>
        <button
          onClick={() => setTab('shared')}
          className={`flex-1 py-2.5 px-4 rounded-lg text-sm font-medium transition-colors duration-150 min-h-[44px] ${
            activeTab === 'shared'
              ? 'bg-goblin-600 text-white shadow-sm'
              : 'text-text-secondary hover:text-text-primary'
          }`}
        >
          Shared With Me
          {sharedWishlists.length > 0 && (
            <span className={`ml-2 inline-flex items-center justify-center rounded-full text-xs px-1.5 py-0.5 min-w-[1.25rem] ${
              activeTab === 'shared'
                ? 'bg-white/20 text-white'
                : 'bg-goblin-100 dark:bg-goblin-900/40 text-goblin-700 dark:text-goblin-300'
            }`}>
              {sharedWishlists.length}
            </span>
          )}
        </button>
      </div>

      {/* ── My Wishlists tab ── */}
      {activeTab === 'mine' && (
        <>
          {wishlists.length === 0 ? (
            <Card>
              <CardContent className="py-12">
                <EmptyState
                  icon="📝"
                  title="No wishlists yet"
                  description="Create your first wishlist to start adding items you want"
                  action={
                    <Button onClick={() => setShowCreateModal(true)}>
                      Create Your First Wishlist
                    </Button>
                  }
                />
              </CardContent>
            </Card>
          ) : (
            <>
              {/* Search + filter */}
              <div className="flex flex-col sm:flex-row gap-3 mb-6">
                <div className="relative flex-1">
                  <span className="absolute left-3 top-1/2 -translate-y-1/2 text-text-muted text-sm">🔍</span>
                  <input
                    type="text"
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                    placeholder="Search wishlists…"
                    className="block w-full rounded-lg border border-border bg-surface-overlay pl-8 pr-3 py-2 text-sm text-text-primary placeholder:text-text-muted focus:border-goblin-500 focus:outline-none focus:ring-1 focus:ring-goblin-500"
                  />
                </div>
                <select
                  value={filterType}
                  onChange={(e) => setFilterType(e.target.value as typeof filterType)}
                  className="rounded-lg border border-border bg-surface-overlay px-3 py-2 text-sm text-text-primary focus:border-goblin-500 focus:outline-none focus:ring-1 focus:ring-goblin-500"
                >
                  <option value="all">All</option>
                  <option value="public">Public</option>
                  <option value="private">Private</option>
                  <option value="shared">Shared with groups</option>
                </select>
              </div>

              {filteredWishlists.length === 0 && (
                <p className="text-sm text-text-muted text-center py-12">No wishlists match your search.</p>
              )}

              <div className={`grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6 ${selectionMode ? 'pb-28' : ''}`}>
                {filteredWishlists.map((wishlist) => {
                  const isSelected = selectedIds.has(wishlist.id);
                  return (
                    <div
                      key={wishlist.id}
                      className="relative"
                      onClick={() => selectionMode ? toggleSelect(wishlist.id) : navigate(`/wishlists/${wishlist.id}`)}
                    >
                      {selectionMode && (
                        <div className="absolute top-3 left-3 z-10" onClick={e => e.stopPropagation()}>
                          <input
                            type="checkbox"
                            checked={isSelected}
                            onChange={() => toggleSelect(wishlist.id)}
                            className="w-5 h-5 rounded accent-goblin-600 cursor-pointer"
                          />
                        </div>
                      )}
                      <Card
                        className={`h-full transition-shadow cursor-pointer ${
                          selectionMode
                            ? isSelected
                              ? 'ring-2 ring-goblin-500 shadow-md'
                              : 'hover:shadow-md opacity-80'
                            : 'hover:shadow-lg'
                        }`}
                      >
                        <CardContent className="p-6">
                          <div className="flex items-start justify-between mb-4">
                            <div aria-hidden="true" className="grid h-12 w-12 place-items-center rounded-xl bg-goblin-100 text-2xl dark:bg-goblin-900">{wishlist.icon || '📋'}</div>
                            <div className="flex space-x-2">
                              {wishlist.is_public && <Badge variant="info">Public</Badge>}
                            </div>
                          </div>
                          <h3 className="text-xl font-semibold text-gray-900 dark:text-gray-100 mb-2">
                            {wishlist.name}
                          </h3>
                          {wishlist.managed_for_name && (
                            <p className="text-xs text-goblin-600 dark:text-goblin-400 font-medium mb-1">
                              👶 For {wishlist.managed_for_name}
                            </p>
                          )}
                          {wishlist.description && (
                            <p className="text-gray-600 dark:text-gray-400 text-sm mb-4 line-clamp-2">
                              {wishlist.description}
                            </p>
                          )}
                          <div className="flex items-center justify-between text-sm text-gray-500 dark:text-gray-400 mb-2">
                            <span>{wishlist.item_count || 0} items</span>
                            {!selectionMode && (
                              <span className="text-goblin-600 dark:text-goblin-400 font-medium">View →</span>
                            )}
                          </div>
                          {(wishlist.group_shares && wishlist.group_shares.length > 0 || wishlist.has_active_invite || wishlist.has_active_guest) && (
                            <div className="flex flex-wrap gap-1 mt-2 items-center">
                              {wishlist.group_shares?.slice(0, 2).map(gs => (
                                <span
                                  key={gs.group_id}
                                  className="text-xs bg-goblin-100 dark:bg-goblin-900/30 text-goblin-700 dark:text-goblin-300 border border-goblin-200 dark:border-goblin-800/30 px-2 py-0.5 rounded-full"
                                >
                                  👥 {gs.group_name}
                                </span>
                              ))}
                              {wishlist.group_shares && wishlist.group_shares.length > 2 && (
                                <span className="text-xs text-gray-400 dark:text-gray-500 px-1 py-0.5">
                                  +{wishlist.group_shares.length - 2} more
                                </span>
                              )}
                              {wishlist.has_active_invite && (
                                <span title="Has active invite link" className="text-blue-400 dark:text-blue-500">
                                  <Link2 className="h-3 w-3" />
                                </span>
                              )}
                              {wishlist.has_active_guest && (
                                <span title="Has active guest link" className="text-purple-400 dark:text-purple-500">
                                  <ExternalLink className="h-3 w-3" />
                                </span>
                              )}
                            </div>
                          )}
                        </CardContent>
                      </Card>
                    </div>
                  );
                })}
              </div>
            </>
          )}

          {/* Bulk action toolbar */}
          {selectionMode && (
            <div className="fixed bottom-0 left-0 right-0 z-40 bg-white dark:bg-gray-900 border-t border-gray-200 dark:border-gray-700 shadow-xl px-4 py-3">
              <div className="max-w-5xl mx-auto flex flex-wrap items-center gap-3">
                <span className="text-sm font-medium text-gray-700 dark:text-gray-300">
                  {selectedIds.size} selected
                </span>
                <button
                  onClick={() =>
                    setSelectedIds(
                      selectedIds.size === wishlists.length
                        ? new Set()
                        : new Set(wishlists.map(w => w.id))
                    )
                  }
                  className="text-xs text-blue-600 dark:text-blue-400 underline"
                >
                  {selectedIds.size === wishlists.length ? 'Deselect All' : 'Select All'}
                </button>

                <div className="flex-1 flex items-center gap-2 ml-auto">
                  <select
                    value={bulkGroupId}
                    onChange={e => setBulkGroupId(Number(e.target.value) || '')}
                    className="text-sm rounded-lg border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-800 text-gray-900 dark:text-gray-100 px-3 py-1.5"
                  >
                    <option value="">Share with group…</option>
                    {groups.map(g => (
                      <option key={g.id} value={g.id}>{g.name} ({g.member_count})</option>
                    ))}
                  </select>
                  <Button
                    disabled={selectedIds.size === 0 || !bulkGroupId || bulkSharing}
                    onClick={handleBulkShare}
                    loading={bulkSharing}
                  >
                    Share
                  </Button>
                </div>

                {bulkResult && (
                  <p className={`w-full text-sm ${bulkResult.type === 'success' ? 'text-green-600 dark:text-green-400' : 'text-red-600 dark:text-red-400'}`}>
                    {bulkResult.text}
                  </p>
                )}
              </div>
            </div>
          )}
        </>
      )}

      {/* ── Shared With Me tab ── */}
      {activeTab === 'shared' && (
        <>
          {sharedWishlists.length === 0 ? (
            <Card>
              <CardContent className="py-12">
                <EmptyState
                  icon="👥"
                  title="No shared wishlists"
                  description="When someone shares their wishlist with you, it will appear here. You'll be able to view their items and mark them as purchased!"
                />
              </CardContent>
            </Card>
          ) : (
            <div className="space-y-8">
              {groupedShared.map(([ownerName, ownerWishlists]) => (
                <div key={ownerName}>
                  <h2 className="font-display text-lg font-semibold text-text-primary mb-4 flex items-center gap-2">
                    <span className="text-xl">🎁</span>
                    {ownerName}'s Wishlists
                  </h2>
                  <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
                    {ownerWishlists.map((wishlist) => (
                      <Link key={wishlist.id} to={`/wishlists/${wishlist.id}`}>
                        <Card className="h-full hover:shadow-lg transition-shadow cursor-pointer">
                          <CardContent className="p-6">
                            <div className="flex items-start justify-between mb-4">
                              <div className="text-4xl">{wishlist.icon || '🎁'}</div>
                              {wishlist.permission_level === 'manager'
                                ? <Badge variant="info">⚙ Manager</Badge>
                                : wishlist.permission_level === 'editor'
                                  ? <Badge variant="success">✏ Editor</Badge>
                                  : <Badge variant="default">👁 Viewer</Badge>}
                            </div>
                            <h3 className="text-xl font-semibold text-gray-900 dark:text-gray-100 mb-2">
                              {wishlist.name}
                            </h3>
                            {wishlist.managed_for_name && (
                              <p className="text-xs text-goblin-600 dark:text-goblin-400 font-medium mb-1">
                                👶 For {wishlist.managed_for_name}
                              </p>
                            )}
                            {wishlist.description && (
                              <p className="text-gray-500 dark:text-gray-400 text-sm mb-4 line-clamp-2">
                                {wishlist.description}
                              </p>
                            )}
                            <div className="flex items-center justify-between text-sm">
                              <span className="text-gray-500 dark:text-gray-400">
                                Shared {new Date(wishlist.shared_at).toLocaleDateString()}
                              </span>
                              <span className="text-goblin-600 dark:text-goblin-400 font-medium">View →</span>
                            </div>
                          </CardContent>
                        </Card>
                      </Link>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          )}
        </>
      )}

      {/* Create Modal */}
      <Modal
        isOpen={showCreateModal}
        onClose={() => setShowCreateModal(false)}
        title="Create New Wishlist"
      >
        {error && (
          <Alert variant="error" className="mb-4">
            {error}
          </Alert>
        )}
        <form onSubmit={handleCreate} className="space-y-4">
          <Input
            label="Wishlist Name"
            value={newWishlist.name}
            onChange={(e) => setNewWishlist({ ...newWishlist, name: e.target.value })}
            required
            placeholder="Birthday Wishlist"
          />
          <Textarea
            label="Description (optional)"
            value={newWishlist.description}
            onChange={(e) => setNewWishlist({ ...newWishlist, description: e.target.value })}
            placeholder="Items I'd love to receive for my birthday"
            rows={3}
          />
          <div>
            <label className="block text-xs font-medium uppercase tracking-wide text-text-secondary mb-2">Icon</label>
            <IconPicker value={newWishlist.icon} onChange={(icon) => setNewWishlist({ ...newWishlist, icon })} />
          </div>
          <Input
            label="This wishlist is for (optional)"
            value={newWishlist.managed_for_name}
            onChange={(e) => setNewWishlist({ ...newWishlist, managed_for_name: e.target.value })}
            placeholder="e.g. Emma, age 8"
            maxLength={100}
          />
          <label className="flex items-start space-x-2 cursor-pointer">
            <input
              type="checkbox"
              checked={newWishlist.is_public}
              onChange={(e) => setNewWishlist({ ...newWishlist, is_public: e.target.checked })}
              className="mt-0.5 rounded border-gray-300 text-goblin-600 focus:ring-goblin-500"
            />
            <div>
              <span className="text-sm font-medium text-gray-900 dark:text-gray-100">Share with all my groups</span>
              <p className="text-xs text-gray-500 dark:text-gray-400">Everyone in your groups will be able to see this wishlist. Leave unticked to keep it private — you can share it with specific groups later.</p>
            </div>
          </label>
          <div className="flex space-x-3 pt-4">
            <Button type="submit" loading={creating} className="flex-1">
              Create Wishlist
            </Button>
            <Button
              type="button"
              variant="secondary"
              onClick={() => setShowCreateModal(false)}
            >
              Cancel
            </Button>
          </div>
        </form>
      </Modal>
    </Layout>
  );
}
