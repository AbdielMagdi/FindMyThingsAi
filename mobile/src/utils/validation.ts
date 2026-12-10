/**
 * Form validation utilities for Auth, Objects, Locations, and Settings.
 */

export function isValidEmail(email: string): boolean {
  return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim());
}

export function validatePassword(password: string, minLength = 6): string | null {
  if (!password || password.length < minLength) {
    return `Password must be at least ${minLength} characters long.`;
  }
  return null;
}

export function validateRequired(value: string, fieldLabel: string): string | null {
  if (!value || !value.trim()) {
    return `${fieldLabel} is required.`;
  }
  return null;
}

export function isValidUrl(url: string): boolean {
  try {
    const parsed = new URL(url.trim());
    return parsed.protocol === 'http:' || parsed.protocol === 'https:';
  } catch {
    return false;
  }
}

/**
 * Client-side helper to redact common sensitive patterns (credit cards, SSNs,
 * bank account sequences) when OCR privacy protection is enabled.
 */
export function redactSensitiveOcrText(rawText: string): {
  sanitizedText: string;
  redactedFields: string[];
} {
  const redactedFields: string[] = [];
  let text = rawText;

  // Mask 13-19 digit card/account numbers
  const cardPattern = /\b(?:\d[ -]*?){13,19}\b/g;
  if (cardPattern.test(text)) {
    redactedFields.push('Card / Account Number');
    text = text.replace(cardPattern, '[REDACTED-NUMBER]');
  }

  // Mask SSN-like / national ID patterns (XXX-XX-XXXX)
  const idPattern = /\b\d{3}-\d{2}-\d{4}\b/g;
  if (idPattern.test(text)) {
    redactedFields.push('Government ID');
    text = text.replace(idPattern, '[REDACTED-ID]');
  }

  // Mask phone numbers if flagged as sensitive
  const cvvPattern = /\b(?:CVV|CVC|PIN)[:\s]*\d{3,4}\b/gi;
  if (cvvPattern.test(text)) {
    redactedFields.push('Security Code / PIN');
    text = text.replace(cvvPattern, '[REDACTED-CODE]');
  }

  return { sanitizedText: text, redactedFields };
}
