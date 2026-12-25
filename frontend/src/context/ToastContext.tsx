import React, { createContext, useCallback, useContext, useState } from 'react';
import { ToastContainer } from '../components/ui';
import { confettiCelebrate } from '../utils/confetti';

interface ToastItem {
  id: string;
  icon?: string;
  message: string;
  label?: string;
  variant?: 'default' | 'achievement';
  duration?: number;
}

interface ToastContextValue {
  addToast: (opts: { icon?: string; message: string; label?: string; variant?: 'default' | 'achievement'; duration?: number }) => void;
}

const ToastContext = createContext<ToastContextValue>({ addToast: () => {} });

export function ToastProvider({ children }: { children: React.ReactNode }) {
  const [toasts, setToasts] = useState<ToastItem[]>([]);

  const addToast = useCallback(({ icon, message, label, variant, duration }: { icon?: string; message: string; label?: string; variant?: 'default' | 'achievement'; duration?: number }) => {
    const id = Math.random().toString(36).slice(2);
    if (variant === 'achievement') confettiCelebrate();
    setToasts(prev => [...prev, { id, icon, message, label, variant, duration }]);
  }, []);

  const removeToast = useCallback((id: string) => {
    setToasts(prev => prev.filter(t => t.id !== id));
  }, []);

  return (
    <ToastContext.Provider value={{ addToast }}>
      {children}
      <ToastContainer toasts={toasts} onClose={removeToast} />
    </ToastContext.Provider>
  );
}

export function useToast() {
  return useContext(ToastContext);
}
