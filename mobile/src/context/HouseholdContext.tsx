/**
 * Household Context.
 * Manages per-user household memberships, active household selection, shared members,
 * and Role-Based Access Control (RBAC).
 *
 * Guarantees:
 * - Clears all household & member state immediately when user logs out or switches.
 * - Persists active household per user (`@fmt_active_household_id:<userId>`) so one
 *   user's selection never leaks into another user's session.
 * - Eliminates stale React closures on `createHousehold` and `joinHousehold`.
 */
import AsyncStorage from '@react-native-async-storage/async-storage';
import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
} from 'react';
import { getApiService } from '../services';
import { Household, HouseholdMember, HouseholdRole } from '../types/api';
import { useAppConfig } from './AppConfigContext';
import { LEGACY_ACTIVE_HH_KEY, useAuth } from './AuthContext';

function activeHouseholdKeyForUser(userId: string): string {
  return `${LEGACY_ACTIVE_HH_KEY}:${userId}`;
}

interface HouseholdContextValue {
  households: Household[];
  activeHousehold: Household | null;
  members: HouseholdMember[];
  currentUserRole: HouseholdRole;
  canEditInventory: boolean;
  canManageMembers: boolean;
  isLoading: boolean;
  error: string | null;
  inventoryRevision: number;
  refreshHouseholds: (preferredHouseholdId?: string) => Promise<Household[]>;
  selectHousehold: (householdId: string, candidateList?: Household[]) => Promise<void>;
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
  const [error, setError] = useState<string | null>(null);
  const [inventoryRevision, setInventoryRevision] = useState(0);

  // Track latest request ID to discard stale responses if user switches rapidly
  const requestSeqRef = useRef(0);
  const currentUserId = user?.id ?? null;

  const loadMembers = useCallback(async (householdId: string, reqSeq?: number) => {
    try {
      const list = await getApiService().getHouseholdMembers(householdId);
      if (reqSeq !== undefined && reqSeq !== requestSeqRef.current) return;
      setMembers(list);
    } catch {
      if (reqSeq !== undefined && reqSeq !== requestSeqRef.current) return;
      setMembers([]);
    }
  }, []);

  const refreshHouseholds = useCallback(
    async (preferredHouseholdId?: string): Promise<Household[]> => {
      const seq = ++requestSeqRef.current;

      if (!isAuthenticated || !currentUserId) {
        setHouseholds([]);
        setActiveHousehold(null);
        setMembers([]);
        setError(null);
        setIsLoading(false);
        return [];
      }

      setIsLoading(true);
      setError(null);
      try {
        const list = await getApiService().getHouseholds();
        if (seq !== requestSeqRef.current) return list;

        setHouseholds(list);

        const storageKey = activeHouseholdKeyForUser(currentUserId);
        const savedId =
          preferredHouseholdId ?? (await AsyncStorage.getItem(storageKey));

        // Only ever select a household that belongs to THIS authenticated user's list
        const chosen =
          (savedId ? list.find((h) => h.id === savedId) : undefined) ??
          list[0] ??
          null;

        setActiveHousehold(chosen);

        if (chosen) {
          await AsyncStorage.setItem(storageKey, chosen.id);
          await loadMembers(chosen.id, seq);
        } else {
          await AsyncStorage.removeItem(storageKey);
          setMembers([]);
        }
        setInventoryRevision((r) => r + 1);
        return list;
      } catch (err) {
        if (seq !== requestSeqRef.current) return [];
        // Never retain previous user's household state on error
        setHouseholds([]);
        setActiveHousehold(null);
        setMembers([]);
        setError(
          err instanceof Error ? err.message : 'Unable to load your households.'
        );
        return [];
      } finally {
        if (seq === requestSeqRef.current) {
          setIsLoading(false);
        }
      }
    },
    [isAuthenticated, currentUserId, loadMembers]
  );

  // Immediately clear prior user's state and load the newly authenticated user's households
  useEffect(() => {
    setHouseholds([]);
    setActiveHousehold(null);
    setMembers([]);
    setError(null);
    refreshHouseholds();
  }, [currentUserId, isAuthenticated, useMockApi, refreshHouseholds]);

  const selectHousehold = useCallback(
    async (householdId: string, candidateList?: Household[]) => {
      if (!currentUserId) return;
      const pool = candidateList ?? households;
      const found = pool.find((h) => h.id === householdId);
      if (!found) return;

      const seq = ++requestSeqRef.current;
      setActiveHousehold(found);
      await AsyncStorage.setItem(activeHouseholdKeyForUser(currentUserId), found.id);
      await loadMembers(found.id, seq);
      setInventoryRevision((r) => r + 1);
    },
    [currentUserId, households, loadMembers]
  );

  const createHousehold = useCallback(
    async (name: string, description?: string): Promise<Household> => {
      const created = await getApiService().createHousehold({ name, description });
      // Pass `created.id` directly to avoid stale React closure on `households`
      const updatedList = await refreshHouseholds(created.id);
      if (!updatedList.some((h) => h.id === created.id)) {
        // Ensure active household is set even if a subsequent list call lags
        setHouseholds((prev) => [created, ...prev.filter((h) => h.id !== created.id)]);
        setActiveHousehold(created);
        if (currentUserId) {
          await AsyncStorage.setItem(
            activeHouseholdKeyForUser(currentUserId),
            created.id
          );
        }
      }
      return created;
    },
    [currentUserId, refreshHouseholds]
  );

  const joinHousehold = useCallback(
    async (inviteCode: string): Promise<Household> => {
      const joined = await getApiService().joinHouseholdByCode(inviteCode);
      await refreshHouseholds(joined.id);
      return joined;
    },
    [refreshHouseholds]
  );

  const bumpInventoryRevision = useCallback(() => {
    setInventoryRevision((r) => r + 1);
  }, []);

  const currentMember = members.find(
    (m) =>
      (user?.id && m.user_id === user.id) ||
      (user?.email && m.user.email.toLowerCase() === user.email.toLowerCase())
  );
  const currentUserRole: HouseholdRole =
    currentMember?.role ??
    (activeHousehold && user?.id && activeHousehold.created_by === user.id
      ? 'owner'
      : 'viewer');
  const canEditInventory = Boolean(activeHousehold) && currentUserRole !== 'viewer';
  const canManageMembers =
    Boolean(activeHousehold) &&
    (currentUserRole === 'owner' || currentUserRole === 'admin');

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
        error,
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
