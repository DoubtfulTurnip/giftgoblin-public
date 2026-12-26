import { publicOrigin } from '../utils/serverConnection';
import { WishlistTransfer } from '../components/WishlistTransfer';
import React, { useEffect, useRef, useState } from 'react';
import { PriceHistoryChart } from '../components/PriceHistoryChart';
import { ItemCardSkeleton } from '../components/Skeleton';
import { IconPicker } from '../components/IconPicker';
import { useParams, useNavigate, useLocation, Link } from 'react-router-dom';
import { displayPrice } from '../utils/currency';
import { useQueryClient } from '@tanstack/react-query';
import { Link2 } from 'lucide-react';
import { Layout, PageHeader } from '../components/Layout';
import {
  Card,
  CardContent,
  Button,
  Input,
  Textarea,
  Select,
  Modal,
  ConfirmModal,
  LoadingSpinner,
  Badge,
  Alert,
} from '../components/ui';
import api from '../services/api';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { confettiPop } from '../utils/confetti';
import { RESERVATION_DAYS, formatExpiry, reservedMessage } from '../utils/reservations';
import { MarkBoughtModal } from '../components/MarkBoughtModal';
import { Wishlist, WishlistInvite, UserGroup } from '../types';

const priorityOptions = [
  { value: 1, label: 'Low' },
  { value: 2, label: 'Medium' },
  { value: 3, label: 'High' },
  { value: 4, label: 'Must Have' },
];

const TOP_CURRENCIES = ['USD', 'GBP', 'EUR', 'NZD', 'AUD', 'CAD', 'JPY', 'CHF', 'SGD', 'HKD'];
const ALL_CURRENCIES = [
  'AED','AFN','ALL','AMD','ANG','AOA','ARS','AWG','AZN','BAM','BBD','BDT','BGN','BHD',
  'BMD','BND','BOB','BRL','BSD','BTN','BWP','BYN','BZD','CDF','CLP','CNY','COP','CRC',
  'CUP','CVE','CZK','DJF','DKK','DOP','DZD','EGP','ERN','ETB','FJD','FKP','GEL','GHS',
  'GIP','GMD','GNF','GTQ','GYD','HNL','HRK','HTG','HUF','IDR','ILS','INR','IQD','IRR',
  'ISK','JMD','JOD','KES','KGS','KHR','KMF','KPW','KRW','KWD','KYD','KZT','LAK','LBP',
  'LKR','LRD','LSL','LYD','MAD','MDL','MGA','MKD','MMK','MNT','MOP','MRU','MUR','MVR',
  'MWK','MXN','MYR','MZN','NAD','NGN','NIO','NOK','NPR','OMR','PAB','PEN','PGK','PHP',
  'PKR','PLN','PYG','QAR','RON','RSD','RUB','RWF','SAR','SBD','SCR','SDG','SEK','SHP',
  'SLL','SOS','SRD','STN','SYP','SZL','THB','TJS','TMT','TND','TOP','TRY','TTD','TWD',
  'TZS','UAH','UGX','UYU','UZS','VES','VND','VUV','WST','XAF','XCD','XOF','XPF','YER',
  'ZAR','ZMW','ZWL',
].filter(c => !TOP_CURRENCIES.includes(c)).sort();

function CurrencySelect({ value, onChange, preferredCurrency, className }: {
  value: string;
  onChange: (val: string) => void;
  preferredCurrency?: string;
  className?: string;
}) {
  const pinned = preferredCurrency && !TOP_CURRENCIES.includes(preferredCurrency)
    ? [preferredCurrency, ...TOP_CURRENCIES]
    : TOP_CURRENCIES;
  return (
    <select
      value={value}
      onChange={(e) => onChange(e.target.value)}
      className={`block w-full rounded-lg border border-gray-300 bg-white px-3 py-2 text-gray-900 shadow-sm focus:border-goblin-500 focus:outline-none focus:ring-1 focus:ring-goblin-500 dark:border-gray-600 dark:bg-gray-800 dark:text-gray-100 dark:focus:border-goblin-400 dark:focus:ring-goblin-400 text-sm ${className || ''}`}
    >
      <optgroup label="Common">
        {pinned.map(c => <option key={c} value={c}>{c}</option>)}
      </optgroup>
      <optgroup label="All currencies">
        {ALL_CURRENCIES.map(c => <option key={c} value={c}>{c}</option>)}
      </optgroup>
    </select>
  );
}

