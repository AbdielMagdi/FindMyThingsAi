/**
 * Interactive YOLO Bounding Box Overlay.
 * Renders normalized bounding boxes over a photo with color-coded labels and
 * confidence scores. Tapping a box toggles selection or focuses the candidate.
 */
import React, { useState } from 'react';
import {
  Image,
  LayoutChangeEvent,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
} from 'react-native';
import { DetectedObjectCandidate } from '../types/api';
import { formatConfidence } from '../utils/formatters';
import { BBOX_PALETTE, COLORS, RADIUS } from '../utils/theme';

interface BoundingBoxOverlayProps {
  imageUri: string;
  detections: DetectedObjectCandidate[];
  selectedIds: Record<string, boolean>;
  renamedLabels?: Record<string, string>;
  onToggleSelect?: (detectionId: string) => void;
  height?: number;
}

export const BoundingBoxOverlay: React.FC<BoundingBoxOverlayProps> = ({
  imageUri,
  detections,
  selectedIds,
  renamedLabels = {},
  onToggleSelect,
  height = 280,
}) => {
  const [boxArea, setBoxArea] = useState({ width: 0, height });

  const handleLayout = (e: LayoutChangeEvent) => {
    const { width, height: h } = e.nativeEvent.layout;
    setBoxArea({ width, height: h });
  };

  return (
    <View style={[styles.container, { height }]} onLayout={handleLayout}>
      <Image source={{ uri: imageUri }} style={styles.image} resizeMode="cover" />
      {boxArea.width > 0 &&
        detections.map((det, idx) => {
          const color = BBOX_PALETTE[idx % BBOX_PALETTE.length];
          const isSelected = selectedIds[det.detection_id] !== false;
          const label = renamedLabels[det.detection_id] || det.label;

          const left = Math.max(0, Math.min(1, det.bbox.x)) * boxArea.width;
          const top = Math.max(0, Math.min(1, det.bbox.y)) * boxArea.height;
          const width = Math.max(0.08, Math.min(1, det.bbox.width)) * boxArea.width;
          const boxHeight = Math.max(0.08, Math.min(1, det.bbox.height)) * boxArea.height;

          return (
            <TouchableOpacity
              key={det.detection_id}
              activeOpacity={0.85}
              onPress={() => onToggleSelect?.(det.detection_id)}
              style={[
                styles.bbox,
                {
                  left,
                  top,
                  width,
                  height: boxHeight,
                  borderColor: isSelected ? color : COLORS.textMuted,
                  backgroundColor: isSelected
                    ? `${color}22`
                    : 'rgba(148, 163, 184, 0.14)',
                  borderStyle: isSelected ? 'solid' : 'dashed',
                },
              ]}
            >
              <View
                style={[
                  styles.labelTag,
                  { backgroundColor: isSelected ? color : COLORS.textSecondary },
                ]}
              >
                <Text style={styles.labelText} numberOfLines={1}>
                  {label} {formatConfidence(det.confidence)}
                </Text>
              </View>
            </TouchableOpacity>
          );
        })}
    </View>
  );
};

const styles = StyleSheet.create({
  container: {
    width: '100%',
    borderRadius: RADIUS.lg,
    overflow: 'hidden',
    backgroundColor: COLORS.navy,
    position: 'relative',
  },
  image: {
    width: '100%',
    height: '100%',
  },
  bbox: {
    position: 'absolute',
    borderWidth: 2.5,
    borderRadius: 8,
  },
  labelTag: {
    alignSelf: 'flex-start',
    paddingHorizontal: 6,
    paddingVertical: 2,
    borderBottomRightRadius: 6,
    borderTopLeftRadius: 4,
    maxWidth: '100%',
  },
  labelText: {
    color: COLORS.white,
    fontSize: 10,
    fontWeight: '700',
  },
});
