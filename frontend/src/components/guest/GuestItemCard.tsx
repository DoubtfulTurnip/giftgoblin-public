import { Check, ExternalLink, Gift, PartyPopper, Pin, ShoppingBag, Wallet } from 'lucide-react';
import { displayPrice } from '../../utils/currency';
import { formatExpiry } from '../../utils/reservations';
import type { GuestItem } from './guestTypes';

function PriorityIndicator({ priority }: { priority: number }) {
  if (priority === 4) return <span className="text-xs font-medium bg-red-100 text-red-700 border border-red-200 dark:bg-red-950/40 dark:text-red-400 dark:border-red-800/30 px-2 py-0.5 rounded-full whitespace-nowrap">Must Have</span>;
  if (priority === 3) return <span className="text-xs font-medium bg-yellow-100 text-yellow-700 border border-yellow-200 dark:bg-yellow-950/40 dark:text-yellow-400 dark:border-yellow-800/30 px-2 py-0.5 rounded-full whitespace-nowrap">High</span>;
  if (priority === 2) return <span className="text-xs font-medium bg-blue-50 text-blue-600 border border-blue-200 dark:bg-blue-950/40 dark:text-blue-400 dark:border-blue-800/30 px-2 py-0.5 rounded-full whitespace-nowrap">Medium</span>;
  return <span className="text-xs font-medium bg-gray-100 text-gray-600 border border-gray-200 dark:bg-gray-800 dark:text-gray-400 dark:border-gray-700 px-2 py-0.5 rounded-full whitespace-nowrap">Low</span>;
}

const focusRing = 'focus:outline-none focus-visible:ring-2 focus-visible:ring-goblin-500 focus-visible:ring-offset-2 focus-visible:ring-offset-surface motion-reduce:transition-none';

interface GuestItemCardProps {
  item: GuestItem;
  onReserve: (item: GuestItem) => void;
  onBought: (item: GuestItem) => void;
  onContribute: (item: GuestItem) => void;
  onUndo: (item: GuestItem) => void;
}