export function WishlistDetailPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const location = useLocation();
  const queryClient = useQueryClient();
  const { user } = useAuth();
  const { addToast } = useToast();

  // Context-aware back navigation (e.g. coming from a group's wishlists tab)
  const searchParams = new URLSearchParams(location.search);
  const fromGroupId = searchParams.get('groupId');
  const backLink = fromGroupId ? `/groups?selected=${fromGroupId}` : '/wishlists';
  const backLabel = fromGroupId ? 'Group' : 'My wishlists';
  const [wishlist, setWishlist] = useState<Wishlist | null>(null);
  const [loading, setLoading] = useState(true);
  const [flashItemId, setFlashItemId] = useState<number | null>(null);
  const [showAddItem, setShowAddItem] = useState(false);
  const [showEditWishlist, setShowEditWishlist] = useState(false);
  const [showShareModal, setShowShareModal] = useState(false);
  const [showEditItem, setShowEditItem] = useState(false);
  const [editItem, setEditItem] = useState<any>(null);
  const [editFetching, setEditFetching] = useState(false);
  const [editFetchError, setEditFetchError] = useState('');
  const [newItem, setNewItem] = useState({
    title: '',
    description: '',
    url: '',
    price: '',
    currency: '',
    priority: 3,
    notes: '',
    image_url: '',
    item_type: 'regular' as 'regular' | 'money_goal' | 'voucher',
    goal_amount: '',
    hide_goal_progress: true,
    contribution_end_date: '',
    cap_at_goal: false,
  });
  const [contributeItem, setContributeItem] = useState<any>(null);
  const [contributeAmount, setContributeAmount] = useState('');
  const [contributeMessage, setContributeMessage] = useState('');
  const [contributeAnonymous, setContributeAnonymous] = useState(false);
  const [contributeSaving, setContributeSaving] = useState(false);
  const [editWishlist, setEditWishlist] = useState({ name: '', description: '', icon: '📋', is_public: false, managed_for_name: '' });
  const [inviteCanEdit, setInviteCanEdit] = useState(false);
  const [invites, setInvites] = useState<WishlistInvite[]>([]);
  const [latestInviteUrl, setLatestInviteUrl] = useState('');
  // Group sharing
  const [shareTab, setShareTab] = useState<'people' | 'link' | 'group' | 'guest'>('people');
  const [groups, setGroups] = useState<UserGroup[]>([]);
  const [selectedGroupId, setSelectedGroupId] = useState<number | ''>('');
  const [groupShareMsg, setGroupShareMsg] = useState({ type: '', text: '' });
  const [groupSharing, setGroupSharing] = useState(false);
  // Guest share (public link — no login required)
  const [guestShares, setGuestShares] = useState<Array<{ id: number; token: string; label?: string; guest_url: string; created_at: string; is_active: boolean; claim_count?: number }>>([]);
  const [guestShareToDeactivate, setGuestShareToDeactivate] = useState<number | null>(null);
  const guestLabelRef = useRef<HTMLInputElement>(null);
  const [guestShareLabel, setGuestShareLabel] = useState('');
  const [guestShareCreating, setGuestShareCreating] = useState(false);
  const [latestGuestShareUrl, setLatestGuestShareUrl] = useState('');
  const [saving, setSaving] = useState(false);
  // Collaborators
  const [collaborators, setCollaborators] = useState<import('../types').WishlistCollaborator[]>([]);
  const [collabLoading, setCollabLoading] = useState(false);
  const [addCollabUsername, setAddCollabUsername] = useState('');
  const [addCollabPermission, setAddCollabPermission] = useState<import('../types').PermissionLevel>('viewer');
  const [addCollabError, setAddCollabError] = useState('');
  const [addCollabSaving, setAddCollabSaving] = useState(false);
  const [pendingUnshare, setPendingUnshare] = useState(false);
  const [fetching, setFetching] = useState(false);
  const [fetchError, setFetchError] = useState('');
  const [fetchMessage, setFetchMessage] = useState('');
  const [editFetchMessage, setEditFetchMessage] = useState('');
  const fetchTimersRef = useRef<ReturnType<typeof setTimeout>[]>([]);
  const editFetchTimersRef = useRef<ReturnType<typeof setTimeout>[]>([]);
  const [error, setError] = useState('');
  const [watchedItems, setWatchedItems] = useState<Set<number>>(new Set());
  // Price history chart modal
  const [priceHistoryItem, setPriceHistoryItem] = useState<{ id: number; title: string; currency: string } | null>(null);
  const [priceHistory, setPriceHistory] = useState<{ currency: string; history: Array<{ price: number; recorded_at: string }> } | null>(null);
  const [priceHistoryLoading, setPriceHistoryLoading] = useState(false);
  // Item detail view
  const [detailItem, setDetailItem] = useState<any>(null);
  const [markBoughtItem, setMarkBoughtItem] = useState<any>(null);
  // Unshare from group
  const [removingGroupId, setRemovingGroupId] = useState<number | null>(null);
  const [deleteConfirmItem, setDeleteConfirmItem] = useState<{ id: number; title: string } | null>(null);
  const [confirmDialog, setConfirmDialog] = useState<{
    isOpen: boolean; title: string; message: string; confirmLabel: string; onConfirm: () => void;
  }>({ isOpen: false, title: '', message: '', confirmLabel: 'Confirm', onConfirm: () => {} });
  const closeConfirm = () => setConfirmDialog(d => ({ ...d, isOpen: false }));
  const [openOverflowId, setOpenOverflowId] = useState<number | null>(null);
  // View/sort controls (must be declared here before any early returns)
  type SortKey = 'default' | 'price_asc' | 'price_desc' | 'priority' | 'title' | 'currency';
  const [viewMode, setViewMode] = useState<'grid' | 'table'>(() =>
    (localStorage.getItem('gg_view_mode') as 'grid' | 'table') || 'grid'
  );
  const [sortKey, setSortKey] = useState<SortKey>('default');
  const [showMoreFields, setShowMoreFields] = useState(false);

  useEffect(() => {
    fetchWishlist();
  }, [id]);

  const linkedItemParam = searchParams.get('item');
  useEffect(() => {
    if (!wishlist || !linkedItemParam) return;
    const itemId = parseInt(linkedItemParam, 10);
    if (!Number.isFinite(itemId)) return;
    const el = document.querySelector<HTMLElement>(`[data-item-id="${itemId}"]`);
    if (!el) return;
    el.scrollIntoView({ behavior: 'smooth', block: 'center' });
    setFlashItemId(itemId);
    const timer = setTimeout(() => setFlashItemId(null), 3500);
    return () => clearTimeout(timer);
  }, [wishlist, linkedItemParam]);

  // Pre-fill currency from user's preferred currency when opening Add Item modal
  useEffect(() => {
    if (showAddItem) {
      setNewItem(prev => ({ ...prev, currency: prev.currency || user?.preferred_currency || '' }));
    }
  }, [showAddItem]);

  useEffect(() => {
    if (showShareModal && wishlist?.is_owner) {
      fetchInvites();
      api.getMyGroups().then(setGroups).catch(() => {});
      api.getGuestShares(parseInt(id!)).then(setGuestShares).catch(() => {});
      setCollabLoading(true);
      api.getCollaborators(parseInt(id!)).then(setCollaborators).catch(() => {}).finally(() => setCollabLoading(false));
    }
  }, [showShareModal, wishlist?.is_owner]);

  // Auto-expand "More details" when URL fetch populates hidden fields
  useEffect(() => {
    if (newItem.price || newItem.description || newItem.notes) {
      setShowMoreFields(true);
    }
  }, [newItem.price, newItem.description, newItem.notes]);

  // Close overflow menu on any outside click
  useEffect(() => {
    if (!openOverflowId) return;
    const handleClick = () => setOpenOverflowId(null);
    document.addEventListener('click', handleClick);
    return () => document.removeEventListener('click', handleClick);
  }, [openOverflowId]);

  const fetchWishlist = async () => {
    try {
      const data = await api.getWishlist(parseInt(id!));
      setWishlist(data);
      setEditWishlist({
        name: data.name,
        description: data.description || '',
        icon: data.icon || '📋',
        is_public: data.is_public,
        managed_for_name: (data as any).managed_for_name || '',
      });
      // Initialise watch state from item data
      const watched = new Set<number>();
      (data.items || []).forEach(item => { if (item.is_watched) watched.add(item.id); });
      setWatchedItems(watched);
    } catch (error) {
      console.error('Failed to fetch wishlist:', error);
      setWishlist(null);
    } finally {
      setLoading(false);
    }
  };

  const fetchInvites = async () => {
    if (!wishlist?.is_owner && !id) return;

    try {
      const data = await api.listWishlistInvites(parseInt(id!));
      setInvites(data);
    } catch (error) {
      console.error('Failed to fetch invites:', error);
    }
  };

  const handleFetchUrl = async () => {
    if (!newItem.url) return;
    setFetching(true);
    setFetchError('');
    setFetchMessage('Fetching details...');

    fetchTimersRef.current.forEach(clearTimeout);
    fetchTimersRef.current = [
      setTimeout(() => setFetchMessage('Trying browser automation…'), 8000),
      setTimeout(() => setFetchMessage('Using AI browser automation — this can take 2–3 minutes for complex pages…'), 20000),
    ];

    let pollInterval: ReturnType<typeof setInterval> | null = null;
    const cleanup = () => {
      fetchTimersRef.current.forEach(clearTimeout);
      fetchTimersRef.current = [];
      if (pollInterval) clearInterval(pollInterval);
      setFetchMessage('');
      setFetching(false);
    };

    try {
      const { job_id } = await api.fetchUrlMetadata(newItem.url);
      const pollStart = Date.now();
      pollInterval = setInterval(async () => {
        if (Date.now() - pollStart > 300000) {
          cleanup();
          setFetchError('timeout');
          return;
        }
        try {
          const { status, result, detail } = await api.fetchUrlStatus(job_id);
          if (status === 'done') {
            cleanup();
            if (result?.title || result?.price) {
              setNewItem(prev => ({
                ...prev,
                title: prev.title || result.title || '',
                description: prev.description || result.description || '',
                price: prev.price || (result.price != null ? String(result.price) : ''),
                currency: prev.currency || result.currency || '',
                image_url: prev.image_url || result.image_url || '',
              }));
              setFetchError('✓ Details fetched successfully.');
            } else {
              setFetchError('No details found. Try filling in manually.');
            }
          } else if (status === 'error') {
            cleanup();
            const errDetail = detail ?? '';
            if (errDetail.toLowerCase().includes('bot protection') || errDetail.toLowerCase().includes('bot_protected')) {
              setFetchError('bot_protected');
            } else if (errDetail.includes('404') || errDetail.includes('no longer exists')) {
              setFetchError('not_found');
            } else {
              setFetchError(errDetail || 'Could not fetch details from that URL.');
            }
          }
        } catch {
          // transient poll error — keep trying
        }
      }, 2000);
    } catch (err: any) {
      cleanup();
      setFetchError(err.response?.data?.detail || 'Could not fetch details from that URL.');
    }
  };

  const handleOpenEditItem = (item: any) => {
    setEditItem({ ...item, price: item.price != null ? String(item.price) : '' });
    setEditFetchError('');
    setShowEditItem(true);
  };

  const handleEditFetchUrl = async () => {
    if (!editItem?.url) return;
    setEditFetching(true);
    setEditFetchError('');
    setEditFetchMessage('Fetching details...');

    editFetchTimersRef.current.forEach(clearTimeout);
    editFetchTimersRef.current = [
      setTimeout(() => setEditFetchMessage('Trying browser automation…'), 8000),
      setTimeout(() => setEditFetchMessage('Using AI browser automation — this can take 2–3 minutes for complex pages…'), 20000),
    ];

    let pollInterval: ReturnType<typeof setInterval> | null = null;
    const cleanup = () => {
      editFetchTimersRef.current.forEach(clearTimeout);
      editFetchTimersRef.current = [];
      if (pollInterval) clearInterval(pollInterval);
      setEditFetchMessage('');
      setEditFetching(false);
    };

    try {
      const { job_id } = await api.fetchUrlMetadata(editItem.url);
      const pollStart = Date.now();
      pollInterval = setInterval(async () => {
        if (Date.now() - pollStart > 300000) {
          cleanup();
          setEditFetchError('timeout');
          return;
        }
        try {
          const { status, result, detail } = await api.fetchUrlStatus(job_id);
          if (status === 'done') {
            cleanup();
            if (result?.title || result?.price) {
              setEditItem((prev: any) => ({
                ...prev,
                title: result.title || prev.title,
                description: result.description || prev.description,
                price: result.price != null ? String(result.price) : prev.price,
                currency: result.currency || prev.currency,
                image_url: prev.image_url || result.image_url || '',
              }));
              setEditFetchError('✓ Details fetched successfully.');
            } else {
              setEditFetchError('No details found. Try filling in manually.');
            }
          } else if (status === 'error') {
            cleanup();
            const errDetail = detail ?? '';
            if (errDetail.toLowerCase().includes('bot protection') || errDetail.toLowerCase().includes('bot_protected')) {
              setEditFetchError('bot_protected');
            } else if (errDetail.includes('404') || errDetail.includes('no longer exists')) {
              setEditFetchError('not_found');
            } else {
              setEditFetchError(errDetail || 'Could not fetch details from that URL.');
            }
          }
        } catch {
          // transient poll error — keep trying
        }
      }, 2000);
    } catch (err: any) {
      cleanup();
      setEditFetchError(err.response?.data?.detail || 'Could not fetch details from that URL.');
    }
  };

  const handleSaveEditItem = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editItem) return;
    setSaving(true);
    setError('');
    try {
      await api.updateItem(editItem.id, {
        title: editItem.title,
        description: editItem.description || undefined,
        url: editItem.item_type !== 'money_goal' ? (editItem.url || undefined) : undefined,
        price: editItem.item_type !== 'money_goal' && editItem.price ? parseFloat(editItem.price) : undefined,
        currency: editItem.currency || undefined,
        priority: editItem.priority,
        notes: editItem.notes || undefined,
        item_type: editItem.item_type || 'regular',
        goal_amount: editItem.item_type === 'money_goal' && editItem.goal_amount ? parseFloat(editItem.goal_amount) : undefined,
        hide_goal_progress: editItem.item_type === 'money_goal' ? editItem.hide_goal_progress : undefined,
        contribution_end_date: editItem.item_type === 'money_goal' ? (editItem.contribution_end_date || null) : null,
        cap_at_goal: editItem.item_type === 'money_goal' ? (editItem.cap_at_goal ?? false) : false,
      });
      setShowEditItem(false);
      setEditItem(null);
      fetchWishlist();
      addToast({ icon: '✓', message: 'Item updated', label: '' });
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to update item');
    } finally {
      setSaving(false);
    }
  };

  const handleAddItem = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError('');

    try {
      const result = await api.createItem({
        wishlist_id: parseInt(id!),
        title: newItem.title,
        description: newItem.description || undefined,
        url: newItem.item_type !== 'money_goal' ? (newItem.url || undefined) : undefined,
        price: newItem.item_type !== 'money_goal' && newItem.price ? parseFloat(newItem.price.trim()) : undefined,
        currency: newItem.currency || undefined,
        priority: newItem.priority,
        notes: newItem.notes || undefined,
        item_type: newItem.item_type,
        goal_amount: newItem.item_type === 'money_goal' && newItem.goal_amount ? parseFloat(newItem.goal_amount) : undefined,
        hide_goal_progress: newItem.item_type === 'money_goal' ? newItem.hide_goal_progress : undefined,
        contribution_end_date: newItem.item_type === 'money_goal' ? (newItem.contribution_end_date || null) : null,
        cap_at_goal: newItem.item_type === 'money_goal' ? (newItem.cap_at_goal ?? false) : false,
      });
      confettiPop();
      setShowAddItem(false);
      setShowMoreFields(false);
      setNewItem({ title: '', description: '', url: '', price: '', currency: user?.preferred_currency || '', priority: 3, notes: '', image_url: '', item_type: 'regular', goal_amount: '', hide_goal_progress: true, contribution_end_date: '', cap_at_goal: false });
      fetchWishlist();
      addToast({ icon: '✓', message: 'Item added', label: '' });
      result?.new_achievements?.forEach((a: any) => addToast({ icon: a.icon, message: `${a.name} (+${a.points} pts)`, variant: 'achievement' }));
      const sess = JSON.parse(sessionStorage.getItem('gg_session') || '{}');
      sess.items_added = (sess.items_added || 0) + 1;
      sessionStorage.setItem('gg_session', JSON.stringify(sess));
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to add item');
    } finally {
      setSaving(false);
    }
  };

  const handleUpdateWishlist = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError('');

    try {
      await api.updateWishlist(
        parseInt(id!),
        editWishlist.name,
        editWishlist.description || undefined,
        editWishlist.is_public,
        editWishlist.managed_for_name || '',
        editWishlist.icon
      );
      // Optimistic update — reflect changes immediately without a round-trip
      setWishlist(prev => prev ? {
        ...prev,
        name: editWishlist.name,
        description: editWishlist.description,
        icon: editWishlist.icon,
        is_public: editWishlist.is_public,
        managed_for_name: editWishlist.managed_for_name,
      } : prev);
      setShowEditWishlist(false);
      setPendingUnshare(false);
      addToast({ icon: '✓', message: 'Wishlist updated', label: '' });
      queryClient.invalidateQueries({ queryKey: ['wishlists'] });
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to update wishlist');
    } finally {
      setSaving(false);
    }
  };

  const handleDeleteWishlist = async () => {

    try {
      await api.deleteWishlist(parseInt(id!));
      queryClient.invalidateQueries({ queryKey: ['wishlists'] });
      navigate('/wishlists');
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to delete wishlist');
    }
  };

  const handleDeleteItem = async (itemId: number) => {
    try {
      await api.deleteItem(itemId);
      setDeleteConfirmItem(null);
      fetchWishlist();
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to delete item');
    }
  };

  const handleToggleWatch = async (itemId: number) => {
    const isWatching = watchedItems.has(itemId);
    try {
      if (isWatching) {
        await api.unwatchItem(itemId);
        setWatchedItems(prev => { const s = new Set(prev); s.delete(itemId); return s; });
        addToast({ icon: '🔕', message: 'Price tracking disabled', label: '' });
      } else {
        await api.watchItem(itemId);
        setWatchedItems(prev => new Set([...prev, itemId]));
        addToast({ icon: '🔔', message: "Price tracking enabled — we'll email you if the price drops", label: '' });
      }
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to update watch status');
    }
  };

  const handleShowPriceHistory = async (item: { id: number; title: string; currency: string }) => {
    setPriceHistoryItem(item);
    setPriceHistory(null);
    setPriceHistoryLoading(true);
    try {
      const data = await api.getPriceHistory(item.id);
      setPriceHistory(data);
    } catch {
      setPriceHistory({ currency: item.currency, history: [] });
    } finally {
      setPriceHistoryLoading(false);
    }
  };

  const handlePurchase = async (itemId: number) => {
    try {
      await api.purchaseItem(itemId);
      confettiPop();
      fetchWishlist();
      addToast({ icon: '🎁', message: 'Marked as purchased', label: '' });
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to mark as purchased');
    }
  };

  const handleUnpurchase = async (itemId: number) => {
    try {
      await api.unpurchaseItem(itemId);
      fetchWishlist();
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to unmark purchase');
    }
  };

  const handleReserve = async (itemId: number) => {
    try {
      const result = await api.reserveItem(itemId);
      fetchWishlist();
      addToast({ icon: '🔒', message: reservedMessage(result?.expires_at), label: '', duration: 9000 });
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to reserve item');
    }
  };

  const handleBoughtBySelf = async (item: { id: number }) => {
    try {
      const result = await api.markItemBought(item.id, { bySelf: true });
      confettiPop();
      fetchWishlist();
      addToast({ icon: '🎁', message: 'Marked as bought by you', label: '' });
      result?.new_achievements?.forEach((a: any) => addToast({ icon: a.icon, message: `${a.name} (+${a.points} pts)`, variant: 'achievement' }));
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to mark as bought');
    }
  };

  const handleUnreserve = async (itemId: number) => {
    try {
      await api.unreserveItem(itemId);
      fetchWishlist();
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to cancel reservation');
    }
  };

  // If the item has notes (e.g. size/color preferences), make the buyer
  // acknowledge them before reserving/buying instead of letting the action fire blind.
  const withNotesConfirm = (item: { notes?: string }, action: () => void, confirmLabel: string) => {
    if (item.notes) {
      setConfirmDialog({
        isOpen: true,
        title: 'Check the notes before you continue',
        message: `The list owner left a note: "${item.notes}"`,
        confirmLabel,
        onConfirm: () => { closeConfirm(); action(); },
      });
    } else {
      action();
    }
  };

  const handleContribute = async () => {
    if (!contributeItem || !contributeAmount) return;
    const amount = parseFloat(contributeAmount);
    if (isNaN(amount) || amount <= 0) return;
    setContributeSaving(true);
    try {
      await api.contributeToItem(contributeItem.id, amount, contributeMessage || undefined, contributeAnonymous);
      confettiPop();
      setContributeItem(null);
      setContributeAmount('');
      setContributeMessage('');
      setContributeAnonymous(false);
      fetchWishlist();
      addToast({ icon: '💰', message: 'Contribution added', label: '' });
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to add contribution');
    } finally {
      setContributeSaving(false);
    }
  };

  const handleRemoveContribution = async (itemId: number, contributionId: number) => {
    try {
      await api.removeContribution(itemId, contributionId);
      fetchWishlist();
      addToast({ icon: '✓', message: 'Contribution removed', label: '' });
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to remove contribution');
    }
  };

  /** Safely extract a string message from an API error (handles Pydantic array details). */
  const collabErrMsg = (err: any, fallback: string): string => {
    const detail = err?.response?.data?.detail;
    if (!detail) return fallback;
    if (typeof detail === 'string') return detail;
    if (Array.isArray(detail)) return detail.map((e: any) => e.msg || String(e)).join('; ');
    return fallback;
  };

  const handleAddCollaborator = async () => {
    if (!addCollabUsername.trim()) return;
    setAddCollabSaving(true);
    setAddCollabError('');
    try {
      const collab = await api.addCollaborator(parseInt(id!), addCollabUsername.trim(), addCollabPermission);
      setCollaborators(prev => [...prev, collab]);
      setAddCollabUsername('');
      addToast({ icon: '👤', message: `${collab.username} added as ${addCollabPermission}`, label: '' });
    } catch (err: any) {
      setAddCollabError(collabErrMsg(err, 'Could not add collaborator'));
    } finally {
      setAddCollabSaving(false);
    }
  };

  const handleUpdateCollaborator = async (userId: number, newPerm: import('../types').PermissionLevel) => {
    try {
      await api.updateCollaboratorPermission(parseInt(id!), userId, newPerm);
      setCollaborators(prev => prev.map(c => c.user_id === userId ? { ...c, permission_level: newPerm } : c));
    } catch (err: any) {
      addToast({ icon: '⚠', message: collabErrMsg(err, 'Failed to update permission'), label: '' });
    }
  };

  const handleRemoveCollaborator = async (userId: number, username: string) => {
    try {
      await api.removeCollaborator(parseInt(id!), userId);
      setCollaborators(prev => prev.filter(c => c.user_id !== userId));
      addToast({ icon: '👤', message: `${username} removed`, label: '' });
    } catch (err: any) {
      addToast({ icon: '⚠', message: collabErrMsg(err, 'Failed to remove collaborator'), label: '' });
    }
  };

  const handleShare = async () => {
    try {
      const invite = await api.createWishlistInvite(parseInt(id!), inviteCanEdit);
      setLatestInviteUrl(invite.invite_url);
      await fetchInvites();
      addToast({ icon: '🔗', message: 'Invite link created', label: '' });
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to create invite');
    }
  };

  const handleCopyInvite = async (inviteUrl: string) => {
    try {
      await navigator.clipboard.writeText(inviteUrl);
      addToast({ icon: '📋', message: 'Invite link copied', label: '' });
    } catch (error) {
      setError('Failed to copy invite link');
    }
  };

  const handleRevokeInvite = async (inviteId: number) => {
    try {
      await api.revokeWishlistInvite(parseInt(id!), inviteId);
      await fetchInvites();
      addToast({ icon: '✓', message: 'Invite revoked', label: '' });
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to revoke invite');
    }
  };

  const handleCreateGuestShare = async () => {
    setGuestShareCreating(true);
    try {
      const share = await api.createGuestShare(parseInt(id!), guestShareLabel || undefined);
      const fullUrl = `${publicOrigin()}${share.guest_url}`;
      setLatestGuestShareUrl(fullUrl);
      setGuestShareLabel('');
      setGuestShares(prev => [{ ...share, guest_url: fullUrl }, ...prev]);
    } catch {
      setError('Failed to create link');
    } finally {
      setGuestShareCreating(false);
    }
  };

  const handleDeactivateGuestShare = async (shareId: number) => {
    try {
      await api.deactivateGuestShare(parseInt(id!), shareId);
      setGuestShares(prev => prev.map(s => s.id === shareId ? { ...s, is_active: false } : s));
    } catch {
      setError('Failed to deactivate link');
    } finally {
      setGuestShareToDeactivate(null);
    }
  };

  const handleCopyGuestShare = async (url: string) => {
    try {
      await navigator.clipboard.writeText(url);
      addToast({ icon: '📋', message: 'Link copied', label: '' });
    } catch {
      setError('Failed to copy link');
    }
  };

  const handleShareWithGroup = async () => {
    if (!selectedGroupId) return;
    setGroupSharing(true);
    setGroupShareMsg({ type: '', text: '' });
    try {
      const result = await api.shareWishlistWithGroup(parseInt(id!), Number(selectedGroupId));
      setGroupShareMsg({ type: 'success', text: result.message });
      setSelectedGroupId('');
      // Refresh wishlist to get updated group_shares
      await fetchWishlist();
    } catch (err: any) {
      setGroupShareMsg({ type: 'error', text: err.response?.data?.detail || 'Failed to share with group' });
    } finally {
      setGroupSharing(false);
    }
  };

  const handleUnshareFromGroup = async (groupId: number, groupName: string) => {
    setRemovingGroupId(groupId);
    try {
      const result = await api.unshareWishlistFromGroup(parseInt(id!), groupId);
      setGroupShareMsg({ type: 'success', text: result.message });
      await fetchWishlist();
    } catch (err: any) {
      setGroupShareMsg({ type: 'error', text: err.response?.data?.detail || 'Failed to remove from group' });
    } finally {
      setRemovingGroupId(null);
    }
  };

  if (loading) {
    return (
      <Layout>
        <div className="h-4 w-28 rounded bg-surface-overlay animate-pulse mb-6" />
        <div className="flex items-start justify-between gap-4 mb-10">
          <div>
            <div className="h-9 w-48 rounded-lg bg-surface-overlay animate-pulse mb-2" />
            <div className="h-4 w-64 rounded bg-surface-overlay animate-pulse" />
          </div>
          <div className="h-9 w-28 rounded-lg bg-surface-overlay animate-pulse" />
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {[...Array(6)].map((_, i) => <ItemCardSkeleton key={i} />)}
        </div>
      </Layout>
    );
  }

  if (!wishlist) {
    return (
      <Layout>
        <div className="flex flex-col items-center justify-center py-24 text-center">
          <span className="text-6xl mb-4">🔒</span>
          <h3 className="text-lg font-semibold text-text-primary">Wishlist not found</h3>
          <p className="mt-2 text-sm text-text-secondary max-w-xs">
            This wishlist doesn't exist or you don't have access to it.
          </p>
          <Button className="mt-6" onClick={() => navigate('/wishlists')}>
            Back to My Wishlists
          </Button>
        </div>
      </Layout>
    );
  }

  const toggleView = (mode: 'grid' | 'table') => {
    setViewMode(mode);
    localStorage.setItem('gg_view_mode', mode);
  };

  const sortedItems = (items: any[]) => {
    if (!items) return [];
    const copy = [...items];
    switch (sortKey) {
      case 'price_asc':
        return copy.sort((a, b) => (a.converted_price ?? a.price ?? 0) - (b.converted_price ?? b.price ?? 0));
      case 'price_desc':
        return copy.sort((a, b) => (b.converted_price ?? b.price ?? 0) - (a.converted_price ?? a.price ?? 0));
      case 'priority':
        return copy.sort((a, b) => b.priority - a.priority);
      case 'title':
        return copy.sort((a, b) => (a.title || '').localeCompare(b.title || ''));
      case 'currency':
        return copy.sort((a, b) => (a.currency || '').localeCompare(b.currency || ''));
      default:
        return copy.reverse(); // newest first — most recently added item leads
    }
  };

  const ensureHttps = (url: string) => {
    if (!url) return url;
    if (!url.startsWith('http://') && !url.startsWith('https://')) {
      return `https://${url}`;
    }
    return url;
  };

  const renderFetchError = (err: string, onRetry: () => void) => {
    if (!err) return null;
    if (err.startsWith('✓')) {
      return <p className="text-sm text-green-600 dark:text-green-400">{err}</p>;
    }
    if (err === 'timeout') {
      return (
        <p className="text-sm text-amber-600 dark:text-amber-400">
          ⚠ Fetch timed out.{' '}
          <button type="button" onClick={onRetry} className="underline hover:no-underline font-medium">Try again</button>
          {' '}or fill in the details manually.
        </p>
      );
    }
    if (err === 'bot_protected') {
      return <p className="text-sm text-amber-600 dark:text-amber-400">⚠ This site blocks automated fetching — please fill in the details manually.</p>;
    }
    if (err === 'not_found') {
      return <p className="text-sm text-red-600 dark:text-red-400">✕ That product page no longer exists (404). Check the URL and try again.</p>;
    }
    const isWarning = err.includes('manually') || err.includes('No details');
    return <p className={`text-sm ${isWarning ? 'text-amber-600 dark:text-amber-400' : 'text-red-600 dark:text-red-400'}`}>{isWarning ? '⚠ ' : ''}{err}</p>;
  };

  const formatRelativeTime = (isoString: string) => {
    const diff = Date.now() - new Date(isoString).getTime();
    const minutes = Math.floor(diff / 60000);
    if (minutes < 60) return `${minutes}m ago`;
    const hours = Math.floor(minutes / 60);
    if (hours < 24) return `${hours}h ago`;
    const days = Math.floor(hours / 24);
    return `${days}d ago`;
  };

  const getHostname = (url?: string | null): string | null => {
    if (!url) return null;
    try { return new URL(url).hostname.replace(/^www\./, ''); } catch { return null; }
  };

  const renderPriorityBadge = (priority: number) => {
    if (priority === 4) return <Badge variant="danger">Must Have</Badge>;
    if (priority === 3) return <Badge variant="warning">High</Badge>;
    if (priority === 2) return <span className="text-xs font-medium bg-blue-50 text-blue-600 border border-blue-200 dark:bg-blue-950/40 dark:text-blue-400 dark:border-blue-800/30 px-2 py-0.5 rounded-full whitespace-nowrap">Medium</span>;
    return <span className="text-xs font-medium bg-gray-100 text-gray-600 border border-gray-200 dark:bg-gray-800 dark:text-gray-400 dark:border-gray-700 px-2 py-0.5 rounded-full whitespace-nowrap">Low</span>;
  };

  return (
    <Layout>
      <nav aria-label="Breadcrumb" className="mb-6 flex flex-wrap items-center gap-1 text-sm text-text-muted">
        <Link to={backLink} className="text-goblin-600 hover:text-goblin-700 dark:text-goblin-400 dark:hover:text-goblin-300">
          {backLabel}
        </Link>
        <span aria-hidden="true">/</span>
        <span aria-current="page" className="min-w-0 truncate">{wishlist.name}</span>
      </nav>

      <PageHeader
        title={`${wishlist.icon || '📋'} ${wishlist.name}`}
        subtitle={wishlist.description}
        action={
          (wishlist.is_owner || wishlist.can_edit) && (
            <div className="flex flex-wrap gap-2">
              <Button onClick={() => { setShowAddItem(true); setShowMoreFields(false); setFetchError(''); setFetchMessage(''); setNewItem({ title: '', description: '', url: '', price: '', currency: user?.preferred_currency || '', priority: 3, notes: '', image_url: '', item_type: 'regular', goal_amount: '', hide_goal_progress: true, contribution_end_date: '', cap_at_goal: false }); }}>Add an idea</Button>
              {wishlist.is_owner && (
                <>
                  <Button variant="secondary" onClick={() => setShowShareModal(true)}>
                    Share list
                  </Button>
                  <Button variant="secondary" onClick={() => setShowEditWishlist(true)}>
                    ✏️ Edit
                  </Button>
                </>
              )}
              {(wishlist.is_owner || wishlist.permission_level === 'manager') && <WishlistTransfer listId={wishlist.id} />}
            </div>
          )
        }
      />

      {error && (
        <Alert variant="error" className="mb-6">
          {error}
          <button onClick={() => setError('')} className="ml-2 underline">
            Dismiss
          </button>
        </Alert>
      )}

      <div className="flex flex-wrap items-center gap-3 mb-6">
        <div className="flex items-center gap-3 flex-wrap">
          {wishlist.is_public && <Badge variant="info">Public</Badge>}
          {!wishlist.is_owner && (
            <Badge variant="default">Shared by {wishlist.owner}</Badge>
          )}
          <span className="text-gray-500">
            {wishlist.items?.length || 0} {(wishlist.items?.length || 0) === 1 ? 'idea' : 'ideas'}
          </span>
        </div>
        {(wishlist.items?.length ?? 0) > 0 && (
          <div className="flex items-center gap-2 ml-auto">
            {/* Sort selector */}
            <select
              value={sortKey}
              onChange={e => setSortKey(e.target.value as SortKey)}
              className="text-sm rounded-lg border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-800 text-gray-700 dark:text-gray-300 px-2 py-1.5 focus:outline-none focus:ring-2 focus:ring-goblin-500"
            >
              <option value="default">Sort: Default</option>
              <option value="price_asc">Price: Low → High</option>
              <option value="price_desc">Price: High → Low</option>
              <option value="priority">Priority</option>
              <option value="title">Title A–Z</option>
              <option value="currency">Region / Currency</option>
            </select>
            {/* View toggle */}
            <div className="flex rounded-lg border border-gray-300 dark:border-gray-600 overflow-hidden">
              <button
                onClick={() => toggleView('grid')}
                title="Grid view"
                className={`px-2.5 py-1.5 text-sm transition-colors ${viewMode === 'grid' ? 'bg-goblin-600 text-white' : 'bg-white dark:bg-gray-800 text-gray-600 dark:text-gray-400 hover:bg-gray-50 dark:hover:bg-gray-700'}`}
              >
                ⊞
              </button>
              <button
                onClick={() => toggleView('table')}
                title="Table view"
                className={`px-2.5 py-1.5 text-sm transition-colors border-l border-gray-300 dark:border-gray-600 ${viewMode === 'table' ? 'bg-goblin-600 text-white' : 'bg-white dark:bg-gray-800 text-gray-600 dark:text-gray-400 hover:bg-gray-50 dark:hover:bg-gray-700'}`}
              >
                ≡
              </button>
            </div>
          </div>
        )}
      </div>

      {/* Items Grid */}
      {!wishlist.items || wishlist.items.length === 0 ? (
        <Card>
          <CardContent className="py-12 text-center">
            <span className="text-6xl">🎁</span>
            <h3 className="mt-4 text-lg font-semibold">No ideas yet</h3>
            <p className="text-gray-600 mt-2">Add your first idea to this wishlist</p>
            {wishlist.is_owner && (
              <Button onClick={() => { setShowAddItem(true); setShowMoreFields(false); setFetchError(''); setFetchMessage(''); setNewItem({ title: '', description: '', url: '', price: '', currency: user?.preferred_currency || '', priority: 3, notes: '', image_url: '', item_type: 'regular', goal_amount: '', hide_goal_progress: true, contribution_end_date: '', cap_at_goal: false }); }} className="mt-4">
                Add an idea
              </Button>
            )}
          </CardContent>
        </Card>
      ) : viewMode === 'table' ? (
        /* ── Table view ── */
        <Card>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-gray-200 dark:border-gray-700 text-left">
                  <th className="px-4 py-3 font-medium text-gray-600 dark:text-gray-400">Item</th>
                  <th className="px-4 py-3 font-medium text-gray-600 dark:text-gray-400">Priority</th>
                  <th className="px-4 py-3 font-medium text-gray-600 dark:text-gray-400 whitespace-nowrap">Local Price</th>
                  <th className="px-4 py-3 font-medium text-gray-600 dark:text-gray-400 whitespace-nowrap">Your Price</th>
                  <th className="px-4 py-3 font-medium text-gray-600 dark:text-gray-400">Status</th>
                  <th className="px-4 py-3 font-medium text-gray-600 dark:text-gray-400">Actions</th>
                </tr>
              </thead>
              <tbody>
                {sortedItems(wishlist.items).map((item) => (
                  <tr
                    key={item.id}
                    data-item-id={item.id}
                    className={`border-b border-gray-100 dark:border-gray-800 last:border-0 hover:bg-gray-50 dark:hover:bg-gray-800/50 cursor-pointer ${item.is_purchased || item.is_fully_claimed ? 'opacity-60' : ''} ${flashItemId === item.id ? 'bg-green-50 dark:bg-green-900/20' : ''}`}
                    onClick={() => setDetailItem(item)}
                  >
                    {/* Title */}
                    <td className="px-4 py-3 max-w-[240px]">
                      <div className="font-medium text-gray-900 dark:text-gray-100 truncate">{item.title}</div>
                      {item.url && (
                        <a
                          href={item.url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="text-xs text-blue-500 hover:underline"
                          onClick={e => e.stopPropagation()}
                        >
                          View →
                        </a>
                      )}
                      {!wishlist.is_owner && item.notes && (
                        <div className="mt-1 flex items-start gap-1 text-xs font-medium text-amber-700 dark:text-amber-300 bg-amber-50 dark:bg-amber-900/30 border border-amber-200 dark:border-amber-800 rounded px-1.5 py-0.5">
                          <span>📝</span>
                          <span className="truncate">{item.notes}</span>
                        </div>
                      )}
                    </td>
                    {/* Priority */}
                    <td className="px-4 py-3 whitespace-nowrap">
                      {renderPriorityBadge(item.priority)}
                    </td>
                    {/* Local price */}
                    <td className="px-4 py-3 whitespace-nowrap font-semibold text-goblin-400">
                      {item.price != null
                        ? `${item.currency ? item.currency + ' ' : ''}${item.price.toFixed(2)}`
                        : '—'}
                    </td>
                    {/* Converted / your price */}
                    <td className="px-4 py-3 whitespace-nowrap font-semibold text-goblin-400">
                      {item.converted_price != null && item.display_currency && item.display_currency !== item.currency
                        ? `${item.display_currency} ${item.converted_price.toFixed(2)}`
                        : item.price != null
                          ? displayPrice(item)
                          : '—'}
                    </td>
                    {/* Status — hidden from wishlist owner to preserve gift surprise */}
                    <td className="px-4 py-3 whitespace-nowrap text-xs">
                      {(item as any).item_type === 'money_goal'
                        ? (() => {
                            // Owner sees progress only if opted-in or end date passed; contributors always see it
                            const endDatePassed = !!(item as any).contribution_end_date && new Date() >= new Date((item as any).contribution_end_date);
                            const ownerCanSeeProgress = !(item as any).hide_goal_progress || endDatePassed;
                            const showProgress = !wishlist.is_owner || ownerCanSeeProgress;
                            if (!showProgress) return <span className="text-gray-400">—</span>;
                            const total = (item as any).contributions_total ?? 0;
                            const goal = (item as any).goal_amount ?? 0;
                            const pct = goal > 0 ? Math.round((total / goal) * 100) : 0;
                            return <span className={`font-medium ${pct >= 100 ? 'text-yellow-500' : 'text-goblin-400'}`}>{pct}% funded</span>;
                          })()
                        : (item as any).item_type === 'voucher'
                          ? wishlist.is_owner
                            ? <span className="text-gray-400">—</span>
                            : (item as any).purchase_count
                              ? <span className="text-green-600 dark:text-green-400 font-medium">🎟️ Bought ×{(item as any).purchase_count}</span>
                              : <span className="text-gray-400">Not bought yet</span>
                        : item.marked_bought && (wishlist.is_owner || wishlist.can_edit)
                          ? <span className="text-green-600 dark:text-green-400 font-medium">✓ Bought{(item.bought_by_me ? ' by you' : item.bought_by_name ? ` by ${item.bought_by_name}` : '')}</span>
                        : wishlist.is_owner
                          ? <span className="text-gray-400">—</span>
                          : item.is_purchased
                            ? <span className="text-green-600 dark:text-green-400 font-medium">✓ Bought</span>
                            : item.is_fully_claimed
                              ? <span className="text-amber-600 dark:text-amber-400 font-medium">⚠ Reserved</span>
                              : (item.my_reservation_quantity ?? 0) > 0
                                ? <span className="text-blue-600 dark:text-blue-400 font-medium" title={item.my_reservation_expires_at ? `Becomes available to others again after ${formatExpiry(item.my_reservation_expires_at)} if not bought` : undefined}>🔒 You reserved{item.my_reservation_expires_at ? ` · until ${formatExpiry(item.my_reservation_expires_at)}` : ''}</span>
                                : <span className="text-gray-400">—</span>}
                    </td>
                    {/* Actions */}
                    <td className="px-4 py-3" onClick={e => e.stopPropagation()}>
                      <div className="flex items-center gap-1.5 flex-wrap">
                        {!wishlist.is_owner && (item as any).item_type === 'money_goal' && (() => {
                          const endDatePassed = !!(item as any).contribution_end_date && new Date() >= new Date((item as any).contribution_end_date);
                          const isFullyFunded = (item as any).cap_at_goal && ((item as any).contributions_total ?? 0) >= (item as any).goal_amount;
                          if (endDatePassed || isFullyFunded || item.marked_bought) return null;
                          return <Button size="sm" onClick={() => { setContributeItem(item); setContributeAmount(''); setContributeMessage(''); setContributeAnonymous(false); }}>💰</Button>;
                        })()}
                        {!wishlist.is_owner && (item as any).item_type === 'voucher' && (
                          <>
                            <Button size="sm" onClick={() => withNotesConfirm(item, () => handlePurchase(item.id), "I've checked, buy it")}>🎟️ Buy</Button>
                            {!!item.my_purchase_quantity && (
                              <Button size="sm" variant="secondary" onClick={() => handleUnpurchase(item.id)}>Undo mine</Button>
                            )}
                          </>
                        )}
                        {!wishlist.is_owner && (item as any).item_type !== 'money_goal' && (item as any).item_type !== 'voucher' && (
                          <>
                            {!item.my_purchase_quantity && (
                              item.my_reservation_quantity
                                ? <Button size="sm" variant="secondary" onClick={() => handleUnreserve(item.id)}>Cancel</Button>
                                : !item.is_fully_claimed && <Button size="sm" variant="secondary" title={`Reserve for ${RESERVATION_DAYS} days`} onClick={() => withNotesConfirm(item, () => handleReserve(item.id), "I've checked, reserve it")}>🔒</Button>
                            )}
                            {!item.my_purchase_quantity
                              ? (!item.is_fully_claimed || item.my_reservation_quantity) && (
                                  <Button size="sm" onClick={() => withNotesConfirm(item, () => handlePurchase(item.id), "I've checked, buy it")}>🎁</Button>
                                )
                              : <Button size="sm" variant="secondary" onClick={() => handleUnpurchase(item.id)}>Undo</Button>}
                          </>
                        )}
                        {(wishlist.is_owner || wishlist.can_edit) && (
                          <>
                            <Button size="sm" variant="secondary" onClick={(e) => { e.stopPropagation(); handleOpenEditItem(item); }}>Edit</Button>
                            <div className="relative" onClick={(e) => e.stopPropagation()}>
                              <button
                                onClick={() => setOpenOverflowId(openOverflowId === item.id ? null : item.id)}
                                className="text-text-muted hover:text-text-primary transition-colors px-2 py-1 rounded text-sm"
                                title="More actions"
                              >
                                ⋯
                              </button>
                              {openOverflowId === item.id && (
                                <div className="absolute right-0 top-8 bg-surface border border-border rounded-lg shadow-warm-md z-20 py-1 min-w-28">
                                  {(item as any).item_type !== 'voucher' && !item.marked_bought && (
                                    <button
                                      onClick={() => { setOpenOverflowId(null); handleBoughtBySelf(item); }}
                                      className="w-full text-left px-3 py-2 text-sm text-text-primary hover:bg-surface-overlay transition-colors whitespace-nowrap"
                                    >
                                      🙋 I bought it myself
                                    </button>
                                  )}
                                  {(item as any).item_type !== 'voucher' && (
                                    <button
                                      onClick={() => { setOpenOverflowId(null); setMarkBoughtItem(item); }}
                                      className="w-full text-left px-3 py-2 text-sm text-text-primary hover:bg-surface-overlay transition-colors whitespace-nowrap"
                                    >
                                      {item.marked_bought ? '🎁 Bought by…' : '🎁 Mark as bought'}
                                    </button>
                                  )}
                                  <button
                                    onClick={() => { setOpenOverflowId(null); setDeleteConfirmItem({ id: item.id, title: item.title }); }}
                                    className="w-full text-left px-3 py-2 text-sm text-red-400 hover:bg-surface-overlay transition-colors"
                                  >
                                    🗑 Delete
                                  </button>
                                </div>
                              )}
                            </div>
                          </>
                        )}
                        {item.url && (
                          <button
                            onClick={() => handleToggleWatch(item.id)}
                            title={watchedItems.has(item.id) ? 'Stop tracking price drops' : 'Track price drops — get notified by email when the price falls'}
                            className={`group flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium border transition-all ${
                              watchedItems.has(item.id)
                                ? 'bg-goblin-100 text-goblin-700 border-goblin-300 hover:bg-red-50 hover:text-red-600 hover:border-red-300 dark:bg-goblin-900/40 dark:text-goblin-400 dark:border-goblin-700 dark:hover:bg-red-950/40 dark:hover:text-red-400'
                                : 'bg-surface-overlay text-text-secondary border-border hover:bg-goblin-50 hover:text-goblin-600 hover:border-goblin-300 dark:hover:bg-goblin-950/40 dark:hover:text-goblin-400'
                            }`}
                          >
                            <span>{watchedItems.has(item.id) ? '🔔' : '🔕'}</span>
                            <span className="hidden sm:inline">
                              {watchedItems.has(item.id) ? 'Watching' : 'Watch'}
                            </span>
                          </button>
                        )}
                        {item.url && item.price != null && (
                          <button
                            onClick={() => handleShowPriceHistory({ id: item.id, title: item.title, currency: item.currency || 'USD' })}
                            title="View price history chart"
                            className="flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium border border-border bg-surface-overlay text-text-secondary hover:bg-blue-50 hover:text-blue-600 hover:border-blue-300 dark:hover:bg-blue-950/40 dark:hover:text-blue-400 transition-all"
                          >
                            📈
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {sortedItems(wishlist.items).map((item) => (
            <Card
              key={item.id}
              data-item-id={item.id}
              className={`cursor-pointer transition-shadow hover:shadow-md ${item.is_purchased || item.is_fully_claimed ? 'opacity-60' : ''} ${flashItemId === item.id ? 'ring-2 ring-green-500' : ''}`}
              onClick={() => setDetailItem(item)}
            >
              <CardContent className="p-6">
                <div className="flex items-start justify-between mb-2">
                  <h3 className="font-semibold text-gray-900 dark:text-gray-100">{item.title}</h3>
                  {(item as any).item_type === 'money_goal'
                    ? <span className="text-base leading-none">💰</span>
                    : (item as any).item_type === 'voucher'
                      ? <span className="text-base leading-none">🎟️</span>
                      : renderPriorityBadge(item.priority)}
                </div>
                {item.description && (
                  <p className="text-gray-600 dark:text-gray-400 text-sm mb-3 whitespace-pre-line leading-relaxed">
                    {item.description}
                  </p>
                )}
                {!wishlist.is_owner && item.notes && (
                  <div className="mb-3 flex items-start gap-1.5 text-sm font-medium text-amber-800 dark:text-amber-200 bg-amber-50 dark:bg-amber-900/30 border border-amber-200 dark:border-amber-800 rounded-lg px-2.5 py-1.5">
                    <span className="flex-shrink-0">📝</span>
                    <span className="whitespace-pre-line leading-snug">{item.notes}</span>
                  </div>
                )}

                {/* Money goal: progress bar
                    - Owner sees progress only if hide_goal_progress=false OR end date has passed
                    - Contributors (non-owners) always see progress */}
                {(() => {
                  if ((item as any).item_type !== 'money_goal' || !(item as any).goal_amount) return null;
                  const endDatePassed = !!(item as any).contribution_end_date && new Date() >= new Date((item as any).contribution_end_date);
                  const ownerCanSeeProgress = !(item as any).hide_goal_progress || endDatePassed;
                  const showProgress = !wishlist.is_owner || ownerCanSeeProgress;
                  if (!showProgress) return null;
                  const total = (item as any).contributions_total ?? 0;
                  const goal = (item as any).goal_amount;
                  const pct = Math.min(100, (total / goal) * 100);
                  const goalMet = total >= goal;
                  const currency = item.currency || 'USD';
                  return (
                    <div className="mb-3">
                      <div className="w-full bg-gray-200 dark:bg-gray-700 rounded-full h-2 mb-1">
                        <div
                          className={`h-2 rounded-full transition-all ${goalMet ? 'bg-yellow-400' : 'bg-goblin-500'}`}
                          style={{ width: `${pct}%` }}
                        />
                      </div>
                      <p className="text-xs text-text-secondary">
                        {goalMet
                          ? <span className="text-yellow-500 font-medium">🎉 Goal reached!</span>
                          : <>{currency} {total.toFixed(2)} of {goal.toFixed(2)}</>}
                        {' · '}{(item as any).contributions_count ?? 0} contributor{(item as any).contributions_count !== 1 ? 's' : ''}
                      </p>
                    </div>
                  );
                })()}

                {(item as any).item_type !== 'money_goal' && (item.price || item.converted_price) && (
                  <p className="text-lg font-bold text-goblin-400 mb-1">
                    {displayPrice(item)}
                  </p>
                )}
                {(item as any).item_type !== 'money_goal' && item.url && getHostname(item.url) && (
                  <span className="flex items-center gap-1 text-xs text-text-muted mb-2">
                    <img
                      src={`https://www.google.com/s2/favicons?domain=${getHostname(item.url)}&sz=16`}
                      alt=""
                      className="w-3 h-3 flex-shrink-0"
                      onError={(e) => { (e.target as HTMLImageElement).style.display = 'none'; }}
                    />
                    {getHostname(item.url)}
                  </span>
                )}
                {(item as any).item_type !== 'money_goal' && item.url && (
                  <div className="mb-3" onClick={(e) => e.stopPropagation()}>
                    <a
                      href={item.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="text-sm text-blue-600 dark:text-blue-400 hover:underline"
                    >
                      View Product →
                    </a>
                    {(item as any).url_status === 'broken' && (
                      <span className="ml-2 text-xs text-red-500" title="This link may no longer be valid">
                        ⚠ Link may be broken
                      </span>
                    )}
                  </div>
                )}

                <div className="flex flex-wrap items-center gap-2 mt-4" onClick={(e) => e.stopPropagation()}>
                  {!wishlist.is_owner && (item as any).item_type === 'money_goal' && (() => {
                    const endDatePassed = !!(item as any).contribution_end_date && new Date() >= new Date((item as any).contribution_end_date);
                    const isFullyFunded = (item as any).cap_at_goal && ((item as any).contributions_total ?? 0) >= (item as any).goal_amount;
                    if (endDatePassed) return <span className="text-xs text-text-muted px-2 py-1 rounded bg-surface-overlay">Contributions closed</span>;
                    if (isFullyFunded) return <span className="text-xs text-yellow-600 dark:text-yellow-400 px-2 py-1 rounded bg-yellow-50 dark:bg-yellow-900/20">🎉 Fully funded</span>;
                    if (item.marked_bought) return <span className="text-xs text-text-muted px-2 py-1 rounded bg-surface-overlay">Already bought</span>;
                    return (
                      <Button size="sm" onClick={(e) => { e.stopPropagation(); setContributeItem(item); setContributeAmount(''); setContributeMessage(''); setContributeAnonymous(false); }}>
                        💰 Contribute
                      </Button>
                    );
                  })()}
                  {!wishlist.is_owner && (item as any).item_type === 'voucher' && (
                    <>
                      <Button size="sm" onClick={() => withNotesConfirm(item, () => handlePurchase(item.id), "I've checked, buy it")}>
                        🎟️ Buy This
                      </Button>
                      {!!item.my_purchase_quantity && (
                        <Button size="sm" variant="secondary" onClick={() => handleUnpurchase(item.id)}>
                          Undo My Last Purchase
                        </Button>
                      )}
                    </>
                  )}
                  {!wishlist.is_owner && (item as any).item_type !== 'money_goal' && (item as any).item_type !== 'voucher' && (
                    <>
                      {/* Reserve / Cancel Reservation button */}
                      {!item.my_purchase_quantity && (
                        item.my_reservation_quantity
                          ? (
                            <Button size="sm" variant="secondary" onClick={() => handleUnreserve(item.id)}>
                              Cancel Reservation
                            </Button>
                          ) : !item.is_fully_claimed && (
                            <Button size="sm" variant="secondary" title={`Reserve for ${RESERVATION_DAYS} days`} onClick={() => withNotesConfirm(item, () => handleReserve(item.id), "I've checked, reserve it")}>
                              🔒 Reserve
                            </Button>
                          )
                      )}
                      {!item.my_purchase_quantity ? (
                        (!item.is_fully_claimed || item.my_reservation_quantity) && (
                          <Button size="sm" onClick={() => withNotesConfirm(item, () => handlePurchase(item.id), "I've checked, buy it")}>
                            🎁 I Bought This
                          </Button>
                        )
                      ) : (
                        <Button size="sm" variant="secondary" onClick={() => handleUnpurchase(item.id)}>
                          Undo Purchase
                        </Button>
                      )}
                    </>
                  )}
                  {(wishlist.is_owner || wishlist.can_edit) && (
                    <>
                      <Button
                        size="sm"
                        variant="secondary"
                        onClick={(e) => { e.stopPropagation(); handleOpenEditItem(item); }}
                      >
                        ✏ Edit
                      </Button>
                      <div className="relative" onClick={(e) => e.stopPropagation()}>
                        <button
                          onClick={() => setOpenOverflowId(openOverflowId === item.id ? null : item.id)}
                          title="More actions"
                          className="text-text-muted hover:text-text-primary transition-colors px-2 py-1 rounded text-sm"
                        >
                          ⋯
                        </button>
                        {openOverflowId === item.id && (
                          <div className="absolute right-0 top-8 bg-surface border border-border rounded-lg shadow-warm-md z-20 py-1 min-w-28">
                            {(item as any).item_type !== 'voucher' && !item.marked_bought && (
                              <button
                                onClick={() => { setOpenOverflowId(null); handleBoughtBySelf(item); }}
                                className="w-full text-left px-3 py-2 text-sm text-text-primary hover:bg-surface-overlay transition-colors whitespace-nowrap"
                              >
                                🙋 I bought it myself
                              </button>
                            )}
                            {(item as any).item_type !== 'voucher' && (
                              <button
                                onClick={() => { setOpenOverflowId(null); setMarkBoughtItem(item); }}
                                className="w-full text-left px-3 py-2 text-sm text-text-primary hover:bg-surface-overlay transition-colors whitespace-nowrap"
                              >
                                {item.marked_bought ? '🎁 Bought by…' : '🎁 Mark as bought'}
                              </button>
                            )}
                            <button
                              onClick={() => { setOpenOverflowId(null); setDeleteConfirmItem({ id: item.id, title: item.title }); }}
                              className="w-full text-left px-3 py-2 text-sm text-red-400 hover:bg-surface-overlay transition-colors"
                            >
                              🗑 Delete
                            </button>
                          </div>
                        )}
                      </div>
                    </>
                  )}
                  {(item as any).item_type !== 'money_goal' && item.url && (
                    <button
                      onClick={(e) => { e.stopPropagation(); handleToggleWatch(item.id); }}
                      title={watchedItems.has(item.id) ? 'Stop tracking price drops' : 'Track price drops — get notified by email when the price falls'}
                      className={`group flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium border transition-all ${
                        watchedItems.has(item.id)
                          ? 'bg-goblin-100 text-goblin-700 border-goblin-300 hover:bg-red-50 hover:text-red-600 hover:border-red-300 dark:bg-goblin-900/40 dark:text-goblin-400 dark:border-goblin-700 dark:hover:bg-red-950/40 dark:hover:text-red-400'
                          : 'bg-surface-overlay text-text-secondary border-border hover:bg-goblin-50 hover:text-goblin-600 hover:border-goblin-300 dark:hover:bg-goblin-950/40 dark:hover:text-goblin-400'
                      }`}
                    >
                      <span>{watchedItems.has(item.id) ? '🔔' : '🔕'}</span>
                      <span className="hidden sm:inline">
                        {watchedItems.has(item.id) ? 'Watching' : 'Watch price'}
                      </span>
                    </button>
                  )}
                  {wishlist.is_owner && watchedItems.has(item.id) && item.scraping_error && (
                    <span
                      title={`Price check failed: ${item.scraping_error}\n\nThis usually resolves itself. If it keeps happening the site may be blocking price tracking.`}
                      className="cursor-help text-amber-500 dark:text-amber-400 text-sm"
                    >
                      ⚠️
                    </span>
                  )}
                  {(item as any).item_type !== 'money_goal' && item.url && item.price != null && (
                    <button
                      onClick={(e) => { e.stopPropagation(); handleShowPriceHistory({ id: item.id, title: item.title, currency: item.currency || 'USD' }); }}
                      title="View price history chart"
                      className="flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium border border-border bg-surface-overlay text-text-secondary hover:bg-blue-50 hover:text-blue-600 hover:border-blue-300 dark:hover:bg-blue-950/40 dark:hover:text-blue-400 transition-all"
                    >
                      📈
                    </button>
                  )}
                </div>


                {/* Voucher purchase history — never locked, just a log of when it's been bought */}
                {(item as any).item_type === 'voucher' && !wishlist.is_owner && (
                  <div className="mt-3 text-sm text-text-secondary">
                    {(item as any).purchase_count
                      ? (
                        <div>
                          <span className="text-green-600 dark:text-green-400 font-medium">
                            🎟️ Bought {(item as any).purchase_count} time{(item as any).purchase_count !== 1 ? 's' : ''}
                          </span>
                          {Array.isArray((item as any).purchase_history) && (item as any).purchase_history.length > 0 && (
                            <div className="text-xs text-text-muted mt-1">
                              Last bought {formatRelativeTime((item as any).purchase_history[0].purchased_at)}
                            </div>
                          )}
                        </div>
                      )
                      : <span className="text-text-muted">Nobody has bought this yet</span>}
                  </div>
                )}

                {item.marked_bought && (wishlist.is_owner || wishlist.can_edit) && (
                  <div className="mt-3 text-sm text-green-600 dark:text-green-400 font-medium">
                    ✓ Bought{(item.bought_by_me ? ' by you' : item.bought_by_name ? ` by ${item.bought_by_name}` : '')}
                  </div>
                )}

                {/* Status indicators for regular items — hidden from owner to preserve gift surprise */}
                {(item as any).item_type !== 'money_goal' && (item as any).item_type !== 'voucher' && !wishlist.is_owner && (
                  <>
                    {(item.my_reservation_quantity ?? 0) > 0 && (
                      <div className="mt-3 text-sm text-blue-600 dark:text-blue-400 font-medium">
                        🔒 You've reserved this{item.my_reservation_expires_at ? ` until ${formatExpiry(item.my_reservation_expires_at)}` : ''}
                        <span className="block text-xs font-normal text-text-muted">If it isn&apos;t bought by then, it becomes available to others again.</span>
                      </div>
                    )}
                    {item.is_purchased && !(item.marked_bought && (wishlist.is_owner || wishlist.can_edit)) && (
                      <div className="mt-3 text-sm text-green-600 dark:text-green-400 font-medium">
                        ✓ Someone bought this!
                      </div>
                    )}
                    {item.is_fully_claimed && !item.is_purchased && (
                      <div className="mt-3 text-sm text-amber-600 dark:text-amber-400 font-medium">
                        ✓ Fully reserved
                      </div>
                    )}
                    {watchedItems.has(item.id) && item.last_price_check && (
                      <div className="mt-2 text-xs text-text-muted flex items-center gap-1.5">
                        {item.scraping_error ? (
                          <span
                            className="inline-flex items-center gap-1 text-amber-600 dark:text-amber-400"
                            title={`Price check failed: ${item.scraping_error}\n\nThis usually resolves itself. If it keeps happening the site may be blocking price tracking.`}
                          >
                            ⚠️ Price check failed
                          </span>
                        ) : (
                          <span>
                            👁 Watching · checked {formatRelativeTime(item.last_price_check)} ·{' '}
                            <Link
                              to={`/price-tracker?item=${item.id}`}
                              onClick={(e) => e.stopPropagation()}
                              className="font-medium text-goblin-700 dark:text-goblin-400 hover:underline"
                            >
                              View on tracker
                            </Link>
                          </span>
                        )}
                      </div>
                    )}
                  </>
                )}
              </CardContent>
            </Card>
          ))}
        </div>
      )}

      {/* Delete Wishlist */}
      {wishlist.is_owner && (
        <div className="mt-12 pt-6 border-t border-gray-200">
          <Button variant="danger" onClick={() => setConfirmDialog({
            isOpen: true,
            title: 'Delete Wishlist',
            message: 'Are you sure you want to delete this wishlist? This cannot be undone.',
            confirmLabel: 'Delete Wishlist',
            onConfirm: () => { closeConfirm(); handleDeleteWishlist(); },
          })}>
            Delete Wishlist
          </Button>
        </div>
      )}

      {/* Add Item Modal */}
      <Modal
        isOpen={showAddItem}
        onClose={() => { setShowAddItem(false); setShowMoreFields(false); }}
        title="Add New Item"
      >
        <form onSubmit={handleAddItem} className="space-y-4">
          <Input
            label="Item Name"
            value={newItem.title}
            onChange={(e) => setNewItem({ ...newItem, title: e.target.value })}
            required
            placeholder="Nintendo Switch"
            autoFocus
          />

          {/* Item type toggle */}
          <div className="flex gap-2">
            <button
              type="button"
              onClick={() => setNewItem({ ...newItem, item_type: 'regular' })}
              className={`flex-1 py-2 px-3 rounded-lg border text-sm font-medium transition-colors ${newItem.item_type === 'regular' ? 'border-goblin-500 bg-goblin-50 dark:bg-goblin-900/30 text-goblin-700 dark:text-goblin-300' : 'border-border text-text-muted hover:bg-surface-overlay'}`}
            >
              🎁 Regular item
            </button>
            <button
              type="button"
              onClick={() => setNewItem({ ...newItem, item_type: 'money_goal' })}
              className={`flex-1 py-2 px-3 rounded-lg border text-sm font-medium transition-colors ${newItem.item_type === 'money_goal' ? 'border-goblin-500 bg-goblin-50 dark:bg-goblin-900/30 text-goblin-700 dark:text-goblin-300' : 'border-border text-text-muted hover:bg-surface-overlay'}`}
            >
              💰 Money goal
            </button>
            <button
              type="button"
              onClick={() => setNewItem({ ...newItem, item_type: 'voucher' })}
              className={`flex-1 py-2 px-3 rounded-lg border text-sm font-medium transition-colors ${newItem.item_type === 'voucher' ? 'border-goblin-500 bg-goblin-50 dark:bg-goblin-900/30 text-goblin-700 dark:text-goblin-300' : 'border-border text-text-muted hover:bg-surface-overlay'}`}
            >
              🎟️ Voucher / Gift Card
            </button>
          </div>
          {newItem.item_type === 'voucher' && (
            <p className="text-xs text-text-muted -mt-2">
              Vouchers stay available for anyone to buy at any time (great for birthdays or an always-open gift card). Each purchase is logged with a date instead of locking the item.
            </p>
          )}

          {/* Money goal: goal amount + currency */}
          {newItem.item_type === 'money_goal' && (
            <div className="space-y-3">
              <div className="grid grid-cols-2 gap-3">
                <Input
                  label="Goal Amount"
                  type="number"
                  step="0.01"
                  min="0.01"
                  required
                  value={newItem.goal_amount}
                  onChange={(e) => setNewItem({ ...newItem, goal_amount: e.target.value })}
                  placeholder="500.00"
                />
                <div>
                  <label className="block text-xs font-medium uppercase tracking-wide text-text-secondary mb-1">Currency</label>
                  <CurrencySelect
                    value={newItem.currency || user?.preferred_currency || 'USD'}
                    onChange={(val) => setNewItem({ ...newItem, currency: val })}
                    preferredCurrency={user?.preferred_currency ?? undefined}
                  />
                </div>
              </div>
              <Textarea
                label="Description (optional)"
                value={newItem.description}
                onChange={(e) => setNewItem({ ...newItem, description: e.target.value })}
                placeholder="e.g. Saving for a trip to Japan"
                rows={2}
              />
              <label className="flex items-start gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={newItem.hide_goal_progress}
                  onChange={(e) => setNewItem({ ...newItem, hide_goal_progress: e.target.checked })}
                  className="mt-0.5 rounded border-gray-300 text-goblin-600 focus:ring-goblin-500"
                />
                <div>
                  <span className="text-sm font-medium text-gray-900 dark:text-gray-100">Hide contribution progress from me</span>
                  <p className="text-xs text-text-muted">You won't see how much has been raised until the end date (if set) or until you disable this. Contributors can always see progress.</p>
                </div>
              </label>
              <div>
                <label className="block text-xs font-medium uppercase tracking-wide text-text-secondary mb-1">Contribution end date (optional)</label>
                <input
                  type="datetime-local"
                  value={newItem.contribution_end_date}
                  onChange={(e) => setNewItem({ ...newItem, contribution_end_date: e.target.value })}
                  className="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-text-primary focus:outline-none focus:ring-2 focus:ring-goblin-500"
                />
                <p className="text-xs text-text-muted mt-1">Contributions close after this date. Progress will be revealed to you automatically.</p>
              </div>
              <label className="flex items-start gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={newItem.cap_at_goal ?? false}
                  onChange={(e) => setNewItem({ ...newItem, cap_at_goal: e.target.checked })}
                  className="mt-0.5 rounded border-gray-300 text-goblin-600 focus:ring-goblin-500"
                />
                <div>
                  <span className="text-sm font-medium text-gray-900 dark:text-gray-100">Don't allow contributions to exceed the goal</span>
                  <p className="text-xs text-text-muted">Contributors will be blocked once the target amount is reached.</p>
                </div>
              </label>
            </div>
          )}

          {/* Regular item: URL + progressive disclosure */}
          {newItem.item_type !== 'money_goal' && (
            <div className="space-y-1">
              <label className="block text-sm font-medium text-gray-700 dark:text-gray-300">URL (optional)</label>
              <div className="flex gap-2">
                <input
                  type="text"
                  value={newItem.url}
                  onChange={(e) => setNewItem({ ...newItem, url: e.target.value })}
                  onBlur={(e) => {
                    const fixed = ensureHttps(e.target.value.trim());
                    if (fixed !== newItem.url) setNewItem(prev => ({ ...prev, url: fixed }));
                  }}
                  placeholder="https://www.example.com/product"
                  className="block w-full rounded-lg border border-gray-300 bg-white px-3 py-2 text-gray-900 shadow-sm placeholder-gray-400 focus:border-goblin-500 focus:outline-none focus:ring-1 focus:ring-goblin-500 dark:border-gray-600 dark:bg-gray-800 dark:text-gray-100 dark:placeholder-gray-500 dark:focus:border-goblin-400 dark:focus:ring-goblin-400"
                />
                <Button
                  type="button"
                  variant="secondary"
                  size="sm"
                  onClick={handleFetchUrl}
                  loading={fetching}
                  disabled={!newItem.url || fetching}
                  className="whitespace-nowrap"
                >
                  🔍 Fetch
                </Button>
              </div>
              {fetching && fetchMessage && (
                <p className="text-sm text-blue-600 dark:text-blue-400 flex items-center gap-1">
                  <span className="inline-block animate-spin">⏳</span> {fetchMessage}
                </p>
              )}
              {!fetching && fetchError && renderFetchError(fetchError, handleFetchUrl)}
            </div>
          )}

          {newItem.item_type !== 'money_goal' && (
            <>
              {/* Progressive disclosure — collapsed by default */}
              <button
                type="button"
                onClick={() => setShowMoreFields(v => !v)}
                className="flex items-center gap-1.5 text-sm text-text-secondary hover:text-text-primary transition-colors"
              >
                <span className={`transition-transform duration-150 ${showMoreFields ? 'rotate-90' : ''}`}>▶</span>
                {showMoreFields ? 'Fewer details' : 'More details'}
              </button>

              {showMoreFields && (
                <div className="space-y-4 border-t border-border-subtle pt-4">
                  <Textarea
                    label="Description"
                    value={newItem.description}
                    onChange={(e) => setNewItem({ ...newItem, description: e.target.value })}
                    placeholder="The OLED model in white"
                    rows={2}
                  />
                  <div className="grid grid-cols-2 gap-3">
                    <Input
                      label="Price"
                      type="number"
                      step="0.01"
                      value={newItem.price}
                      onChange={(e) => setNewItem({ ...newItem, price: e.target.value })}
                      placeholder="349.99"
                    />
                    <div>
                      <label className="block text-xs font-medium uppercase tracking-wide text-text-secondary mb-1">Currency</label>
                      <CurrencySelect
                        value={newItem.currency || user?.preferred_currency || 'USD'}
                        onChange={(val) => setNewItem({ ...newItem, currency: val })}
                        preferredCurrency={user?.preferred_currency ?? undefined}
                      />
                    </div>
                  </div>
                  <Select
                    label="Priority"
                    value={newItem.priority}
                    onChange={(e) => setNewItem({ ...newItem, priority: parseInt(e.target.value) })}
                    options={priorityOptions}
                  />
                  <Textarea
                    label="Private Notes"
                    value={newItem.notes}
                    onChange={(e) => setNewItem({ ...newItem, notes: e.target.value })}
                    placeholder="Size medium, prefer blue color"
                    rows={2}
                  />
                </div>
              )}
            </>
          )}

          <div className="flex space-x-3 pt-2">
            <Button type="submit" loading={saving} className="flex-1">
              Add Item
            </Button>
            <Button type="button" variant="secondary" onClick={() => { setShowAddItem(false); setShowMoreFields(false); }}>
              Cancel
            </Button>
          </div>
        </form>
      </Modal>

      {/* Edit Wishlist Modal */}
      <Modal
        isOpen={showEditWishlist}
        onClose={() => setShowEditWishlist(false)}
        title="Edit Wishlist"
      >
        <form onSubmit={handleUpdateWishlist} className="space-y-4">
          <Input
            label="Wishlist Name"
            value={editWishlist.name}
            onChange={(e) => setEditWishlist({ ...editWishlist, name: e.target.value })}
            required
          />
          <Textarea
            label="Description"
            value={editWishlist.description}
            onChange={(e) => setEditWishlist({ ...editWishlist, description: e.target.value })}
            rows={3}
          />
          <div>
            <label className="block text-xs font-medium uppercase tracking-wide text-text-secondary mb-2">Icon</label>
            <IconPicker value={editWishlist.icon} onChange={(icon) => setEditWishlist({ ...editWishlist, icon })} />
          </div>
          <Input
            label="This wishlist is for (optional)"
            value={editWishlist.managed_for_name}
            onChange={(e) => setEditWishlist({ ...editWishlist, managed_for_name: e.target.value })}
            placeholder="e.g. Emma, age 8"
            maxLength={100}
          />
          <label className="flex items-start space-x-2 cursor-pointer">
            <input
              type="checkbox"
              checked={editWishlist.is_public}
              onChange={(e) => {
                if (!e.target.checked && wishlist?.is_public) {
                  setPendingUnshare(true);
                } else {
                  setPendingUnshare(false);
                  setEditWishlist({ ...editWishlist, is_public: e.target.checked });
                }
              }}
              className="mt-0.5 rounded border-gray-300 text-goblin-600 focus:ring-goblin-500"
            />
            <div>
              <span className="text-sm font-medium text-gray-900 dark:text-gray-100">Share with all my groups</span>
              <p className="text-xs text-gray-500 dark:text-gray-400">Everyone in your groups will be able to see this wishlist. Leave unticked to keep it private — you can share it with specific groups from the Share menu.</p>
            </div>
          </label>
          {pendingUnshare && (
            <div className="rounded-lg bg-yellow-50 dark:bg-yellow-900/20 border border-yellow-200 dark:border-yellow-800/40 p-3 text-sm">
              <p className="font-medium text-yellow-800 dark:text-yellow-300 mb-2">Remove from all groups?</p>
              <p className="text-yellow-700 dark:text-yellow-400 text-xs mb-3">This wishlist will no longer appear in your groups. Existing individual shares will remain until removed manually.</p>
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={() => { setEditWishlist({ ...editWishlist, is_public: false }); setPendingUnshare(false); }}
                  className="text-xs bg-yellow-600 hover:bg-yellow-700 text-white px-3 py-1.5 rounded-lg font-medium"
                >
                  Yes, remove
                </button>
                <button
                  type="button"
                  onClick={() => setPendingUnshare(false)}
                  className="text-xs bg-white dark:bg-gray-700 border border-gray-300 dark:border-gray-600 text-gray-700 dark:text-gray-300 px-3 py-1.5 rounded-lg"
                >
                  Keep shared
                </button>
              </div>
            </div>
          )}
          <div className="flex space-x-3 pt-4">
            <Button type="submit" loading={saving} className="flex-1" disabled={pendingUnshare}>
              Save Changes
            </Button>
            <Button type="button" variant="secondary" onClick={() => { setShowEditWishlist(false); setPendingUnshare(false); }}>
              Cancel
            </Button>
          </div>
        </form>
      </Modal>

      {/* Edit Item Modal */}
      {editItem && (
        <Modal
          isOpen={showEditItem}
          onClose={() => { setShowEditItem(false); setEditItem(null); setEditFetchError(''); }}
          title="Edit Item"
        >
          <form onSubmit={handleSaveEditItem} className="space-y-4">
            <Input
              label="Item Name"
              value={editItem.title}
              onChange={(e) => setEditItem({ ...editItem, title: e.target.value })}
              required
            />
            <Textarea
              label="Description"
              value={editItem.description || ''}
              onChange={(e) => setEditItem({ ...editItem, description: e.target.value })}
              rows={2}
            />

            {/* Money goal: show goal amount + currency */}
            {editItem.item_type === 'money_goal' ? (
              <div className="space-y-3">
                <div className="grid grid-cols-2 gap-3">
                  <Input
                    label="Goal Amount"
                    type="number"
                    step="0.01"
                    min="0.01"
                    required
                    value={editItem.goal_amount != null ? String(editItem.goal_amount) : ''}
                    onChange={(e) => setEditItem({ ...editItem, goal_amount: e.target.value })}
                    placeholder="500.00"
                  />
                  <div>
                    <label className="block text-xs font-medium uppercase tracking-wide text-text-secondary mb-1">Currency</label>
                    <CurrencySelect
                      value={editItem.currency || user?.preferred_currency || 'USD'}
                      onChange={(val) => setEditItem({ ...editItem, currency: val })}
                      preferredCurrency={user?.preferred_currency ?? undefined}
                    />
                  </div>
                </div>
                <label className="flex items-start gap-2 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={editItem.hide_goal_progress ?? true}
                    onChange={(e) => setEditItem({ ...editItem, hide_goal_progress: e.target.checked })}
                    className="mt-0.5 rounded border-gray-300 text-goblin-600 focus:ring-goblin-500"
                  />
                  <div>
                    <span className="text-sm font-medium text-gray-900 dark:text-gray-100">Hide contribution progress from me</span>
                    <p className="text-xs text-text-muted">You won't see how much has been raised until the end date (if set) or until you disable this. Contributors can always see progress.</p>
                  </div>
                </label>
                <div>
                  <label className="block text-xs font-medium uppercase tracking-wide text-text-secondary mb-1">Contribution end date (optional)</label>
                  <input
                    type="datetime-local"
                    value={editItem.contribution_end_date ? editItem.contribution_end_date.slice(0, 16) : ''}
                    onChange={(e) => setEditItem({ ...editItem, contribution_end_date: e.target.value })}
                    className="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-text-primary focus:outline-none focus:ring-2 focus:ring-goblin-500"
                  />
                  <p className="text-xs text-text-muted mt-1">Contributions close after this date. Progress will be revealed to you automatically.</p>
                </div>
                <label className="flex items-start gap-2 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={editItem.cap_at_goal ?? false}
                    onChange={(e) => setEditItem({ ...editItem, cap_at_goal: e.target.checked })}
                    className="mt-0.5 rounded border-gray-300 text-goblin-600 focus:ring-goblin-500"
                  />
                  <div>
                    <span className="text-sm font-medium text-gray-900 dark:text-gray-100">Don't allow contributions to exceed the goal</span>
                    <p className="text-xs text-text-muted">Contributors will be blocked once the target amount is reached.</p>
                  </div>
                </label>
              </div>
            ) : (
              <>
                <div className="space-y-1">
                  <label className="block text-sm font-medium text-gray-700 dark:text-gray-300">URL (optional)</label>
                  <div className="flex gap-2">
                    <input
                      type="text"
                      value={editItem.url || ''}
                      onChange={(e) => setEditItem({ ...editItem, url: e.target.value })}
                      onBlur={(e) => {
                        const fixed = ensureHttps(e.target.value.trim());
                        if (fixed !== (editItem.url || '')) setEditItem((prev: any) => ({ ...prev, url: fixed }));
                      }}
                      placeholder="https://www.example.com/product"
                      className="block w-full rounded-lg border border-gray-300 bg-white px-3 py-2 text-gray-900 shadow-sm placeholder-gray-400 focus:border-goblin-500 focus:outline-none focus:ring-1 focus:ring-goblin-500 dark:border-gray-600 dark:bg-gray-800 dark:text-gray-100 dark:placeholder-gray-500 dark:focus:border-goblin-400 dark:focus:ring-goblin-400"
                    />
                    <Button
                      type="button"
                      variant="secondary"
                      size="sm"
                      onClick={handleEditFetchUrl}
                      loading={editFetching}
                      disabled={!editItem.url || editFetching}
                      className="whitespace-nowrap"
                    >
                      🔍 Fetch
                    </Button>
                  </div>
                  {editFetching && editFetchMessage && (
                    <p className="text-sm text-blue-600 dark:text-blue-400 flex items-center gap-1">
                      <span className="inline-block animate-spin">⏳</span> {editFetchMessage}
                    </p>
                  )}
                  {!editFetching && editFetchError && renderFetchError(editFetchError, handleEditFetchUrl)}
                </div>
                <div className="grid grid-cols-2 gap-3">
                  <Input
                    label="Price"
                    type="number"
                    step="0.01"
                    value={editItem.price}
                    onChange={(e) => setEditItem({ ...editItem, price: e.target.value })}
                    placeholder="0.00"
                  />
                  <div>
                    <label className="block text-xs font-medium uppercase tracking-wide text-text-secondary mb-1">Currency</label>
                    <CurrencySelect
                      value={editItem.currency || user?.preferred_currency || 'USD'}
                      onChange={(val) => setEditItem({ ...editItem, currency: val })}
                      preferredCurrency={user?.preferred_currency ?? undefined}
                    />
                  </div>
                </div>
              </>
            )}
            <Select
              label="Priority"
              value={editItem.priority}
              onChange={(e) => setEditItem({ ...editItem, priority: parseInt(e.target.value) })}
              options={priorityOptions}
            />
            <Textarea
              label="Private Notes"
              value={editItem.notes || ''}
              onChange={(e) => setEditItem({ ...editItem, notes: e.target.value })}
              rows={2}
            />
            <div className="flex space-x-3 pt-4">
              <Button type="submit" loading={saving} className="flex-1">
                Save Changes
              </Button>
              <Button type="button" variant="secondary" onClick={() => { setShowEditItem(false); setEditItem(null); }}>
                Cancel
              </Button>
            </div>
          </form>
        </Modal>
      )}

      {/* Price History Modal */}
      <Modal
        isOpen={!!priceHistoryItem}
        onClose={() => { setPriceHistoryItem(null); setPriceHistory(null); }}
        title={priceHistoryItem ? `Price history — ${priceHistoryItem.title}` : 'Price history'}
      >
        <div className="min-h-[200px]">
          {priceHistoryLoading ? (
            <div className="flex justify-center items-center py-16"><LoadingSpinner size="lg" /></div>
          ) : priceHistory ? (
            <PriceHistoryChart history={priceHistory.history} currency={priceHistory.currency} />
          ) : null}
        </div>
      </Modal>

      {/* Delete Item Confirmation Modal */}
      <Modal
        isOpen={!!deleteConfirmItem}
        onClose={() => setDeleteConfirmItem(null)}
        title="Remove item?"
      >
        <div className="space-y-4">
          <p className="text-text-secondary text-sm">
            Remove <span className="font-semibold text-text-primary">"{deleteConfirmItem?.title}"</span> from your wishlist? This can't be undone.
          </p>
          <div className="flex gap-3 pt-1">
            <Button
              variant="danger"
              className="flex-1"
              onClick={() => deleteConfirmItem && handleDeleteItem(deleteConfirmItem.id)}
            >
              Remove item
            </Button>
            <Button variant="secondary" onClick={() => setDeleteConfirmItem(null)}>
              Cancel
            </Button>
          </div>
        </div>
      </Modal>

      {/* Share Modal */}
      <Modal
        isOpen={showShareModal}
        onClose={() => {
          // Escape while the deactivate question is open belongs to that question.
          if (guestShareToDeactivate !== null) return;
          setShowShareModal(false);
          setLatestInviteUrl('');
          setLatestGuestShareUrl('');
          setGroupShareMsg({ type: '', text: '' });
          setShareTab('people');
          setAddCollabUsername('');
          setAddCollabError('');
        }}
        title="Share Wishlist"
      >
        <div className="space-y-4">
          {/* Tab selector */}
          <div className="flex rounded-lg overflow-hidden border border-border">
            <button type="button" onClick={() => setShareTab('people')}
              className={`flex-1 py-2 text-sm font-medium transition-colors ${shareTab === 'people' ? 'bg-goblin-600 text-white' : 'bg-surface text-text-muted hover:bg-surface-overlay'}`}>
              👥 People
            </button>
            <button type="button" onClick={() => setShareTab('group')}
              className={`flex-1 py-2 text-sm font-medium transition-colors ${shareTab === 'group' ? 'bg-goblin-600 text-white' : 'bg-surface text-text-muted hover:bg-surface-overlay'}`}>
              🏠 Groups
            </button>
            <button type="button" onClick={() => setShareTab('guest')}
              className={`flex-1 py-2 text-sm font-medium transition-colors ${shareTab === 'guest' ? 'bg-goblin-600 text-white' : 'bg-surface text-text-muted hover:bg-surface-overlay'}`}>
              <span className="inline-flex items-center justify-center gap-1.5"><Link2 className="h-4 w-4" aria-hidden="true" />Anyone with the link</span>
            </button>
          </div>
          {shareTab === 'people' && (
            <p className="text-xs text-text-muted -mt-1">Add specific people by username or email — they'll need a GiftGoblin account.</p>
          )}
          {shareTab === 'group' && (
            <p className="text-xs text-text-muted -mt-1">Share with all members of one of your groups — they'll need to log in.</p>
          )}

          {/* People tab */}
          {shareTab === 'people' && (
            <div className="space-y-4">
              {/* Add collaborator form */}
              <div className="space-y-2">
                <div className="flex flex-wrap gap-2">
                  <input
                    type="text"
                    placeholder="Username or email"
                    value={addCollabUsername}
                    onChange={e => { setAddCollabUsername(e.target.value); setAddCollabError(''); }}
                    onKeyDown={e => e.key === 'Enter' && handleAddCollaborator()}
                    className="flex-1 min-w-[10rem] rounded-lg border border-border bg-surface px-3 py-2 text-sm text-text-primary placeholder-text-muted focus:outline-none focus:ring-2 focus:ring-goblin-500"
                  />
                  <select
                    value={addCollabPermission}
                    onChange={e => setAddCollabPermission(e.target.value as import('../types').PermissionLevel)}
                    className="rounded-lg border border-border bg-surface px-2 py-2 text-sm text-text-primary focus:outline-none focus:ring-2 focus:ring-goblin-500"
                  >
                    <option value="viewer">👁 Viewer</option>
                    <option value="editor">✏ Editor</option>
                    <option value="manager">⚙ Manager</option>
                  </select>
                  <Button onClick={handleAddCollaborator} disabled={addCollabSaving || !addCollabUsername.trim()}>
                    {addCollabSaving ? '…' : 'Add'}
                  </Button>
                </div>
                <div className="text-xs text-text-muted">
                  {addCollabPermission === 'viewer' && '👁 Viewer — can view items, reserve or mark as purchased'}
                  {addCollabPermission === 'editor' && '✏ Editor — can add, edit, and delete items'}
                  {addCollabPermission === 'manager' && '⚙ Manager — editor + can add/remove other collaborators'}
                </div>
                {addCollabError && <p className="text-sm text-red-500">{addCollabError}</p>}
              </div>

              {/* Collaborators list */}
              {collabLoading ? (
                <p className="text-sm text-text-muted text-center py-2">Loading…</p>
              ) : collaborators.length === 0 ? (
                <p className="text-sm text-text-muted text-center py-2">No collaborators yet. Add someone above.</p>
              ) : (
                <ul className="space-y-2">
                  {collaborators.map(c => (
                    <li key={c.user_id} className="flex items-center gap-3 rounded-lg border border-border bg-surface-overlay px-3 py-2">
                      {c.avatar_url
                        ? <img src={c.avatar_url} alt="" className="w-7 h-7 rounded-full shrink-0" />
                        : <div className="w-7 h-7 rounded-full bg-goblin-100 dark:bg-goblin-900/50 flex items-center justify-center text-sm shrink-0">{c.username[0].toUpperCase()}</div>
                      }
                      <div className="flex-1 min-w-0">
                        <p className="text-sm font-medium text-text-primary truncate">{c.full_name || c.username}</p>
                        {c.full_name && <p className="text-xs text-text-muted">@{c.username}</p>}
                      </div>
                      <select
                        value={c.permission_level}
                        onChange={e => handleUpdateCollaborator(c.user_id, e.target.value as import('../types').PermissionLevel)}
                        className="text-xs rounded border border-border bg-surface px-1.5 py-1 text-text-primary focus:outline-none focus:ring-1 focus:ring-goblin-500"
                      >
                        <option value="viewer">👁 Viewer</option>
                        <option value="editor">✏ Editor</option>
                        <option value="manager">⚙ Manager</option>
                      </select>
                      <button
                        onClick={() => setConfirmDialog({
                          isOpen: true,
                          title: 'Remove Collaborator',
                          message: `Remove ${c.username} as a collaborator? They will lose access to this wishlist.`,
                          confirmLabel: 'Remove',
                          onConfirm: () => { closeConfirm(); handleRemoveCollaborator(c.user_id, c.username); },
                        })}
                        className="text-red-400 hover:text-red-600 text-sm px-1"
                        title="Remove collaborator"
                      >✕</button>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}

          {shareTab === 'guest' && (
            <div className="space-y-4">
              <p className="text-sm text-text-secondary">
                Anyone with this link can see this list and reserve or buy items. They do not need an account.
              </p>
              {latestGuestShareUrl && (
                <div className="rounded-lg border border-goblin-200 dark:border-goblin-800 bg-goblin-50 dark:bg-goblin-900/30 p-3 space-y-2">
                  <p className="text-sm font-medium text-goblin-800 dark:text-goblin-300">New link</p>
                  <p className="text-xs break-all text-goblin-700 dark:text-goblin-400">{latestGuestShareUrl}</p>
                  <Button variant="secondary" onClick={() => handleCopyGuestShare(latestGuestShareUrl)}>Copy Link</Button>
                </div>
              )}
              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <p className="text-sm font-medium text-text-primary">Existing links</p>
                </div>
                {guestShares.filter(s => s.is_active).length === 0 ? (
                  <p className="text-sm text-text-muted">No links created yet.</p>
                ) : (
                  <div className="space-y-2 max-h-56 overflow-y-auto">
                    {guestShares.filter(s => s.is_active).map(share => {
                      const fullUrl = share.guest_url.startsWith('http') ? share.guest_url : `${publicOrigin()}${share.guest_url}`;
                      return (
                        <div key={share.id} className="rounded-lg border border-border p-3 space-y-2">
                          <div className="flex items-center justify-between text-sm">
                            <span className="font-medium text-text-primary">{share.label || 'Link without a label'}</span>
                            <span className="text-text-secondary text-xs">Created {new Date(share.created_at).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })}</span>
                          </div>
                          <p className="text-sm text-text-secondary">
                            {(share.claim_count ?? 0) === 0
                              ? 'No claims yet'
                              : `${share.claim_count} ${share.claim_count === 1 ? 'claim' : 'claims'} so far`}
                          </p>
                          <p className="text-xs break-all text-text-secondary">{fullUrl}</p>
                          <div className="flex space-x-2">
                            <Button size="sm" variant="secondary" className="min-h-[44px]" onClick={() => handleCopyGuestShare(fullUrl)}>Copy</Button>
                            <Button size="sm" variant="danger" className="min-h-[44px]" onClick={() => setGuestShareToDeactivate(share.id)}>Deactivate</Button>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
              <div className="space-y-2 pt-2">
                <label htmlFor="guest-share-label" className="block text-sm font-medium text-text-primary">Label (optional)</label>
                <input
                  id="guest-share-label"
                  ref={guestLabelRef}
                  type="text"
                  maxLength={100}
                  value={guestShareLabel}
                  onChange={(e) => setGuestShareLabel(e.target.value)}
                  aria-describedby="guest-share-label-hint"
                  className="block w-full min-h-[44px] rounded-lg border border-border bg-surface px-3 py-2 text-base text-text-primary placeholder-text-muted focus:border-goblin-500 focus:outline-none focus-visible:ring-2 focus-visible:ring-goblin-500"
                />
                <p id="guest-share-label-hint" className="text-sm text-text-secondary">For example, Nan's side of the family.</p>
                <div className="flex space-x-3">
                  <Button onClick={handleCreateGuestShare} loading={guestShareCreating} className="flex-1">
                    Create link
                  </Button>
                  <Button variant="secondary" onClick={() => setShowShareModal(false)}>Cancel</Button>
                </div>
              </div>
            </div>
          )}

          {shareTab === 'group' && (
            <div className="space-y-4">
              <p className="text-sm text-text-muted">
                Share this wishlist with everyone in a group at once. Each member will see it in their "Shared With Me" page.
              </p>

              {/* Currently shared groups */}
              {wishlist.group_shares && wishlist.group_shares.length > 0 && (
                <div>
                  <p className="text-xs font-semibold text-text-secondary uppercase tracking-wide mb-2">Currently shared with</p>
                  <div className="space-y-1.5">
                    {wishlist.group_shares.map((gs: { group_id: number; group_name: string }) => (
                      <div key={gs.group_id} className="flex items-center justify-between rounded-lg bg-surface-overlay px-3 py-2">
                        <span className="text-sm font-medium text-text-primary">👥 {gs.group_name}</span>
                        <button
                          onClick={() => setConfirmDialog({
                            isOpen: true,
                            title: `Remove from "${gs.group_name}"`,
                            message: `Members of "${gs.group_name}" will lose access to this wishlist.`,
                            confirmLabel: 'Remove',
                            onConfirm: () => { closeConfirm(); handleUnshareFromGroup(gs.group_id, gs.group_name); },
                          })}
                          disabled={removingGroupId === gs.group_id}
                          className="text-xs text-red-500 hover:text-red-700 dark:hover:text-red-400 font-medium disabled:opacity-50"
                        >
                          {removingGroupId === gs.group_id ? 'Removing…' : 'Remove'}
                        </button>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {groups.length === 0 ? (
                <p className="text-sm text-text-muted italic">You're not a member of any groups yet.</p>
              ) : (
                <>
                  <div>
                    <label className="block text-sm font-medium text-text-secondary mb-1">Share with a group</label>
                    <select
                      value={selectedGroupId}
                      onChange={(e) => {
                        setSelectedGroupId(e.target.value === '' ? '' : Number(e.target.value));
                        setGroupShareMsg({ type: '', text: '' });
                      }}
                      className="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-text-primary focus:border-goblin-500 focus:outline-none focus:ring-1 focus:ring-goblin-500"
                    >
                      <option value="">Choose a group…</option>
                      {groups
                        .filter(g => !(wishlist.group_shares || []).some((gs: any) => gs.group_id === g.id))
                        .map(g => (
                          <option key={g.id} value={g.id}>
                            {g.name} ({g.member_count} member{g.member_count !== 1 ? 's' : ''})
                          </option>
                        ))}
                    </select>
                  </div>
                  {groupShareMsg.text && (
                    <p className={`text-sm ${groupShareMsg.type === 'success' ? 'text-green-600 dark:text-green-400' : 'text-red-500'}`}>
                      {groupShareMsg.text}
                    </p>
                  )}
                  <div className="flex space-x-3 pt-2">
                    <Button
                      onClick={handleShareWithGroup}
                      loading={groupSharing}
                      disabled={!selectedGroupId}
                      className="flex-1"
                    >
                      Share with Group
                    </Button>
                    <Button variant="secondary" onClick={() => setShowShareModal(false)}>Cancel</Button>
                  </div>
                </>
              )}
            </div>
          )}
        </div>
      </Modal>
      <ConfirmModal
        isOpen={guestShareToDeactivate !== null}
        onClose={() => setGuestShareToDeactivate(null)}
        onConfirm={() => guestShareToDeactivate !== null && handleDeactivateGuestShare(guestShareToDeactivate)}
        title="Stop this link working?"
        message="The link stops working for everyone who has it. People who used it will no longer be able to open the list or manage their claims."
        confirmLabel="Deactivate link"
        returnFocusRef={guestLabelRef}
      />

      {/* Contribution Modal */}
      {contributeItem && (
        <Modal
          isOpen={!!contributeItem}
          onClose={() => setContributeItem(null)}
          title={`Contribute to "${contributeItem.title}"`}
        >
          <div className="space-y-4">
            {/* Quick-amount buttons */}
            {contributeItem.goal_amount && (
              <div>
                <p className="text-xs text-text-muted mb-2">Quick amounts</p>
                <div className="flex gap-2">
                  {[0.1, 0.25, 0.5].map(pct => {
                    const amt = Math.round(contributeItem.goal_amount * pct);
                    return (
                      <button
                        key={pct}
                        type="button"
                        onClick={() => setContributeAmount(String(amt))}
                        className="flex-1 py-1.5 px-2 rounded-lg border border-border text-sm text-text-secondary hover:bg-surface-overlay hover:border-goblin-500 transition-colors"
                      >
                        {contributeItem.currency} {amt}
                      </button>
                    );
                  })}
                </div>
              </div>
            )}
            <Input
              label="Amount"
              type="number"
              step="0.01"
              min="0.01"
              required
              value={contributeAmount}
              onChange={(e) => setContributeAmount(e.target.value)}
              placeholder="0.00"
            />
            <Textarea
              label="Note (optional)"
              value={contributeMessage}
              onChange={(e) => setContributeMessage(e.target.value)}
              placeholder="Good luck with the trip!"
              rows={2}
            />
            <label className="flex items-center gap-2 text-sm text-text-secondary cursor-pointer">
              <input
                type="checkbox"
                checked={contributeAnonymous}
                onChange={(e) => setContributeAnonymous(e.target.checked)}
                className="rounded border-gray-300 text-goblin-600 focus:ring-goblin-500"
              />
              Contribute anonymously
            </label>
            <div className="flex gap-3 pt-1">
              <Button className="flex-1" onClick={handleContribute} loading={contributeSaving} disabled={!contributeAmount || parseFloat(contributeAmount) <= 0}>
                Contribute →
              </Button>
              <Button variant="secondary" onClick={() => setContributeItem(null)}>Cancel</Button>
            </div>
          </div>
        </Modal>
      )}

      {/* Item Detail Modal */}
      {detailItem && (
        <Modal
          isOpen={!!detailItem}
          onClose={() => setDetailItem(null)}
          title={detailItem.title}
        >
          <div className="space-y-4">
            {detailItem.image_url && (
              <img
                src={detailItem.image_url}
                alt={detailItem.title}
                className="w-full max-h-64 object-contain rounded-lg bg-gray-50 dark:bg-gray-900"
                loading="lazy"
                onError={(e) => { (e.target as HTMLImageElement).style.display = 'none'; }}
              />
            )}

            <div className="flex items-center justify-between">
              {renderPriorityBadge(detailItem.priority)}
              {(detailItem.price || detailItem.converted_price) && (
                <span className="text-2xl font-bold text-goblin-400">
                  {displayPrice(detailItem)}
                </span>
              )}
            </div>

            {detailItem.url && getHostname(detailItem.url) && (
              <span className="flex items-center gap-1.5 text-xs text-text-muted">
                <img
                  src={`https://www.google.com/s2/favicons?domain=${getHostname(detailItem.url)}&sz=16`}
                  alt=""
                  className="w-3.5 h-3.5 flex-shrink-0"
                  onError={(e) => { (e.target as HTMLImageElement).style.display = 'none'; }}
                />
                {getHostname(detailItem.url)}
              </span>
            )}

            {detailItem.description && (
              <div>
                <p className="text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wide mb-1">Description</p>
                <p className="text-sm text-gray-700 dark:text-gray-300 whitespace-pre-line leading-relaxed">
                  {detailItem.description}
                </p>
              </div>
            )}

            {!wishlist.is_owner && detailItem.notes && (
              <div className="flex items-start gap-2 bg-amber-50 dark:bg-amber-900/30 border-2 border-amber-300 dark:border-amber-700 rounded-lg px-3 py-2.5">
                <span className="text-lg leading-none flex-shrink-0">📝</span>
                <div>
                  <p className="text-xs font-bold text-amber-800 dark:text-amber-200 uppercase tracking-wide mb-1">Please check before buying</p>
                  <p className="text-sm text-amber-900 dark:text-amber-100 whitespace-pre-line font-medium">
                    {detailItem.notes}
                  </p>
                </div>
              </div>
            )}
            {wishlist.is_owner && detailItem.notes && (
              <div>
                <p className="text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wide mb-1">Notes</p>
                <p className="text-sm text-gray-700 dark:text-gray-300 whitespace-pre-line">
                  {detailItem.notes}
                </p>
              </div>
            )}

            {/* Voucher purchase history */}
            {detailItem.item_type === 'voucher' && !wishlist.is_owner && (
              <div>
                <p className="text-sm font-medium text-green-600 dark:text-green-400">
                  {detailItem.purchase_count
                    ? `🎟️ Bought ${detailItem.purchase_count} time${detailItem.purchase_count !== 1 ? 's' : ''}`
                    : 'Nobody has bought this yet'}
                </p>
                {Array.isArray(detailItem.purchase_history) && detailItem.purchase_history.length > 0 && (
                  <ul className="mt-1 text-xs text-text-muted space-y-0.5">
                    {detailItem.purchase_history.slice(0, 10).map((p: any, i: number) => (
                      <li key={i}>{formatRelativeTime(p.purchased_at)}{p.quantity > 1 ? ` · ×${p.quantity}` : ''}</li>
                    ))}
                  </ul>
                )}
              </div>
            )}

            {/* Status */}
            {detailItem.item_type !== 'voucher' && (detailItem.my_reservation_quantity ?? 0) > 0 && (
              <p className="text-sm text-blue-600 dark:text-blue-400 font-medium">
                🔒 You've reserved this{detailItem.my_reservation_expires_at ? ` until ${formatExpiry(detailItem.my_reservation_expires_at)}` : ''}
                <span className="block text-xs font-normal text-text-muted">If it isn&apos;t bought by then, it becomes available to others again.</span>
              </p>
            )}
            {detailItem.marked_bought && (wishlist.is_owner || wishlist.can_edit) && (
              <p className="text-sm text-green-600 dark:text-green-400 font-medium">
                ✓ Bought{(detailItem.bought_by_me ? ' by you' : detailItem.bought_by_name ? ` by ${detailItem.bought_by_name}` : '')}
                {detailItem.bought_by_email && (
                  <> · <a href={`mailto:${detailItem.bought_by_email}`} className="underline">{detailItem.bought_by_email}</a></>
                )}
              </p>
            )}
            {detailItem.item_type !== 'voucher' && detailItem.is_purchased && !(detailItem.marked_bought && (wishlist.is_owner || wishlist.can_edit)) && (
              <p className="text-sm text-green-600 dark:text-green-400 font-medium">✓ Someone bought this!</p>
            )}
            {detailItem.item_type !== 'voucher' && detailItem.is_fully_claimed && !detailItem.is_purchased && !detailItem.my_reservation_quantity && (
              <p className="text-sm text-amber-600 dark:text-amber-400 font-medium">⚠ Fully reserved by others</p>
            )}

            {/* Actions */}
            <div className="flex flex-wrap gap-2 pt-2 border-t border-gray-100 dark:border-gray-700">
              {detailItem.url && (
                <a
                  href={detailItem.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1 px-3 py-2 rounded-lg bg-blue-50 dark:bg-blue-900/30 text-blue-600 dark:text-blue-400 text-sm font-medium hover:bg-blue-100 dark:hover:bg-blue-900/50 transition-colors"
                >
                  View Product →
                </a>
              )}
              {!wishlist.is_owner && detailItem.item_type === 'voucher' && (
                <>
                  <Button size="sm" onClick={() => withNotesConfirm(detailItem, () => { handlePurchase(detailItem.id); setDetailItem(null); }, "I've checked, buy it")}>
                    🎟️ Buy This
                  </Button>
                  {!!detailItem.my_purchase_quantity && (
                    <Button size="sm" variant="secondary" onClick={() => { handleUnpurchase(detailItem.id); setDetailItem(null); }}>
                      Undo My Last Purchase
                    </Button>
                  )}
                </>
              )}
              {!wishlist.is_owner && detailItem.item_type !== 'voucher' && (
                <>
                  {!detailItem.my_purchase_quantity && (
                    detailItem.my_reservation_quantity ? (
                      <Button size="sm" variant="secondary" onClick={() => { handleUnreserve(detailItem.id); setDetailItem(null); }}>
                        Cancel Reservation
                      </Button>
                    ) : !detailItem.is_fully_claimed && (
                      <Button size="sm" variant="secondary" title={`Reserve for ${RESERVATION_DAYS} days`} onClick={() => withNotesConfirm(detailItem, () => { handleReserve(detailItem.id); setDetailItem(null); }, "I've checked, reserve it")}>
                        🔒 Reserve
                      </Button>
                    )
                  )}
                  {!detailItem.my_purchase_quantity ? (
                    (!detailItem.is_fully_claimed || detailItem.my_reservation_quantity) && (
                      <Button size="sm" onClick={() => withNotesConfirm(detailItem, () => { handlePurchase(detailItem.id); setDetailItem(null); }, "I've checked, buy it")}>
                        🎁 I Bought This
                      </Button>
                    )
                  ) : (
                    <Button size="sm" variant="secondary" onClick={() => { handleUnpurchase(detailItem.id); setDetailItem(null); }}>
                      Undo Purchase
                    </Button>
                  )}
                </>
              )}
              {(wishlist.is_owner || wishlist.can_edit) && (
                <>
                  <Button size="sm" variant="secondary" onClick={() => { handleOpenEditItem(detailItem); setDetailItem(null); }}>
                    Edit
                  </Button>
                  {detailItem.item_type !== 'voucher' && !detailItem.marked_bought && (
                    <Button size="sm" variant="secondary" onClick={() => { handleBoughtBySelf(detailItem); setDetailItem(null); }}>
                      🙋 I bought it myself
                    </Button>
                  )}
                  {detailItem.item_type !== 'voucher' && (
                    <Button size="sm" variant="secondary" onClick={() => { setMarkBoughtItem(detailItem); setDetailItem(null); }}>
                      {detailItem.marked_bought ? '🎁 Bought by…' : '🎁 Mark as bought'}
                    </Button>
                  )}
                  <Button size="sm" variant="danger" onClick={() => { setDetailItem(null); setDeleteConfirmItem({ id: detailItem.id, title: detailItem.title }); }}>
                    Delete
                  </Button>
                </>
              )}
            </div>
          </div>
        </Modal>
      )}

      <MarkBoughtModal
        item={markBoughtItem}
        onClose={() => setMarkBoughtItem(null)}
        onSaved={(message, newAchievements) => {
          setMarkBoughtItem(null);
          fetchWishlist();
          addToast({ icon: '🎁', message, label: '' });
          newAchievements?.forEach((a: any) => addToast({ icon: a.icon, message: `${a.name} (+${a.points} pts)`, variant: 'achievement' }));
        }}
      />

      <ConfirmModal
        isOpen={confirmDialog.isOpen}
        onClose={closeConfirm}
        onConfirm={confirmDialog.onConfirm}
        title={confirmDialog.title}
        message={confirmDialog.message}
        confirmLabel={confirmDialog.confirmLabel}
      />
    </Layout>
  );
}
