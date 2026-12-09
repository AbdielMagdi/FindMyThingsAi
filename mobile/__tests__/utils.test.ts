import {
  buildLocationTree,
  flattenLocationTree,
  formatConfidence,
  getObservationLabel,
} from '../src/utils/formatters';
import {
  isValidEmail,
  isValidUrl,
  redactSensitiveOcrText,
  validatePassword,
} from '../src/utils/validation';
import { INITIAL_LOCATIONS } from '../src/services/mock/mockData';

describe('Utilities & Validation', () => {
  test('builds and flattens hierarchical location tree cleanly', () => {
    const tree = buildLocationTree(INITIAL_LOCATIONS);
    expect(tree).toHaveLength(1);
    expect(tree[0].name).toBe('Home');

    const bedroom = tree[0].children?.find((c) => c.name === 'Bedroom');
    expect(bedroom).toBeDefined();
    const wardrobe = bedroom?.children?.find((c) => c.name === 'Wardrobe');
    expect(wardrobe?.children?.map((c) => c.name)).toEqual(
      expect.arrayContaining(['Top Shelf', 'Bottom Drawer'])
    );

    const flat = flattenLocationTree(tree);
    expect(flat.length).toBe(INITIAL_LOCATIONS.length);
    const topShelf = flat.find((l) => l.name === 'Top Shelf');
    expect(topShelf?.depth).toBe(3);
  });

  test('redacts sensitive card numbers, IDs, and PIN/CVV from OCR text', () => {
    const raw =
      'WARRANTY BILL\nCard: 4532-1190-8821-4410\nSSN: 123-45-6789\nPIN: 4829\nItem: Headphones';
    const { sanitizedText, redactedFields } = redactSensitiveOcrText(raw);

    expect(sanitizedText).not.toContain('4532-1190-8821-4410');
    expect(sanitizedText).not.toContain('123-45-6789');
    expect(sanitizedText).not.toContain('4829');
    expect(sanitizedText).toContain('Item: Headphones');
    expect(redactedFields).toEqual(
      expect.arrayContaining(['Card / Account Number', 'Government ID', 'Security Code / PIN'])
    );
  });

  test('validates emails, URLs, and passwords', () => {
    expect(isValidEmail('user@findmythings.ai')).toBe(true);
    expect(isValidEmail('invalid-email')).toBe(false);

    expect(isValidUrl('http://localhost:8000/api/v1')).toBe(true);
    expect(isValidUrl('https://api.findmythings.ai/api/v1')).toBe(true);
    expect(isValidUrl('ftp://invalid.host')).toBe(false);

    expect(validatePassword('12345')).not.toBeNull();
    expect(validatePassword('securePass123')).toBeNull();
  });

  test('formats confidence percentages and observation labels', () => {
    expect(formatConfidence(0.942)).toBe('94%');
    expect(formatConfidence(1.4)).toBe('100%');
    expect(formatConfidence(-0.2)).toBe('0%');
    expect(getObservationLabel('missing_in_scan')).toBe('Not Seen in Latest Scan');
  });
});
