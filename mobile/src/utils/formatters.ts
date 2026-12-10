/**
 * Display formatting helpers for dates, confidence scores, and location trees.
 */
import { Location, LocationType } from '../types/api';

export function formatRelativeTime(isoDate: string): string {
  const date = new Date(isoDate);
  if (Number.isNaN(date.getTime())) return 'Unknown date';

  const now = Date.now();
  const diffSec = Math.max(0, Math.floor((now - date.getTime()) / 1000));

  if (diffSec < 60) return 'Just now';
  const diffMin = Math.floor(diffSec / 60);
  if (diffMin < 60) return `${diffMin}m ago`;
  const diffHr = Math.floor(diffMin / 60);
  if (diffHr < 24) return `${diffHr}h ago`;
  const diffDays = Math.floor(diffHr / 24);
  if (diffDays === 1) return 'Yesterday';
  if (diffDays < 30) return `${diffDays} days ago`;
  const diffMonths = Math.floor(diffDays / 30);
  if (diffMonths < 12) return `${diffMonths} mo ago`;
  return date.toLocaleDateString();
}

export function formatDateTime(isoDate: string): string {
  const date = new Date(isoDate);
  if (Number.isNaN(date.getTime())) return 'Unknown';
  return date.toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export function formatConfidence(confidence: number): string {
  const clamped = Math.max(0, Math.min(1, confidence));
  return `${Math.round(clamped * 100)}%`;
}

export function getLocationIcon(type: LocationType): string {
  switch (type) {
    case 'home':
      return 'home-outline';
    case 'room':
      return 'bed-outline';
    case 'furniture':
      return 'file-tray-stacked-outline';
    case 'shelf':
      return 'layers-outline';
    case 'drawer':
      return 'albums-outline';
    case 'box':
      return 'cube-outline';
    default:
      return 'location-outline';
  }
}

export function flattenLocationTree(nodes: Location[], depth = 0): Array<Location & { depth: number }> {
  const result: Array<Location & { depth: number }> = [];
  for (const node of nodes) {
    result.push({ ...node, depth });
    if (node.children && node.children.length > 0) {
      result.push(...flattenLocationTree(node.children, depth + 1));
    }
  }
  return result;
}

export function buildLocationTree(flatLocations: Location[]): Location[] {
  const map = new Map<string, Location>();
  const roots: Location[] = [];

  for (const loc of flatLocations) {
    map.set(loc.id, { ...loc, children: [] });
  }

  for (const loc of map.values()) {
    if (loc.parent_id && map.has(loc.parent_id)) {
      map.get(loc.parent_id)!.children!.push(loc);
    } else {
      roots.push(loc);
    }
  }

  return roots;
}

export function getObservationLabel(type: string): string {
  switch (type) {
    case 'registered':
      return 'Initial Registration';
    case 'confirmed':
      return 'Location Confirmed';
    case 'redetected':
      return 'Re-detected in Scan';
    case 'moved':
      return 'Moved to New Location';
    case 'missing_in_scan':
      return 'Not Seen in Latest Scan';
    case 'manual_update':
      return 'Manual Location Update';
    default:
      return 'Location Observation';
  }
}
