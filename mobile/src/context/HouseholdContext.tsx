/**
 * Household Context.
 * Manages active household selection, shared members, and Role-Based Access Control (RBAC).
 */
import AsyncStorage from '@react-native-async-storage/async-storage';
import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { getApiService } from '../services';
import { Household, HouseholdMember, HouseholdRole } from '../types/api';
import { useAppConfig } from './AppConfigContext';
import { useAuth } from './AuthContext';

const ACTIVE_HH_KEY = '@fmt_active_household_id';

interface HouseholdContextValue {
  households: Household[];
  activeHousehold: Household | null;
  members: HouseholdMember[];
  currentUserRole: HouseholdRole;
  canEditInventory: boolean;
  canManageMembers: boolean;
  isLoading: boolean;
  inventoryRevision: number;
  refreshHouseholds: () => Promise<void>;
  selectHousehold: (householdId: string) => Promise<void>;
  createHousehold: (name: string, description?: string) => Promise<Household>;
  joinHousehold: (inviteCode: string) => Promise<Household>;
  bumpInventoryRevision: () => void;
}

const HouseholdContext = createContext<HouseholdContextValue | undefined>(undefined);

export const HouseholdProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { user, isAuthenticated } = useAuth();
  const { useMockApi } = useAppConfig();
  const [households, setHouseholds] = useState<Household[]>([]);
  const [activeHousehold, setActiveHousehold] = useState<Household | null>(null);
  const [members, setMembers] = useState<HouseholdMember[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [inventoryRevision, setInventoryRevision] = useState(0);

  const loadMembers = useCallback(async (householdId: string) => {
    try {
      const list = await getApiService().getHouseholdMembers(householdId);
      setMembers(list);
    } catch {
      setMembers([]);
    }
  }, []);

  const refreshHouseholds = useCallback(async () => {
    if (!isAuthenticated) {
      setHouseholds([]);
      setActiveHousehold(null);
      setMembers([]);
      return;
    }

    setIsLoading(true);
    try {
      const list = await getApiService().getHouseholds();
      setHouseholds(list);

      const savedId = await AsyncStorage.getItem(ACTIVE_HH_KEY);
      const chosen =
        list.find((h) => h.id === savedId) ?? list[0] ?? null;
      setActiveHousehold(chosen);
      if (chosen) {
        await AsyncStorage.setItem(ACTIVE_HH_KEY, chosen.id);
        await loadMembers(chosen.id);
      }
    } catch {
      // Errors handled by individual screens with retry UI
    } finally {
      setIsLoading(false);
    }
  }, [isAuthenticated, loadMembers]);

  useEffect(() => {
    refreshHouseholds();
  }, [refreshHouseholds, useMockApi]);

  const selectHousehold = async (householdId: string) => {
    const found = households.find((h) => h.id === householdId);
    if (!found) return;
    setActiveHousehold(found);
    await AsyncStorage.setItem(ACTIVE_HH_KEY, found.id);
    await loadMembers(found.id);
    setInventoryRevision((r) => r + 1);
  };

  const createHousehold = async (name: string, description?: string) => {
    const created = await getApiService().createHousehold({ name, description });
    await refreshHouseholds();
    await selectHousehold(created.id);
    return created;
  };

  const joinHousehold = async (inviteCode: string) => {
    const joined = await getApiService().joinHouseholdByCode(inviteCode);
    await refreshHouseholds();
    await selectHousehold(joined.id);
    return joined;
  };

  const bumpInventoryRevision = useCallback(() => {
    setInventoryRevision((r) => r + 1);
  }, []);

  const currentMember = members.find(
    (m) => m.user_id === user?.id || m.user.email === user?.email
  );
  const currentUserRole: HouseholdRole = currentMember?.role ?? 'owner';
  const canEditInventory = currentUserRole !== 'viewer';
  const canManageMembers = currentUserRole === 'owner' || currentUserRole === 'admin';

  return (
    <HouseholdContext.Provider
      value={{
        households,
        activeHousehold,
        members,
        currentUserRole,
        canEditInventory,
        canManageMembers,
        isLoading,
        inventoryRevision,
        refreshHouseholds,
        selectHousehold,
        createHousehold,
        joinHousehold,
        bumpInventoryRevision,
      }}
    >
      {children}
    </HouseholdContext.Provider>
  );
};

export function useHousehold(): HouseholdContextValue {
  const ctx = useContext(HouseholdContext);
  if (!ctx) throw new Error('useHousehold must be used inside HouseholdProvider');
  return ctx;
}
