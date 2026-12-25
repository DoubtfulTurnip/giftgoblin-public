import React, { useEffect, useState } from 'react';
import { Layout, PageHeader } from '../components/Layout';
import { Card, CardContent, LoadingSpinner, Badge, ProgressBar } from '../components/ui';
import api from '../services/api';
import { Achievement, AchievementStats } from '../types';

export function AchievementsPage() {
  const [achievements, setAchievements] = useState<Achievement[]>([]);
  const [stats, setStats] = useState<AchievementStats | null>(null);
  const [loading, setLoading] = useState(true);
  const [filter, setFilter] = useState<'all' | 'completed' | 'in-progress'>('all');

  useEffect(() => {
    const fetchData = async () => {
      try {
        const [achievementsData, statsData] = await Promise.all([
          api.getAchievements(),
          api.getAchievementStats(),
        ]);
        setAchievements(achievementsData);
        setStats(statsData);
      } catch (error) {
        console.error('Failed to fetch achievements:', error);
      } finally {
        setLoading(false);
      }
    };

    fetchData();
  }, []);

  if (loading) {
    return (
      <Layout>
        <div className="flex items-center justify-center h-64">
          <LoadingSpinner size="lg" />
        </div>
      </Layout>
    );
  }

  const totalPoints = achievements.filter((a: any) => a.is_completed).reduce((sum: number, a: any) => sum + (a.points || 0), 0);
  const maxPoints = achievements.reduce((sum: number, a: any) => sum + (a.points || 0), 0);

  const tierSummary = ['bronze', 'silver', 'gold', 'platinum'].map(tier => ({
    tier,
    emoji: tier === 'bronze' ? '🥉' : tier === 'silver' ? '🥈' : tier === 'gold' ? '🥇' : '✨',
    label: tier.charAt(0).toUpperCase() + tier.slice(1),
    earned: achievements.filter((a: any) => a.tier === tier && a.is_completed).length,
    total: achievements.filter((a: any) => a.tier === tier).length,
  }));

  const isInProgress = (a: Achievement) => !a.is_completed && a.progress > 0;

  const sortedAchievements = [...achievements].sort((a: any, b: any) => {
    // Completed first, then in-progress, then not started
    if (a.is_completed && !b.is_completed) return -1;
    if (!a.is_completed && b.is_completed) return 1;
    if (!a.is_completed && !b.is_completed) {
      const aInProgress = a.progress > 0;
      const bInProgress = b.progress > 0;
      if (aInProgress && !bInProgress) return -1;
      if (!aInProgress && bInProgress) return 1;
      // Among in-progress, sort by completion % descending
      if (aInProgress && bInProgress) {
        const aPct = (a.progress || 0) / (a.requirement_value || 1);
        const bPct = (b.progress || 0) / (b.requirement_value || 1);
        if (bPct !== aPct) return bPct - aPct;
      }
    }
    if (a.is_completed && b.is_completed) {
      return new Date(b.completed_at).getTime() - new Date(a.completed_at).getTime();
    }
    const tierOrder = { bronze: 0, silver: 1, gold: 2, platinum: 3 };
    return (tierOrder[a.tier as keyof typeof tierOrder] ?? 4) - (tierOrder[b.tier as keyof typeof tierOrder] ?? 4);
  });

  const filteredAchievements = sortedAchievements.filter((ach) => {
    if (filter === 'completed') return ach.is_completed;
    if (filter === 'in-progress') return !ach.is_completed;
    return true;
  });

  const getTierColor = (tier: string) => {
    switch (tier) {
      case 'bronze': return 'bg-amber-600';
      case 'silver': return 'bg-gray-400';
      case 'gold': return 'bg-yellow-500';
      case 'platinum': return 'bg-purple-500';
      default: return 'bg-gray-300';
    }
  };

  const getTierBadge = (tier: string) => {
    switch (tier) {
      case 'bronze': return { variant: 'warning' as const, label: 'Bronze' };
      case 'silver': return { variant: 'default' as const, label: 'Silver' };
      case 'gold': return { variant: 'info' as const, label: 'Gold' };
      case 'platinum': return { variant: 'success' as const, label: 'Platinum' };
      default: return { variant: 'default' as const, label: tier };
    }
  };

  const groupedAchievements = filteredAchievements.reduce((acc, ach) => {
    if (!acc[ach.category]) {
      acc[ach.category] = [];
    }
    acc[ach.category].push(ach);
    return acc;
  }, {} as Record<string, Achievement[]>);

  const categoryNames: Record<string, string> = {
    giver: '🎁 Gift Giving',
    receiver: '📋 Wishlist Management',
    social: '👥 Social',
    special: '⭐ Special',
  };

  return (
    <Layout>
      <PageHeader
        title="Achievements"
        subtitle="Track your progress and earn badges"
      />

      {/* Stats Card */}
      {stats && (
        <Card className="mb-8">
          <CardContent className="p-6">
            <div className="grid grid-cols-1 md:grid-cols-4 gap-6 mb-6">
              <div className="text-center">
                <div className="text-4xl font-bold text-goblin-600">
                  {stats.completed_achievements}
                </div>
                <div className="text-gray-600">Unlocked</div>
              </div>
              <div className="text-center">
                <div className="text-4xl font-bold text-gray-400">
                  {stats.total_achievements - stats.completed_achievements}
                </div>
                <div className="text-gray-600">Locked</div>
              </div>
              <div className="text-center">
                <div className="text-4xl font-bold text-goblin-600">
                  {stats.earned_points}
                </div>
                <div className="text-gray-600">Points Earned</div>
              </div>
              <div className="text-center">
                <div className="text-4xl font-bold text-gray-400">
                  {stats.total_points - stats.earned_points}
                </div>
                <div className="text-gray-600">Points Available</div>
              </div>
            </div>
            <div className="space-y-2">
              <div className="flex justify-between text-sm">
                <span className="text-gray-600">Overall Progress</span>
                <span className="font-medium">{stats.completion_percentage.toFixed(1)}%</span>
              </div>
              <ProgressBar value={stats.completion_percentage} />
            </div>
          </CardContent>
        </Card>
      )}

      {/* Filter Tabs */}
      <div className="flex flex-wrap gap-2 mb-6">
        {[
          { key: 'all', label: `All (${achievements.length})` },
          { key: 'completed', label: `Completed (${achievements.filter(a => a.is_completed).length})` },
          { key: 'in-progress', label: `In Progress (${achievements.filter(a => isInProgress(a)).length})` },
        ].map((tab) => (
          <button
            key={tab.key}
            onClick={() => setFilter(tab.key as typeof filter)}
            className={`px-4 py-2 rounded-lg text-sm font-medium transition-colors ${
              filter === tab.key
                ? 'bg-goblin-600 text-white'
                : 'bg-gray-100 dark:bg-gray-700 text-gray-600 dark:text-gray-400 hover:bg-gray-200 dark:hover:bg-gray-600'
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {/* Tier Summary Card */}
      <Card className="mb-6">
        <CardContent className="py-4">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div className="flex flex-wrap gap-4">
              {tierSummary.map(t => (
                <div key={t.tier} className="text-center">
                  <span className="text-lg">{t.emoji}</span>
                  <p className="text-xs text-gray-500 dark:text-gray-400">{t.label}</p>
                  <p className="text-sm font-semibold text-gray-900 dark:text-gray-100">{t.earned}/{t.total}</p>
                </div>
              ))}
            </div>
            <div className="text-right">
              <p className="text-2xl font-bold text-goblin-600 dark:text-goblin-400">⭐ {totalPoints}</p>
              <p className="text-xs text-gray-400">of {maxPoints} points</p>
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Achievements by Category */}
      {Object.entries(groupedAchievements).map(([category, categoryAchievements]) => (
        <div key={category} className="mb-8">
          <h2 className="text-xl font-semibold mb-4">
            {categoryNames[category] || category}
          </h2>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {categoryAchievements.map((achievement) => {
              const inProgress = isInProgress(achievement);
              const pct = achievement.requirement_value
                ? Math.min(100, Math.round((achievement.progress / achievement.requirement_value) * 100))
                : 0;
              return (
                <Card
                  key={achievement.id}
                  className={`relative overflow-hidden ${
                    achievement.is_completed
                      ? ''
                      : inProgress
                        ? 'border-goblin-400 dark:border-goblin-500'
                        : 'opacity-60'
                  }`}
                >
                  {achievement.is_completed && (
                    <div className="absolute top-0 right-0 w-16 h-16">
                      <div className="absolute transform rotate-45 bg-green-500 text-white text-xs font-bold py-1 right-[-35px] top-[10px] w-[100px] text-center">
                        ✓
                      </div>
                    </div>
                  )}
                  {inProgress && !achievement.is_completed && (
                    <div className="absolute top-2 right-2">
                      <span className="text-xs font-semibold text-goblin-600 dark:text-goblin-400 bg-goblin-50 dark:bg-goblin-900/40 px-2 py-0.5 rounded-full">
                        {pct}%
                      </span>
                    </div>
                  )}
                  <CardContent className="p-4">
                    <div className="flex items-start space-x-4">
                      <div
                        className={`w-12 h-12 rounded-full flex items-center justify-center text-2xl shrink-0 ${
                          achievement.is_completed
                            ? getTierColor(achievement.tier)
                            : inProgress
                              ? 'bg-goblin-100 dark:bg-goblin-900/50'
                              : 'bg-gray-200 dark:bg-gray-700'
                        }`}
                      >
                        {achievement.icon || '🏆'}
                      </div>
                      <div className="flex-1 min-w-0">
                        <div className="flex items-center space-x-2 flex-wrap gap-y-1">
                          <h3 className="font-semibold text-gray-900 dark:text-gray-100">
                            {achievement.name}
                          </h3>
                          <Badge {...getTierBadge(achievement.tier)}>
                            {getTierBadge(achievement.tier).label}
                          </Badge>
                        </div>
                        <p className="text-sm text-gray-600 dark:text-gray-400 mt-1">
                          {achievement.description}
                        </p>
                        {/* Progress bar for in-progress achievements */}
                        {inProgress && achievement.requirement_value && (
                          <div className="mt-2">
                            <div className="w-full bg-gray-200 dark:bg-gray-700 rounded-full h-1.5">
                              <div
                                className="h-1.5 rounded-full bg-goblin-500 transition-all"
                                style={{ width: `${pct}%` }}
                              />
                            </div>
                            <p className="text-xs text-goblin-600 dark:text-goblin-400 mt-0.5">
                              {achievement.progress} / {achievement.requirement_value}
                            </p>
                          </div>
                        )}
                        <div className="flex items-center justify-between mt-3">
                          <span className="text-sm font-medium text-goblin-600 dark:text-goblin-400">
                            {achievement.points} pts
                          </span>
                          {achievement.is_completed ? (
                            <span className="text-sm text-green-600 dark:text-green-400">
                              Completed{' '}
                              {achievement.completed_at &&
                                new Date(achievement.completed_at).toLocaleDateString()}
                            </span>
                          ) : inProgress ? (
                            <span className="text-sm text-goblin-600 dark:text-goblin-400 font-medium">
                              In progress
                            </span>
                          ) : (
                            <span className="text-sm text-gray-400">
                              Not started
                            </span>
                          )}
                        </div>
                      </div>
                    </div>
                  </CardContent>
                </Card>
              );
            })}
          </div>
        </div>
      ))}

      {filteredAchievements.length === 0 && (
        <Card>
          <CardContent className="py-12 text-center">
            <span className="text-6xl">🔍</span>
            <h3 className="mt-4 text-lg font-semibold">No achievements found</h3>
            <p className="text-gray-600 mt-2">
              {filter === 'completed'
                ? "You haven't completed any achievements yet. Keep going!"
                : 'All achievements have been completed. Congratulations!'}
            </p>
          </CardContent>
        </Card>
      )}
    </Layout>
  );
}
