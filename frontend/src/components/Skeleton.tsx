import React from 'react';
import { clsx } from 'clsx';

// Base skeleton block
function SkeletonBlock({ className }: { className?: string }) {
  return (
    <div
      className={clsx(
        'rounded-lg bg-surface-overlay animate-pulse',
        className
      )}
    />
  );
}

// Wishlist card skeleton — matches the WishlistsPage card layout
export function WishlistCardSkeleton() {
  return (
    <div className="bg-surface-raised border border-border rounded-xl overflow-hidden">
      <div className="p-6">
        <div className="flex items-start justify-between mb-4">
          <SkeletonBlock className="h-10 w-10 rounded-lg" />
          <SkeletonBlock className="h-5 w-12 rounded-full" />
        </div>
        <SkeletonBlock className="h-5 w-3/4 mb-2" />
        <SkeletonBlock className="h-3.5 w-full mb-1" />
        <SkeletonBlock className="h-3.5 w-2/3 mb-4" />
        <div className="flex items-center justify-between">
          <SkeletonBlock className="h-3.5 w-16" />
          <SkeletonBlock className="h-3.5 w-12" />
        </div>
      </div>
    </div>
  );
}

// Item card skeleton — matches the WishlistDetailPage grid card layout
export function ItemCardSkeleton() {
  return (
    <div className="bg-surface-raised border border-border rounded-xl overflow-hidden">
      <div className="p-6">
        <div className="flex items-start justify-between mb-2">
          <SkeletonBlock className="h-5 w-2/3" />
          <SkeletonBlock className="h-5 w-16 rounded-full" />
        </div>
        <SkeletonBlock className="h-3.5 w-full mb-1" />
        <SkeletonBlock className="h-3.5 w-4/5 mb-3" />
        <SkeletonBlock className="h-6 w-24 mb-4" />
        <div className="flex gap-2 mt-4">
          <SkeletonBlock className="h-8 w-16 rounded-lg" />
          <SkeletonBlock className="h-8 w-8 rounded-lg" />
        </div>
      </div>
    </div>
  );
}

// Dashboard stat bar skeleton
export function DashboardSkeleton() {
  return (
    <div className="space-y-8">
      <div className="bg-surface-raised border border-border rounded-xl px-6 py-5">
        <div className="grid grid-cols-4 gap-0">
          {[...Array(4)].map((_, i) => (
            <div key={i} className="px-4 first:pl-0 last:pr-0">
              <SkeletonBlock className="h-8 w-12 mb-2" />
              <SkeletonBlock className="h-3 w-16" />
            </div>
          ))}
        </div>
      </div>
      <div className="grid grid-cols-1 lg:grid-cols-5 gap-6">
        <div className="lg:col-span-3 space-y-2">
          {[...Array(3)].map((_, i) => (
            <div key={i} className="bg-surface-raised border border-border rounded-xl px-5 py-3.5 flex items-center justify-between">
              <div className="flex items-center gap-2 min-w-0">
                <SkeletonBlock className="h-7 w-7 rounded-lg flex-shrink-0" />
                <div className="min-w-0 flex-1">
                  <SkeletonBlock className="h-4 w-32 mb-1" />
                  <SkeletonBlock className="h-3 w-16" />
                </div>
              </div>
              <SkeletonBlock className="h-3 w-3 flex-shrink-0 ml-4" />
            </div>
          ))}
        </div>
        <div className="lg:col-span-2 space-y-2">
          {[...Array(2)].map((_, i) => (
            <div key={i} className="bg-surface-raised border border-border rounded-xl px-5 py-3.5 flex items-center justify-between">
              <div className="min-w-0 flex-1">
                <SkeletonBlock className="h-4 w-28 mb-1" />
                <SkeletonBlock className="h-3 w-16" />
              </div>
              <SkeletonBlock className="h-3 w-3 flex-shrink-0 ml-4" />
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

// Group list skeleton
export function GroupListSkeleton() {
  return (
    <div className="space-y-3">
      {[...Array(3)].map((_, i) => (
        <div key={i} className="bg-surface-raised border border-border rounded-xl px-5 py-4 flex items-center gap-3">
          <SkeletonBlock className="h-10 w-10 rounded-full flex-shrink-0" />
          <div className="flex-1 min-w-0">
            <SkeletonBlock className="h-4 w-32 mb-1.5" />
            <SkeletonBlock className="h-3 w-20" />
          </div>
        </div>
      ))}
    </div>
  );
}

// Price tracker skeleton — stat tiles plus watched-item rows
export function PriceTrackerSkeleton() {
  return (
    <div className="space-y-6" aria-busy="true" aria-live="polite">
      <span className="sr-only">Loading your watched items</span>
      <div className="grid grid-cols-3 gap-3">
        {[...Array(3)].map((_, i) => (
          <div key={i} className="bg-surface-raised border border-border rounded-xl px-4 py-3">
            <SkeletonBlock className="h-7 w-10 mb-2" />
            <SkeletonBlock className="h-3 w-20" />
          </div>
        ))}
      </div>
      <div className="space-y-3">
        {[...Array(4)].map((_, i) => (
          <div key={i} className="bg-surface-raised border border-border rounded-xl p-4">
            <div className="flex items-center gap-3 mb-4">
              <SkeletonBlock className="h-14 w-14 flex-shrink-0" />
              <div className="flex-1 min-w-0">
                <SkeletonBlock className="h-4 w-2/3 mb-2" />
                <SkeletonBlock className="h-3 w-1/3" />
              </div>
            </div>
            <div className="flex items-end justify-between">
              <SkeletonBlock className="h-7 w-24" />
              <SkeletonBlock className="h-8 w-28" />
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
