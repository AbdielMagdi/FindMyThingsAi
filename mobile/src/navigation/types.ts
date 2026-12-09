/**
 * Strongly-typed React Navigation parameter lists for all 22 screens.
 */
import {
  DetectionResponse,
  DetectedObjectCandidate,
  OCRResult,
  SearchResponse,
} from '../types/api';

export type AuthStackParamList = {
  Onboarding: undefined;
  Login: undefined;
  Register: undefined;
};

export type MainTabParamList = {
  HomeTab: undefined;
  InventoryTab: { filterLocationId?: string; filterFreshness?: string } | undefined;
  AddTab: undefined;
  SearchTab: { initialQuery?: string } | undefined;
  ProfileTab: undefined;
};

export interface DraftObjectItem {
  tempId: string;
  name: string;
  category: string;
  confidence?: number;
  bbox?: DetectedObjectCandidate['bbox'];
  description?: string;
  color?: string;
  brand?: string;
  isDocument?: boolean;
  ocrText?: string;
}

export type AppStackParamList = {
  MainTabs: undefined;

  // Household & Location Management
  HouseholdManagement: undefined;
  LocationSelection: {
    mode: 'manage' | 'select';
    selectedLocationId?: string;
    returnTo?: 'ObjectConfirmation' | 'StorageComparison' | 'ObjectDetails';
    objectIdToMove?: string;
    draftPayload?: {
      imageUri?: string;
      draftItems: DraftObjectItem[];
      isManual?: boolean;
    };
  };

  // Visual Registration & Detection Pipeline
  CameraCapture: {
    purpose?: 'register' | 'image_search' | 'compare';
    locationId?: string;
    locationPath?: string;
  };
  ImagePreview: {
    imageUri: string;
    purpose: 'register' | 'image_search' | 'compare';
    locationId?: string;
    locationPath?: string;
  };
  ObjectDetectionResults: {
    imageUri: string;
    detectionResponse: DetectionResponse;
  };
  ObjectConfirmation: {
    imageUri?: string;
    draftItems: DraftObjectItem[];
    isManual?: boolean;
    selectedLocationId?: string;
    selectedLocationPath?: string;
    ocrPreview?: OCRResult | null;
  };

  // Inventory & Object Details
  ObjectDetails: {
    objectId: string;
  };

  // Multimodal Search
  ImageSearch: {
    initialImageUri?: string;
  };
  VoiceSearch: undefined;
  SearchResults: {
    searchResponse: SearchResponse;
    referenceImageUri?: string;
  };

  // Intelligence Modules
  LocationHistory: {
    objectId: string;
    objectName: string;
  };
  StorageComparison: {
    locationId?: string;
    locationPath?: string;
    newImageUri?: string;
  };
  Recommendations: {
    objectId?: string;
    objectName?: string;
  };

  // Settings
  Settings: undefined;
};
