import React, { createContext, useContext, useState, useEffect, useCallback } from 'react';
import type { UserInfo } from '../api/client';

interface AuthState {
  user: UserInfo | null;
  token: string | null;
  isAuthenticated: boolean;
  pendingCountVersion: number;
  login: (user: UserInfo, token: string) => void;
  logout: () => void;
  notifyPendingCountChanged: () => void;
}

const AuthContext = createContext<AuthState>({
  user: null,
  token: null,
  isAuthenticated: false,
  pendingCountVersion: 0,
  login: () => {},
  logout: () => {},
  notifyPendingCountChanged: () => {},
});

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<UserInfo | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [pendingCountVersion, setPendingCountVersion] = useState(0);

  useEffect(() => {
    // Restore from localStorage on mount
    const savedToken = localStorage.getItem('access_token');
    const savedUser = localStorage.getItem('user');
    if (savedToken && savedUser) {
      try {
        setToken(savedToken);
        setUser(JSON.parse(savedUser));
      } catch {
        localStorage.removeItem('access_token');
        localStorage.removeItem('user');
      }
    }
  }, []);

  const login = useCallback((userInfo: UserInfo, accessToken: string) => {
    localStorage.setItem('access_token', accessToken);
    localStorage.setItem('user', JSON.stringify(userInfo));
    setToken(accessToken);
    setUser(userInfo);
  }, []);

  const logout = useCallback(() => {
    localStorage.removeItem('access_token');
    localStorage.removeItem('user');
    setToken(null);
    setUser(null);
  }, []);

  const notifyPendingCountChanged = useCallback(() => {
    setPendingCountVersion((v) => v + 1);
  }, []);

  return (
    <AuthContext.Provider
      value={{
        user,
        token,
        isAuthenticated: !!token && !!user,
        pendingCountVersion,
        login,
        logout,
        notifyPendingCountChanged,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  return useContext(AuthContext);
}
