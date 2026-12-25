import React, { useState, useEffect, useRef, useCallback } from 'react';
import { Link } from 'react-router-dom';
import { Bell, X } from 'lucide-react';
import { clsx } from 'clsx';
import api from '../services/api';
import { AppNotification } from '../types';

export function NotificationBell() {
  const [notifications, setNotifications] = useState<AppNotification[]>([]);
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  const unreadCount = notifications.filter(n => !n.is_read).length;

  const fetchNotifications = useCallback(async () => {
    try {
      const data = await api.getNotifications();
      setNotifications(data);
    } catch {
      // silently ignore
    }
  }, []);

  useEffect(() => {
    fetchNotifications();
    const interval = setInterval(fetchNotifications, 60_000);
    return () => clearInterval(interval);
  }, [fetchNotifications]);

  useEffect(() => {
    function handleClickOutside(e: MouseEvent) {
      if (ref.current && !ref.current.contains(e.target as Node)) {
        setOpen(false);
      }
    }
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  const handleMarkRead = async (id: number) => {
    try {
      await api.markNotificationRead(id);
      setNotifications(prev => prev.map(n => n.id === id ? { ...n, is_read: true } : n));
    } catch {}
  };

  const handleMarkAllRead = async () => {
    try {
      await api.markAllNotificationsRead();
      setNotifications(prev => prev.map(n => ({ ...n, is_read: true })));
    } catch {}
  };

  const handleDismiss = async (id: number) => {
    try {
      await api.dismissNotification(id);
      setNotifications(prev => prev.filter(n => n.id !== id));
    } catch {}
  };

  const handleDismissAll = async () => {
    try {
      await api.dismissAllNotifications();
      setNotifications([]);
    } catch {}
  };

  return (
    <div ref={ref} className="sm:relative">
      <button
        onClick={() => setOpen(o => !o)}
        aria-label="Notifications"
        className="relative p-2.5 rounded-lg text-text-muted hover:text-text-primary hover:bg-surface-overlay transition-colors min-h-[44px] min-w-[44px] flex items-center justify-center"
      >
        <Bell className="h-4 w-4" />
        {unreadCount > 0 && (
          <span className="absolute top-1.5 right-1.5 flex h-4 w-4 items-center justify-center rounded-full bg-red-500 text-[10px] font-bold text-white leading-none">
            {unreadCount > 9 ? '9+' : unreadCount}
          </span>
        )}
      </button>

      {open && (
        <div className="absolute inset-x-3 top-full mt-1 sm:inset-x-auto sm:right-0 sm:w-80 max-h-[70vh] sm:max-h-[440px] flex flex-col rounded-xl border border-border bg-surface shadow-warm-lg z-50 overflow-hidden">
          {/* Header */}
          <div className="flex items-center justify-between px-4 py-3 border-b border-border-subtle flex-shrink-0">
            <span className="text-sm font-semibold text-text-primary">
              Notifications {unreadCount > 0 && <span className="text-goblin-500">({unreadCount})</span>}
            </span>
            <div className="flex items-center gap-3">
              {unreadCount > 0 && (
                <button
                  onClick={handleMarkAllRead}
                  className="text-xs text-text-muted hover:text-text-primary transition-colors"
                >
                  Mark all read
                </button>
              )}
              {notifications.length > 0 && (
                <button
                  onClick={handleDismissAll}
                  className="text-xs text-red-400 hover:text-red-300 transition-colors"
                >
                  Dismiss all
                </button>
              )}
            </div>
          </div>

          {/* List */}
          <div className="overflow-y-auto flex-1">
            {notifications.length === 0 ? (
              <p className="text-sm text-text-muted text-center py-8">No notifications</p>
            ) : (
              notifications.map(n => (
                <div
                  key={n.id}
                  className={clsx(
                    'group px-4 py-3 border-b border-border-subtle last:border-0 transition-colors',
                    !n.is_read ? 'bg-goblin-950/30' : 'hover:bg-surface-overlay'
                  )}
                >
                  <div className="flex items-start gap-2">
                    {/* Unread dot */}
                    <div className="mt-1.5 flex-shrink-0 w-1.5">
                      {!n.is_read && <span className="block h-1.5 w-1.5 rounded-full bg-goblin-500" />}
                    </div>

                    <div className="flex-1 min-w-0">
                      {(() => {
                        const content = (
                          <>
                            <p className={clsx('text-sm leading-snug', !n.is_read ? 'font-semibold text-text-primary' : 'text-text-secondary')}>
                              {n.title}
                            </p>
                            {n.body && (
                              <p className="text-xs text-text-muted mt-0.5 leading-relaxed line-clamp-3">{n.body}</p>
                            )}
                          </>
                        );
                        return n.link && n.link.startsWith('/') ? (
                          <Link
                            to={n.link}
                            onClick={() => {
                              if (!n.is_read) handleMarkRead(n.id);
                              setOpen(false);
                            }}
                            className="block rounded focus:outline-none focus-visible:ring-2 focus-visible:ring-goblin-500 hover:underline"
                          >
                            {content}
                            <span className="mt-1 inline-block text-xs font-medium text-goblin-500">Open</span>
                          </Link>
                        ) : (
                          content
                        );
                      })()}
                      <p className="text-[11px] text-text-muted mt-1">
                        {new Date(n.created_at).toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' })}
                      </p>
                    </div>

                    {/* Actions */}
                    <div className="flex-shrink-0 flex flex-col items-end gap-1 opacity-0 group-hover:opacity-100 transition-opacity">
                      {!n.is_read && (
                        <button
                          onClick={() => handleMarkRead(n.id)}
                          className="text-[11px] text-goblin-500 hover:text-goblin-400 transition-colors whitespace-nowrap"
                        >
                          Mark read
                        </button>
                      )}
                      <button
                        onClick={() => handleDismiss(n.id)}
                        className="text-[11px] text-red-400 hover:text-red-300 transition-colors"
                        aria-label="Dismiss"
                      >
                        <X className="h-3 w-3" />
                      </button>
                    </div>
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      )}
    </div>
  );
}
