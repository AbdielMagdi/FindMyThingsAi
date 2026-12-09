import { mockApiService, resetMockState } from '../src/services/mock/mockApi';

describe('FindMyThings AI End-to-End Frontend Workflows (Mock Service)', () => {
  beforeEach(() => {
    resetMockState();
  });

  test('Auth & Household RBAC workflow works end-to-end', async () => {
    const auth = await mockApiService.login({
      email: 'abinaya@findmythings.ai',
      password: 'password123',
    });
    expect(auth.user.full_name).toBe('Abinaya Shree');
    expect(auth.tokens.access_token).toBeTruthy();

    const newHousehold = await mockApiService.createHousehold({
      name: 'Study Dorm',
      description: 'Hostel room inventory',
    });
    expect(newHousehold.name).toBe('Study Dorm');

    const invited = await mockApiService.inviteHouseholdMember(newHousehold.id, {
      email: 'roommate@example.com',
      role: 'member',
    });
    expect(invited.role).toBe('member');

    const promoted = await mockApiService.updateMemberRole(
      newHousehold.id,
      invited.id,
      'admin'
    );
    expect(promoted.role).toBe('admin');
  });

  test('Location hierarchy creation, cascading rename, and safe deletion protection', async () => {
    const newBox = await mockApiService.createLocation({
      household_id: 'hh-1',
      parent_id: 'loc-drawer-1',
      name: 'Cable Organizer Box',
      location_type: 'box',
    });
    expect(newBox.full_path).toBe(
      'Home > Bedroom > Study Table > Drawer 1 > Cable Organizer Box'
    );

    // Deleting a non-empty location must be rejected safely
    await expect(mockApiService.deleteLocation('loc-drawer-1')).rejects.toThrow();

    // Deleting an empty leaf location succeeds
    await expect(mockApiService.deleteLocation(newBox.id)).resolves.toBeUndefined();
  });

  test('Object registration with OCR redaction, verification, and location history', async () => {
    const created = await mockApiService.registerObject({
      household_id: 'hh-1',
      location_id: 'loc-bottom-drawer',
      name: 'Router Warranty Slip',
      category: 'Documents & Bills',
      is_document: true,
      ocr_extracted_text: 'TP-Link Router Warranty Card 4111-2222-3333-4444',
      store_ocr_text: true,
    });

    expect(created.ocr_redacted).toBe(true);
    expect(created.ocr_extracted_text).not.toContain('4111-2222-3333-4444');
    expect(created.freshness.status).toBe('recently_verified');

    const historyBefore = await mockApiService.getLocationHistory(created.id);
    expect(historyBefore.length).toBe(1);

    await mockApiService.verifyObjectLocation(created.id, 'Checked in bottom drawer');
    const historyAfter = await mockApiService.getLocationHistory(created.id);
    expect(historyAfter.length).toBe(2);
    expect(historyAfter[0].observation_type).toBe('confirmed');
  });

  test('Multimodal search (Text, OCR, Voice, Image) and evidence-based recommendations', async () => {
    const chargerSearch = await mockApiService.searchByText(
      'hh-1',
      'Where is my charger?'
    );
    expect(chargerSearch.total_results).toBeGreaterThan(0);
    expect(chargerSearch.results[0].object.name).toContain('Charger');

    const laptopSearch = await mockApiService.searchByText('hh-1', 'laptop');
    expect(laptopSearch.recommendations.length).toBeGreaterThan(0);
    // Verify recommendations have supporting inventory/search evidence
    laptopSearch.recommendations.forEach((rec) => {
      expect(rec.co_location_count + rec.co_search_count).toBeGreaterThan(0);
      expect(rec.reason.length).toBeGreaterThan(0);
    });

    const ocrSearch = await mockApiService.searchByText('hh-1', 'warranty', {
      documents_only: true,
    });
    expect(ocrSearch.results.every((r) => r.object.is_document)).toBe(true);

    const voiceSearch = await mockApiService.searchByVoice('hh-1', {
      fallbackTranscript: 'Find my black calculator',
    });
    expect(voiceSearch.transcribed_text).toBe('Find my black calculator');
    expect(voiceSearch.results[0].object.name).toContain('Calculator');

    const imgSearch = await mockApiService.searchByImage('hh-1', 'file:///ref.jpg');
    expect(imgSearch.query_type).toBe('image');
    expect(imgSearch.results.length).toBeGreaterThan(0);
  });

  test('Visual storage comparison detects changes and never auto-deletes missing items', async () => {
    const report = await mockApiService.compareStorageImage(
      'hh-1',
      'loc-drawer-1',
      'file:///new-drawer-scan.jpg'
    );

    expect(report.summary.added_count).toBeGreaterThanOrEqual(1);
    expect(report.summary.missing_count).toBeGreaterThanOrEqual(1);

    const missingItem = report.items.find((i) => i.change_type === 'missing');
    expect(missingItem?.existing_object).toBeTruthy();

    // Confirm marking missing item as possibly_moved (not deleted!)
    const addedItem = report.items.find((i) => i.change_type === 'added')!;
    const confirmRes = await mockApiService.confirmInventoryChanges({
      comparison_id: report.comparison_id,
      location_id: report.location_id,
      actions: [
        {
          temp_id: addedItem.temp_id,
          action: 'confirm_add',
          object_name: addedItem.detected_label ?? 'Power Bank',
          category: 'Electronics',
        },
        {
          temp_id: missingItem!.temp_id,
          action: 'mark_possibly_moved',
          object_id: missingItem!.existing_object!.id,
        },
      ],
    });

    expect(confirmRes.added_count).toBe(1);
    expect(confirmRes.history_entries_created).toBeGreaterThanOrEqual(2);

    // Ensure the missing object still exists and is NOT archived/deleted
    const stillExists = await mockApiService.getObjectDetails(
      missingItem!.existing_object!.id
    );
    expect(stillExists.is_archived).toBe(false);
    expect(stillExists.freshness.status).toBe('possibly_moved');
  });
});
