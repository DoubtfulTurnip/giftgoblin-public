import React, { createContext, useContext, useState, useEffect, ReactNode } from 'react';
import type { AxiosError } from 'axios';
import { User } from '../types';
import api from '../services/api';
import { isBundledAndroid, publicOrigin } from '../utils/serverConnection';
import { openAuthUrl } from '../utils/nativeAuth';
import { forgetPushDevice } from '../utils/pushNotifications';
import { disableWebPush } from '../utils/webPush';

interface AuthContextType {
  user: User | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<{ mfaRequired: boolean; mfaChallengeToken?: string }>;
  verifyMfa: (mfaChallengeToken: string, token: string) => Promise<void>;
  register: (email: string, username: string, password: string, fullName?: string) => Promise<void>;
  initializeSetup: (
    email: string,
    username: string,
    password: string,
    fullName?: string
  ) => Promise<void>;
  logout: () => Promise<void>;
  refreshUser: () => Promise<void>;
  isAuthenticated: boolean;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

export function useAuth() {
  const context = useContext(AuthContext);
  if (context === undefined) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
}

interface AuthProviderProps {
  children: ReactNode;
}

export function AuthProvider({ children }: AuthProviderProps) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    // Check if user is already logged in
    const initAuth = async () => {
      if (api.isAuthenticated()) {
        try {
          const userData = await api.getCurrentUser();
          setUser(userData);
        } catch (error) {
          if ((error as AxiosError).response?.status === 401) api.logout();
        }
      }
      setLoading(false);
    };

    initAuth();
  }, []);

  const login = async (email: string, password: string): Promise<{ mfaRequired: boolean; mfaChallengeToken?: string }> => {
    const response = await api.login(email, password);

    if (response.mfa_required) {
      return { mfaRequired: true, mfaChallengeToken: response.mfa_challenge_token };
    }

    setUser(response.user);
    return { mfaRequired: false };
  };

  const verifyMfa = async (mfaChallengeToken: string, token: string): Promise<void> => {
    const response = await api.verifyMfa(mfaChallengeToken, token);
    setUser(response.user);
  };

  const register = async (email: string, username: string, password: string, fullName?: string): Promise<void> => {
    await api.register(email, username, password, fullName);
  };

  const initializeSetup = async (
    email: string,
    username: string,
    password: string,
    fullName?: string
  ): Promise<void> => {
    const response = await api.initializeSetup(email, username, password, fullName);
    setUser(response.user);
  };

  const logout = async () => {
    // Fetch the end-session URL before clearing the token
    let endSessionUrl = '';
    try {
      const config = await api.getAuthConfig();
      endSessionUrl = config.oauth_end_session_url || '';
    } catch {}

    if (!isBundledAndroid()) {
      await forgetPushDevice();
      await disableWebPush();
    }
    api.logout();
    setUser(null);

    if (endSessionUrl) {
      // Redirect to Authentik's end-session endpoint, which will then redirect back to the app
      const redirectBack = encodeURIComponent(publicOrigin());
      if (isBundledAndroid()) {
        try {
          const target = new URL(endSessionUrl);
          if (target.protocol === 'https:' && !target.username && !target.password) {
            target.searchParams.set('post_logout_redirect_uri', publicOrigin());
            await openAuthUrl(target.href);
          }
        } catch {}
        return;
      }
      window.location.href = `${endSessionUrl}?post_logout_redirect_uri=${redirectBack}`;
    }
  };

  const refreshUser = async () => {
    if (api.isAuthenticated()) {
      const userData = await api.getCurrentUser();
      setUser(userData);
    }
  };

  const value = {
    user,
    loading,
    login,
    verifyMfa,
    register,
    initializeSetup,
    logout,
    refreshUser,
    isAuthenticated: !!user,
  };

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