export function GuestItemCard({ item, onReserve, onBought, onContribute, onUndo }: GuestItemCardProps) {
  const isGoal = item.item_type === 'money_goal';
  return (
    <div
      className={`bg-white dark:bg-gray-800 rounded-xl shadow-sm border border-gray-200 dark:border-gray-700 overflow-hidden ${item.my_claim ? 'ring-2 ring-goblin-500' : ''}`}
    >
      {item.image_url && <img src={item.image_url} alt={item.title} className="w-full h-40 object-cover" />}
      <div className="p-5">
        <div className="flex items-start justify-between mb-2 gap-2">
          <h3 className="font-semibold text-gray-900 dark:text-gray-100 leading-tight">{item.title}</h3>
          {isGoal ? (
            <Wallet className="h-5 w-5 shrink-0 text-goblin-700 dark:text-goblin-400" aria-label="Money goal" role="img" />
          ) : (
            <PriorityIndicator priority={item.priority} />
          )}
        </div>
        {item.description && (
          <p className="text-sm text-gray-600 dark:text-gray-400 mb-3 line-clamp-2">{item.description}</p>
        )}

        {/* Money goal progress bar. Guests are contributors, so progress is always shown. */}
        {isGoal && item.goal_amount
          ? (() => {
              const total = item.contributions_total ?? 0;
              const goal = item.goal_amount;
              const pct = Math.min(100, (total / goal) * 100);
              const goalMet = total >= goal;
              const currency = item.currency || 'USD';
              return (
                <div className="mb-3">
                  <div className="w-full bg-gray-200 dark:bg-gray-700 rounded-full h-2 mb-1">
                    <div
                      className={`h-2 rounded-full transition-all motion-reduce:transition-none ${goalMet ? 'bg-yellow-400' : 'bg-goblin-500'}`}
                      style={{ width: `${pct}%` }}
                    />
                  </div>
                  <p className="text-xs text-gray-600 dark:text-gray-400">
                    {goalMet ? (
                      <span className="inline-flex items-center gap-1 text-yellow-700 dark:text-yellow-400 font-medium">
                        <PartyPopper className="h-3.5 w-3.5" aria-hidden="true" /> Goal reached
                      </span>
                    ) : (
                      <>
                        {currency} {total.toFixed(2)} of {goal.toFixed(2)}
                      </>
                    )}
                    {' · '}
                    {item.contributions_count ?? 0} contributor{item.contributions_count !== 1 ? 's' : ''}
                  </p>
                  {(item.my_contribution_amount ?? 0) > 0 && (
                    <p className="text-xs text-goblin-700 dark:text-goblin-400 font-medium mt-1">
                      You've contributed {currency} {(item.my_contribution_amount ?? 0).toFixed(2)}
                    </p>
                  )}
                </div>
              );
            })()
          : null}

        {!isGoal && item.price && (
          <p className="text-lg font-bold text-goblin-700 dark:text-goblin-400 mb-1">
            {displayPrice({ ...item, currency: item.currency || 'USD' })}
          </p>
        )}
        {!isGoal && item.url &&
          (() => {
            let hostname: string | null = null;
            try {
              hostname = new URL(item.url).hostname.replace(/^www\./, '');
            } catch {
              hostname = null;
            }
            return hostname ? (
              <span className="flex items-center gap-1 text-xs text-gray-600 dark:text-gray-400 mb-2">
                <img
                  src={`https://www.google.com/s2/favicons?domain=${hostname}&sz=16`}
                  alt=""
                  className="w-3 h-3 flex-shrink-0"
                  onError={(e) => {
                    (e.target as HTMLImageElement).style.display = 'none';
                  }}
                />
                {hostname}
              </span>
            ) : null;
          })()}
        {!isGoal && item.url && (
          <a
            href={item.url}
            target="_blank"
            rel="noopener noreferrer"
            className={`inline-flex min-h-[44px] items-center gap-1 text-sm text-blue-700 dark:text-blue-400 hover:underline rounded ${focusRing}`}
          >
            View product <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
            <span className="sr-only">(opens in a new tab)</span>
          </a>
        )}

        {/* Quantity bar, regular items only */}
        {!isGoal && (item.quantity ?? 1) > 1 && (
          <div className="mb-3">
            <div className="flex justify-between text-xs text-gray-600 dark:text-gray-400 mb-1">
              <span>Wants {item.quantity}</span>
              <span>
                {(item.quantity ?? 1) - (item.quantity_available ?? item.quantity ?? 1)} of {item.quantity} claimed
              </span>
            </div>
            <div className="h-1.5 rounded-full bg-gray-200 dark:bg-gray-700 overflow-hidden">
              <div
                className="h-full bg-goblin-500 rounded-full"
                style={{ width: `${Math.min(100, (1 - (item.quantity_available ?? 1) / (item.quantity ?? 1)) * 100)}%` }}
              />
            </div>
          </div>
        )}

        {/* Other people's claims, regular items only */}
        {!isGoal && (item.other_claims?.length ?? 0) > 0 && (
          <ul className="mb-3 space-y-1">
            {item.other_claims!.map((c, i) => (
              <li key={i} className="flex items-center gap-1.5 text-xs text-gray-600 dark:text-gray-400">
                {c.claim_type === 'reserve' ? (
                  <Pin className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                ) : (
                  <Gift className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                )}
                <span>
                  {c.guest_name} {c.claim_type === 'reserve' ? 'reserved' : 'bought'} this
                </span>
              </li>
            ))}
          </ul>
        )}

        {/* Money goal: contribute, unless closed or fully funded */}
        {isGoal &&
          (() => {
            const endDatePassed = !!item.contribution_end_date && new Date() >= new Date(item.contribution_end_date);
            const isFullyFunded = item.cap_at_goal && (item.contributions_total ?? 0) >= (item.goal_amount ?? 0);
            if (endDatePassed) return <p className="text-sm text-center text-gray-600 dark:text-gray-400 mt-2">Contributions closed</p>;
            if (isFullyFunded)
              return (
                <p className="flex items-center justify-center gap-1 text-sm text-yellow-700 dark:text-yellow-400 font-medium mt-2">
                  <PartyPopper className="h-4 w-4" aria-hidden="true" /> Fully funded
                </p>
              );
            return (
              <button
                type="button"
                onClick={() => onContribute(item)}
                className={`mt-2 inline-flex min-h-[44px] w-full items-center justify-center gap-2 rounded-lg bg-goblin-700 px-3 py-2 text-sm font-medium text-white hover:bg-goblin-600 ${focusRing}`}
              >
                <Wallet className="h-4 w-4" aria-hidden="true" />
                Contribute
              </button>
            );
          })()}

        {/* Regular item: claim status and buttons */}
        {!isGoal &&
          (item.my_claim ? (
            <div className="space-y-1">
              <p className="flex items-center gap-2 text-sm text-goblin-800 dark:text-goblin-300 font-medium">
                {item.my_claim.claim_type === 'reserve' ? (
                  <Pin className="h-4 w-4" aria-hidden="true" />
                ) : (
                  <Gift className="h-4 w-4" aria-hidden="true" />
                )}
                {item.my_claim.claim_type === 'reserve'
                  ? `You reserved this${item.my_claim.expires_at ? ` until ${formatExpiry(item.my_claim.expires_at)}` : ''}`
                  : 'You marked this as bought'}
              </p>
              <button
                id={`undo-${item.id}`}
                type="button"
                onClick={() => onUndo(item)}
                className={`min-h-[44px] rounded-lg px-1 text-sm text-gray-700 dark:text-gray-300 underline hover:text-red-700 dark:hover:text-red-400 ${focusRing}`}
              >
                Undo<span className="sr-only"> for {item.title}</span>
              </button>
            </div>
          ) : item.is_fully_claimed ? (
            <div className="mt-2">
              <span className="inline-flex items-center gap-1 bg-green-100 dark:bg-green-900/30 text-green-800 dark:text-green-300 text-xs px-3 py-1 rounded-full">
                <Check className="h-3.5 w-3.5" aria-hidden="true" /> Fully claimed
              </span>
            </div>
          ) : (
            <div className="flex gap-2 mt-2">
              <button
                type="button"
                onClick={() => onReserve(item)}
                className={`inline-flex min-h-[44px] flex-1 items-center justify-center gap-2 rounded-lg bg-goblin-700 px-3 py-2 text-sm font-medium text-white hover:bg-goblin-600 ${focusRing}`}
              >
                <Pin className="h-4 w-4" aria-hidden="true" />
                Reserve gift
              </button>
              <button
                type="button"
                onClick={() => onBought(item)}
                className={`inline-flex min-h-[44px] flex-1 items-center justify-center gap-2 rounded-lg bg-gray-100 px-3 py-2 text-sm text-gray-900 hover:bg-gray-200 dark:bg-gray-700 dark:text-gray-100 dark:hover:bg-gray-600 ${focusRing}`}
              >
                <ShoppingBag className="h-4 w-4" aria-hidden="true" />
                I’ve already bought this
              </button>
            </div>
          ))}
      </div>
    </div>
  );
}
