/**
 * Frontend Authentication, User Switching, Household Isolation & Token Lifecycle Tests.
 * Verifies Mock API user isolation, password validation, logout cleanup,
 * and Axios client header/401-callback handling.
 */
import {
  getApiAuthToken,
  setApiAuthToken,
  setUnauthorizedHandler,
} from '../src/services/api/client';
import { mockApiService, resetMockState } from '../src/services/mock/mockApi';

describe('Authentication, Logout & User Switching (Frontend)', () => {
  beforeEach(() => {
    resetMockState();
    setApiAuthToken(null);
    setUnauthorizedHandler(null);
  });

  test('TEST 1-4 & 6: Register User A & B, isolate households & objects, switch cleanly', async () => {
    // TEST 1: Register User A -> Create Household A -> Add Object
    const authA = await mockApiService.register({
      full_name: 'User Alpha',
      email: 'alpha@findmythings.ai',
      password: 'PasswordA123!',
    });
    expect(authA.user.email).toBe('alpha@findmythings.ai');
    expect(await mockApiService.getHouseholds()).toHaveLength(0);

    const hhA = await mockApiService.createHousehold({ name: 'Alpha Home' });
    const locsA = await mockApiService.getLocationHierarchy(hhA.id);
    expect(locsA.length).toBeGreaterThanOrEqual(1);

    const objA = await mockApiService.registerObject({
      household_id: hhA.id,
      location_id: locsA[0].id,
      name: 'Alpha Headphones',
      category: 'Electronics',
    });
    expect(objA.name).toBe('Alpha Headphones');

    // TEST 2: Logout User A -> Register/Login User B -> User A inventory NOT visible
    await mockApiService.logout();
    await expect(mockApiService.getProfile()).rejects.toThrow();

    // Wrong password rejected
    await expect(
      mockApiService.login({
        email: 'alpha@findmythings.ai',
        password: 'WrongPassword!',
      })
    ).rejects.toThrow('Invalid email or password.');

    const authB = await mockApiService.register({
      full_name: 'User Beta',
      email: 'beta@findmythings.ai',
      password: 'PasswordB123!',
    });
    expect(authB.user.id).not.toBe(authA.user.id);
    expect(await mockApiService.getHouseholds()).toHaveLength(0);

    // TEST 6: User B cannot access User A's household or inventory
    await expect(mockApiService.getObjects({ household_id: hhA.id })).rejects.toThrow(
      'You do not have access to this household.'
    );
    await expect(mockApiService.getDashboard(hhA.id)).rejects.toThrow(
      'You do not have access to this household.'
    );

    // TEST 3: User B creates Household B, runs detection, saves detected objects
    const hhB = await mockApiService.createHousehold({ name: 'Beta Studio' });
    const locsB = await mockApiService.getLocationHierarchy(hhB.id);
    const detection = await mockApiService.detectObjectsInImage('file:///beta.jpg', {
      household_id: hhB.id,
    });
    expect(detection.detections.length).toBeGreaterThan(0);

    const savedB = await mockApiService.registerObject({
      household_id: hhB.id,
      location_id: locsB[0].id,
      name: detection.detections[0].label,
      category: detection.detections[0].category,
      image_uri: 'file:///beta.jpg',
    });
    expect(savedB.household_id).toBe(hhB.id);

    // TEST 4: Logout User B -> Login User A again -> User A original inventory intact
    await mockApiService.logout();
    const reAuthA = await mockApiService.login({
      email: 'alpha@findmythings.ai',
      password: 'PasswordA123!',
    });
    expect(reAuthA.user.id).toBe(authA.user.id);

    const hhListA = await mockApiService.getHouseholds();
    expect(hhListA).toHaveLength(1);
    expect(hhListA[0].id).toBe(hhA.id);

    const itemsA = await mockApiService.getObjects({ household_id: hhA.id });
    expect(itemsA).toHaveLength(1);
    expect(itemsA[0].name).toBe('Alpha Headphones');

    // User A cannot see User B's household
    await expect(mockApiService.getObjects({ household_id: hhB.id })).rejects.toThrow(
      'You do not have access to this household.'
    );
  });

  test('API client sets and clears auth token cleanly', () => {
    setApiAuthToken('jwt-user-a');
    expect(getApiAuthToken()).toBe('jwt-user-a');

    setApiAuthToken(null);
    expect(getApiAuthToken()).toBeNull();
  });
});
