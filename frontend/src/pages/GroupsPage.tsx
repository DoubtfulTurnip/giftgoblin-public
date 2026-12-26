import React, { useState, useEffect } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { Layout, PageHeader, EmptyState } from '../components/Layout';
import { Card, CardContent, CardHeader, Button, Input, Modal, Alert, LoadingSpinner, Badge, UserAvatar, ConfirmModal } from '../components/ui';
import api from '../services/api';
import { useToast } from '../context/ToastContext';
import { UserGroup, UserGroupDetail, GroupWishlist } from '../types';
const FALLBACK_AVATAR = '/fav.png';
import { formatPrice } from '../utils/currency';
import { CreateSantaModal } from '../components/santa/organiser/CreateSantaModal';
import { OpenMyPageButton } from '../components/santa/organiser/OpenMyPageButton';

export function GroupsPage() {
  const queryClient = useQueryClient();
  const invites = useQuery({ queryKey: ['groupInvites'], queryFn: async () => (await api.axios.get<Array<{id: number; group_name: string}>>('/api/groups/invites')).data });
  const respond = useMutation({
    mutationFn: ({id, answer}: {id: number; answer: 'accept' | 'decline'}) => api.axios.post('/api/groups/invites/' + id + '/' + answer),
    onSuccess: () => { invites.refetch(); queryClient.invalidateQueries({queryKey: ['userGroups']}); },
    onError: () => setError('Could not update the group invitation. Please try again.'),
  });
  const [searchParams] = useSearchParams();
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [selectedGroupId, setSelectedGroupId] = useState<number | null>(null);
  const [activeTab, setActiveTab] = useState<'wishlists' | 'events' | 'members'>('wishlists');
  const [newGroupName, setNewGroupName] = useState('');
  const [newGroupDesc, setNewGroupDesc] = useState('');
  const [addMemberInput, setAddMemberInput] = useState('');
  const { addToast } = useToast();
  const [error, setError] = useState('');

  const [confirmDialog, setConfirmDialog] = useState<{
    isOpen: boolean; title: string; message: string; confirmLabel: string; onConfirm: () => void;
  }>({ isOpen: false, title: '', message: '', confirmLabel: 'Confirm', onConfirm: () => {} });

  const closeConfirm = () => setConfirmDialog(d => ({ ...d, isOpen: false }));

  // Secret Santa state
  const [showSSModal, setShowSSModal] = useState(false);

  // Pre-select group from URL param (e.g. back-nav from a wishlist)
  useEffect(() => {
    const preselect = searchParams.get('selected');
    if (preselect) {
      setSelectedGroupId(parseInt(preselect));
      if (searchParams.get('tab') === 'events') setActiveTab('events');
    }
  }, []);

  const { data: groups = [], isLoading } = useQuery({
    queryKey: ['userGroups'],
    queryFn: () => api.getMyGroups(),
  });

  const { data: groupDetail, isLoading: loadingDetail } = useQuery({
    queryKey: ['userGroup', selectedGroupId],
    queryFn: () => api.getUserGroup(selectedGroupId!),
    enabled: selectedGroupId !== null,
  });

  const { data: groupWishlists = [], isLoading: loadingWishlists } = useQuery({
    queryKey: ['groupWishlists', selectedGroupId],
    queryFn: () => api.getGroupWishlists(selectedGroupId!),
    enabled: selectedGroupId !== null,
  });

  const createMutation = useMutation({
    mutationFn: ({ name, description }: { name: string; description?: string }) =>
      api.createUserGroup(name, description),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['userGroups'] });
      setShowCreateModal(false);
      setNewGroupName('');
      setNewGroupDesc('');
      addToast({ icon: '✓', message: 'Group created!', label: '' });
    },
    onError: (err: any) => setError(err.response?.data?.detail || 'Failed to create group'),
  });

  const deleteMutation = useMutation({
    mutationFn: (groupId: number) => api.deleteUserGroup(groupId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['userGroups'] });
      if (selectedGroupId) setSelectedGroupId(null);
      addToast({ icon: '✓', message: 'Group deleted.', label: '' });
    },
    onError: (err: any) => setError(err.response?.data?.detail || 'Failed to delete group'),
  });

  const leaveMutation = useMutation({
    mutationFn: (groupId: number) => api.leaveGroup(groupId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['userGroups'] });
      if (selectedGroupId) setSelectedGroupId(null);
      addToast({ icon: '✓', message: 'You have left the group.', label: '' });
    },
    onError: (err: any) => setError(err.response?.data?.detail || 'Failed to leave group'),
  });

  const addMemberMutation = useMutation({
    mutationFn: ({ groupId, usernameOrEmail }: { groupId: number; usernameOrEmail: string }) =>
      api.addUserGroupMember(groupId, usernameOrEmail),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['userGroup', selectedGroupId] });
      setAddMemberInput('');
      addToast({ icon: '✓', message: 'Invite sent! They will receive a notification to accept or decline.', label: '' });
    },
    onError: (err: any) => setError(err.response?.data?.detail || 'Failed to send invite'),
  });

  const removeMemberMutation = useMutation({
    mutationFn: ({ groupId, userId }: { groupId: number; userId: number }) =>
      api.removeUserGroupMember(groupId, userId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['userGroup', selectedGroupId] });
      addToast({ icon: '✓', message: 'Member removed.', label: '' });
    },
    onError: (err: any) => setError(err.response?.data?.detail || 'Failed to remove member'),
  });

  const { data: ssEvents = [] } = useQuery({
    queryKey: ['secretSantas', selectedGroupId],
    queryFn: () => api.listSecretSantas(selectedGroupId!),
    enabled: selectedGroupId !== null,
  });

  // Profile modal
  const [profileUserId, setProfileUserId] = useState<number | null>(null);
  const { data: profileData, isLoading: profileLoading } = useQuery({
    queryKey: ['userProfile', profileUserId],
    queryFn: () => api.getUserProfile(profileUserId!),
    enabled: profileUserId !== null,
  });
  const { data: profileAchievements } = useQuery({
    queryKey: ['userAchievements', profileUserId],
    queryFn: () => api.getUserAchievements(profileUserId!),
    enabled: profileUserId !== null && !profileData?.profile_hidden,
  });

  if (isLoading) {
    return (
      <Layout>
        <div className="flex justify-center py-12">
          <LoadingSpinner size="lg" />
        </div>
      </Layout>
    );
  }

  return (
    <Layout>
      <PageHeader
        title="My Groups"
        subtitle="Browse wishlists shared within your groups"
        action={
          <Button onClick={() => setShowCreateModal(true)}>+ New Group</Button>
        }
      />

      {invites.isError && <button className="underline" onClick={() => invites.refetch()}>Couldn’t load invitations. Retry</button>}
      {!!invites.data?.length && <section className="mb-5 rounded-lg border p-4"><h2>Group invitations</h2>
        {invites.data.map(invite => <div key={invite.id} className="flex items-center gap-3 mt-2">
          <span>{invite.group_name}</span>
          {(['accept', 'decline'] as const).map(answer => <Button key={answer} variant="secondary" disabled={respond.isPending} onClick={() => respond.mutate({id: invite.id, answer})}>{answer === 'accept' ? 'Accept' : 'Decline'}</Button>)}
        </div>)}</section>}
      {error && (
        <Alert variant="error" className="mb-4">
          {error}
          <button onClick={() => setError('')} className="ml-2 underline text-sm">Dismiss</button>
        </Alert>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Group list */}
        <div className="lg:col-span-1 space-y-3">
          {groups.length === 0 ? (
            <EmptyState
              icon="👥"
              title="No groups yet"
              description="Create a group to share wishlists and see each other's birthdays"
              action={<Button onClick={() => setShowCreateModal(true)}>Create Group</Button>}
            />
          ) : (
            groups.map((group) => (
              <Card
                key={group.id}
                className={`cursor-pointer transition-colors ${selectedGroupId === group.id ? 'ring-2 ring-goblin-500' : ''}`}
                onClick={() => { setSelectedGroupId(group.id); setActiveTab('wishlists'); }}
              >
                <CardContent className="p-4">
                  <div className="flex items-start justify-between">
                    <div>
                      <h3 className="font-semibold text-gray-900 dark:text-gray-100">{group.name}</h3>
                      {group.description && (
                        <p className="text-sm text-gray-500 dark:text-gray-400 mt-0.5 line-clamp-1">{group.description}</p>
                      )}
                      <p className="text-xs text-gray-400 mt-1">{group.member_count} member{group.member_count !== 1 ? 's' : ''}</p>
                    </div>
                    <Badge variant={group.is_owner ? 'success' : 'default'}>
                      {group.is_owner ? 'Owner' : 'Member'}
                    </Badge>
                  </div>
                </CardContent>
              </Card>
            ))
          )}
        </div>

        {/* Group detail panel */}
        <div className="lg:col-span-2">
          {selectedGroupId === null ? (
            <Card>
              <CardContent className="py-12 text-center text-gray-500 dark:text-gray-400">
                Select a group to view wishlists and members
              </CardContent>
            </Card>
          ) : loadingDetail ? (
            <div className="flex justify-center py-12"><LoadingSpinner /></div>
          ) : groupDetail ? (
            <Card>
              <CardHeader>
                <div className="flex items-center justify-between mb-3">
                  <div>
                    <h2 className="text-lg font-bold text-gray-900 dark:text-gray-100">{groupDetail.name}</h2>
                    {groupDetail.description && (
                      <p className="text-sm text-gray-500 dark:text-gray-400">{groupDetail.description}</p>
                    )}
                  </div>
                  <div className="flex space-x-2">
                    {groupDetail.is_owner ? (
                      <Button
                        variant="danger"
                        size="sm"
                        onClick={() => {
                          const memberCount = groupDetail.members?.length ?? 0;
                          const othersMsg = memberCount > 1
                            ? ` This will remove access for all ${memberCount - 1} other member(s).`
                            : '';
                          setConfirmDialog({
                            isOpen: true,
                            title: `Delete "${groupDetail.name}"`,
                            message: `Deleting this group will permanently remove it and all its shared wishlist connections.${othersMsg} This cannot be undone.`,
                            confirmLabel: 'Delete Group',
                            onConfirm: () => { deleteMutation.mutate(groupDetail.id); closeConfirm(); },
                          });
                        }}
                      >
                        Delete Group
                      </Button>
                    ) : (
                      <Button
                        variant="secondary"
                        size="sm"
                        onClick={() => {
                          const memberCount = groupDetail.members?.length ?? 0;
                          const message = memberCount === 1
                            ? `You are the only member of "${groupDetail.name}". Leaving will permanently delete the group.`
                            : `You will no longer have access to wishlists shared with this group.`;
                          setConfirmDialog({
                            isOpen: true,
                            title: `Leave "${groupDetail.name}"`,
                            message,
                            confirmLabel: 'Leave Group',
                            onConfirm: () => { leaveMutation.mutate(groupDetail.id); closeConfirm(); },
                          });
                        }}
                      >
                        Leave Group
                      </Button>
                    )}
                  </div>
                </div>

                {/* Tab switcher */}
                <div className="flex border-b border-gray-200 dark:border-gray-700 -mx-6 px-6">
                  <button
                    onClick={() => setActiveTab('wishlists')}
                    className={`px-4 py-2 text-sm font-medium border-b-2 -mb-px transition-colors ${
                      activeTab === 'wishlists'
                        ? 'border-goblin-500 text-goblin-600 dark:text-goblin-400'
                        : 'border-transparent text-gray-500 dark:text-gray-400 hover:text-gray-700 dark:hover:text-gray-300'
                    }`}
                  >
                    📋 Wishlists {groupWishlists.length > 0 && `(${groupWishlists.length})`}
                  </button>
                  <button
                    onClick={() => setActiveTab('events')}
                    className={`px-4 py-2 text-sm font-medium border-b-2 -mb-px transition-colors ${
                      activeTab === 'events'
                        ? 'border-goblin-500 text-goblin-600 dark:text-goblin-400'
                        : 'border-transparent text-gray-500 dark:text-gray-400 hover:text-gray-700 dark:hover:text-gray-300'
                    }`}
                  >
                    🎅 Events {ssEvents.length > 0 && `(${ssEvents.length})`}
                  </button>
                  {groupDetail.is_owner && (
                    <button
                      onClick={() => setActiveTab('members')}
                      className={`px-4 py-2 text-sm font-medium border-b-2 -mb-px transition-colors ${
                        activeTab === 'members'
                          ? 'border-goblin-500 text-goblin-600 dark:text-goblin-400'
                          : 'border-transparent text-gray-500 dark:text-gray-400 hover:text-gray-700 dark:hover:text-gray-300'
                      }`}
                    >
                      👥 Members &amp; Settings
                    </button>
                  )}
                </div>
              </CardHeader>

              <CardContent>
                {/* ── WISHLISTS TAB ── */}
                {activeTab === 'wishlists' && (
                  <>
                    {loadingWishlists ? (
                      <div className="flex justify-center py-8"><LoadingSpinner /></div>
                    ) : groupWishlists.length === 0 ? (
                      <div className="py-10 text-center text-gray-500 dark:text-gray-400">
                        <p className="text-4xl mb-3">🎁</p>
                        <p className="font-medium">No wishlists shared with this group yet</p>
                        <p className="text-sm mt-1">
                          Open one of your wishlists and share it with this group to get started.
                        </p>
                      </div>
                    ) : (
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                        {groupWishlists.map((wl: GroupWishlist) => (
                          <Link
                            key={wl.id}
                            to={`/wishlists/${wl.id}?from=group&groupId=${selectedGroupId}`}
                            className="block"
                          >
                            <div className="rounded-lg border border-gray-200 dark:border-gray-700 hover:border-goblin-400 dark:hover:border-goblin-500 p-4 transition-colors cursor-pointer hover:bg-gray-50 dark:hover:bg-gray-800/40">
                              <div className="flex items-start gap-3">
                                <img
                                  src={wl.owner_avatar_url || FALLBACK_AVATAR}
                                  referrerPolicy="no-referrer"
                                  alt={wl.owner_full_name || wl.owner}
                                  className="h-9 w-9 rounded-full object-cover flex-shrink-0 border border-gray-200 dark:border-gray-600"
                                  onError={(e) => { (e.target as HTMLImageElement).src = FALLBACK_AVATAR; }}
                                />
                                <div className="min-w-0 flex-1">
                                  <p className="font-medium text-gray-900 dark:text-gray-100 truncate">{wl.name}</p>
                                  <p className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">
                                    {wl.owner_full_name || wl.owner}
                                    {wl.is_own && <span className="ml-1 text-goblin-500">(you)</span>}
                                  </p>
                                  {wl.description && (
                                    <p className="text-xs text-gray-400 dark:text-gray-500 mt-1 line-clamp-1">{wl.description}</p>
                                  )}
                                  <p className="text-xs text-gray-400 dark:text-gray-500 mt-1">
                                    {wl.item_count} item{wl.item_count !== 1 ? 's' : ''}
                                  </p>
                                </div>
                                <span className="text-goblin-500 text-sm flex-shrink-0">→</span>
                              </div>
                            </div>
                          </Link>
                        ))}
                      </div>
                    )}
                  </>
                )}

                {/* ── MEMBERS & SETTINGS TAB — owners only ── */}
                {activeTab === 'members' && groupDetail.is_owner && (
                  <>
                    <h3 className="font-medium text-gray-900 dark:text-gray-100 mb-3">
                      Members ({groupDetail.members.length})
                    </h3>

                    <div className="space-y-2 mb-4">
                      {groupDetail.members.map((member) => (
                        <div
                          key={member.user_id}
                          className="flex items-center justify-between py-2 border-b border-gray-100 dark:border-gray-700 last:border-0"
                        >
                          <button
                            type="button"
                            className="flex items-center gap-2.5 hover:opacity-80 transition-opacity text-left"
                            onClick={() => setProfileUserId(member.user_id)}
                          >
                            <UserAvatar avatarUrl={member.avatar_url} email={member.email} name={member.full_name || member.username} size="sm" />
                            <div>
                              <span className="font-medium text-gray-900 dark:text-gray-100">{member.full_name || member.username}</span>
                              {member.full_name && (
                                <span className="text-gray-500 dark:text-gray-400 text-xs ml-2">@{member.username}</span>
                              )}
                            </div>
                          </button>
                          {groupDetail.is_owner && (
                            <button
                              onClick={() => removeMemberMutation.mutate({ groupId: groupDetail.id, userId: member.user_id })}
                              className="text-xs text-red-500 hover:text-red-700 ml-2"
                              title="Remove member"
                            >
                              Remove
                            </button>
                          )}
                        </div>
                      ))}
                    </div>

                    {groupDetail.is_owner && (
                      <div className="mb-6">
                        <p className="text-xs text-gray-500 dark:text-gray-400 mb-2">Invite someone by their GiftGoblin email or username. They'll receive a notification to accept or decline.</p>
                        <div className="flex gap-2">
                          <Input
                            label="Invite member"
                            placeholder="Email or username"
                            value={addMemberInput}
                            onChange={(e) => setAddMemberInput(e.target.value)}
                            onKeyDown={(e) => {
                              if (e.key === 'Enter' && addMemberInput.trim()) {
                                addMemberMutation.mutate({ groupId: groupDetail.id, usernameOrEmail: addMemberInput.trim() });
                              }
                            }}
                          />
                          <Button
                            size="sm"
                            onClick={() => {
                              if (addMemberInput.trim()) {
                                addMemberMutation.mutate({ groupId: groupDetail.id, usernameOrEmail: addMemberInput.trim() });
                              }
                            }}
                            loading={addMemberMutation.isPending}
                            disabled={!addMemberInput.trim()}
                          >
                            📨 Invite
                          </Button>
                        </div>
                      </div>
                    )}

                  </>
                )}

                {/* ── EVENTS TAB ── */}
                {activeTab === 'events' && (
                  <>
                    <div className="flex items-center justify-between mb-3">
                      <h3 className="font-medium text-gray-900 dark:text-gray-100">🎅 Secret Santa Events</h3>
                      {groupDetail.is_owner && (
                        <Button size="sm" variant="secondary" onClick={() => setShowSSModal(true)}>
                          New Event
                        </Button>
                      )}
                    </div>

                    {ssEvents.length === 0 ? (
                      <div className="py-10 text-center text-gray-500 dark:text-gray-400">
                        <p className="text-4xl mb-3">🎅</p>
                        <p className="font-medium">No Secret Santa events yet</p>
                        {groupDetail.is_owner && (
                          <p className="text-sm mt-1">Create one to get started!</p>
                        )}
                      </div>
                    ) : (
                      <ul className="space-y-2">
                        {ssEvents.map((evt: any) => (
                          <li key={evt.id} className="rounded-lg border border-border p-3 space-y-2">
                            <div className="flex items-center justify-between gap-3">
                              <span className="font-medium text-text-primary break-words">{evt.name}</span>
                              <Badge variant={evt.status === 'complete' ? 'success' : evt.status === 'drawn' ? 'info' : 'default'}>
                                {evt.status === 'drawn' ? 'Drawn' : evt.status === 'complete' ? 'Complete' : evt.status === 'ended' ? 'Ended' : 'Draft'}
                              </Badge>
                            </div>
                            {evt.budget != null && (
                              <p className="text-sm text-text-secondary">
                                Budget: {formatPrice(evt.budget, evt.currency || 'GBP')}
                              </p>
                            )}
                            <div className="flex flex-wrap gap-2">
                              {groupDetail.is_owner && (
                                <Link
                                  to={`/groups/${groupDetail.id}/secret-santa/${evt.id}`}
                                  className="inline-flex min-h-[44px] items-center justify-center rounded-lg bg-goblin-700 px-4 py-2 text-base font-medium text-white hover:bg-goblin-600 focus:outline-none focus-visible:ring-2 focus-visible:ring-goblin-500 focus-visible:ring-offset-2 focus-visible:ring-offset-surface"
                                >
                                  Manage<span className="sr-only"> {evt.name}</span>
                                </Link>
                              )}
                              {evt.status !== 'ended' && <OpenMyPageButton groupId={groupDetail.id} eventId={evt.id} eventName={evt.name} />}
                            </div>
                          </li>
                        ))}
                      </ul>
                    )}
                  </>
                )}
              </CardContent>
            </Card>
          ) : null}
        </div>
      </div>

      <CreateSantaModal isOpen={showSSModal} groupId={selectedGroupId} onClose={() => setShowSSModal(false)} />

      {/* Member Profile Modal */}
      <Modal
        isOpen={profileUserId !== null}
        onClose={() => setProfileUserId(null)}
        title={profileData && !profileData.profile_hidden ? (profileData.full_name || profileData.username) : 'Profile'}
      >
        {profileLoading ? (
          <div className="flex justify-center py-6"><LoadingSpinner /></div>
        ) : profileData?.profile_hidden ? (
          <div className="text-center py-6">
            <p className="text-4xl mb-3">🔒</p>
            <p className="font-medium text-gray-700 dark:text-gray-300">@{profileData.username}</p>
            <p className="text-sm text-gray-400 dark:text-gray-500 mt-2">This member has hidden their profile.</p>
          </div>
        ) : profileData ? (
          <div className="space-y-4">
            <div className="flex items-center gap-4">
              <UserAvatar avatarUrl={profileData.avatar_url} email={undefined} name={profileData.full_name || profileData.username} size="lg" />
              <div>
                <p className="font-semibold text-lg text-gray-900 dark:text-gray-100">{profileData.full_name || profileData.username}</p>
                {profileData.full_name && <p className="text-sm text-gray-500 dark:text-gray-400">@{profileData.username}</p>}
                {profileData.birthday && (
                  <p className="text-sm text-gray-500 dark:text-gray-400 mt-1">
                    🎂 {new Date(profileData.birthday).toLocaleDateString(undefined, { month: 'long', day: 'numeric' })}
                  </p>
                )}
              </div>
            </div>

            {(profileData.size_top || profileData.size_bottom || profileData.size_shoe) && (
              <div className="rounded-lg bg-gray-50 dark:bg-gray-700/30 p-3">
                <p className="text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wide mb-2">Sizes</p>
                <div className="grid grid-cols-3 gap-2 text-sm">
                  {profileData.size_top && (
                    <div className="text-center">
                      <p className="text-xs text-gray-400 dark:text-gray-500">Top</p>
                      <p className="font-medium text-gray-900 dark:text-gray-100">{profileData.size_top}</p>
                    </div>
                  )}
                  {profileData.size_bottom && (
                    <div className="text-center">
                      <p className="text-xs text-gray-400 dark:text-gray-500">Bottom</p>
                      <p className="font-medium text-gray-900 dark:text-gray-100">{profileData.size_bottom}</p>
                    </div>
                  )}
                  {profileData.size_shoe && (
                    <div className="text-center">
                      <p className="text-xs text-gray-400 dark:text-gray-500">Shoe</p>
                      <p className="font-medium text-gray-900 dark:text-gray-100">{profileData.size_shoe}</p>
                    </div>
                  )}
                </div>
              </div>
            )}

            {profileData.gift_preferences && (
              <div>
                <p className="text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wide mb-1">Interests &amp; Preferences</p>
                <p className="text-sm text-gray-700 dark:text-gray-300 whitespace-pre-line">{profileData.gift_preferences}</p>
              </div>
            )}

            {profileAchievements && profileAchievements.length > 0 && (
              <div>
                <p className="text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wide mb-2">🏆 Achievements</p>
                <div className="flex flex-wrap gap-2">
                  {profileAchievements.slice(0, 12).map((ach) => (
                    <span
                      key={ach.name}
                      title={ach.name}
                      className="inline-flex items-center gap-1 px-2 py-1 rounded-full bg-gray-100 dark:bg-gray-700 text-xs text-gray-700 dark:text-gray-300"
                    >
                      <span>{ach.icon}</span>
                      <span>{ach.name}</span>
                    </span>
                  ))}
                  {profileAchievements.length > 12 && (
                    <span className="inline-flex items-center px-2 py-1 rounded-full bg-gray-100 dark:bg-gray-700 text-xs text-gray-500 dark:text-gray-400">
                      +{profileAchievements.length - 12} more
                    </span>
                  )}
                </div>
              </div>
            )}

            {!profileData.size_top && !profileData.size_bottom && !profileData.size_shoe && !profileData.gift_preferences && !profileData.birthday && (
              <p className="text-sm text-gray-400 dark:text-gray-500 text-center py-2">This member hasn't added profile info yet.</p>
            )}
          </div>
        ) : null}
      </Modal>

      {/* Create Group Modal */}
      <Modal isOpen={showCreateModal} onClose={() => setShowCreateModal(false)} title="Create New Group">
        <div className="space-y-4">
          <Input
            label="Group Name"
            value={newGroupName}
            onChange={(e) => setNewGroupName(e.target.value)}
            placeholder="Family, Work Friends, Book Club…"
            required
          />
          <div>
            <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
              Description (optional)
            </label>
            <textarea
              value={newGroupDesc}
              onChange={(e) => setNewGroupDesc(e.target.value)}
              placeholder="What is this group for?"
              rows={2}
              className="w-full rounded-lg border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-700 px-3 py-2 text-sm text-gray-900 dark:text-gray-100 focus:border-goblin-500 focus:outline-none focus:ring-1 focus:ring-goblin-500"
            />
          </div>
          <div className="flex justify-end space-x-2">
            <Button variant="secondary" onClick={() => setShowCreateModal(false)}>Cancel</Button>
            <Button
              onClick={() => createMutation.mutate({ name: newGroupName.trim(), description: newGroupDesc.trim() || undefined })}
              loading={createMutation.isPending}
              disabled={!newGroupName.trim()}
            >
              Create Group
            </Button>
          </div>
        </div>
      </Modal>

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
