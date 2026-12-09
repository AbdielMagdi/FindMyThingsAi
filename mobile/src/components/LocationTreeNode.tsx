import { Ionicons } from '@expo/vector-icons';
import React, { useState } from 'react';
import { StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { Location } from '../types/api';
import { getLocationIcon } from '../utils/formatters';
import { COLORS, RADIUS, SPACING, TYPOGRAPHY } from '../utils/theme';

interface LocationTreeNodeProps {
  node: Location;
  depth?: number;
  selectedId?: string | null;
  selectable?: boolean;
  canEdit?: boolean;
  onSelect?: (location: Location) => void;
  onAddChild?: (parent: Location) => void;
  onEdit?: (location: Location) => void;
  onDelete?: (location: Location) => void;
  onCompare?: (location: Location) => void;
}

export const LocationTreeNode: React.FC<LocationTreeNodeProps> = ({
  node,
  depth = 0,
  selectedId,
  selectable = false,
  canEdit = true,
  onSelect,
  onAddChild,
  onEdit,
  onDelete,
  onCompare,
}) => {
  const [expanded, setExpanded] = useState(true);
  const hasChildren = Boolean(node.children && node.children.length > 0);
  const isSelected = selectedId === node.id;

  return (
    <View>
      <TouchableOpacity
        activeOpacity={0.8}
        onPress={() => {
          if (onSelect) {
            onSelect(node);
          } else if (hasChildren) {
            setExpanded((e) => !e);
          }
        }}
        style={[
          styles.row,
          { marginLeft: depth * 18 },
          isSelected && styles.selectedRow,
        ]}
      >
        <TouchableOpacity
          disabled={!hasChildren}
          onPress={() => setExpanded((e) => !e)}
          style={styles.expandBtn}
        >
          {hasChildren ? (
            <Ionicons
              name={expanded ? 'chevron-down' : 'chevron-forward'}
              size={16}
              color={COLORS.textSecondary}
            />
          ) : (
            <View style={styles.leafDot} />
          )}
        </TouchableOpacity>

        <View style={[styles.iconBox, isSelected && styles.selectedIconBox]}>
          <Ionicons
            name={getLocationIcon(node.location_type) as keyof typeof Ionicons.glyphMap}
            size={17}
            color={isSelected ? COLORS.white : COLORS.primary}
          />
        </View>

        <View style={styles.info}>
          <View style={styles.nameRow}>
            <Text style={styles.name} numberOfLines={1}>
              {node.name}
            </Text>
            <View style={styles.countPill}>
              <Text style={styles.countText}>{node.object_count}</Text>
            </View>
          </View>
          <Text style={styles.typeText} numberOfLines={1}>
            {node.location_type.toUpperCase()}
            {node.description ? ` · ${node.description}` : ''}
          </Text>
        </View>

        {selectable ? (
          <Ionicons
            name={isSelected ? 'checkmark-circle' : 'ellipse-outline'}
            size={22}
            color={isSelected ? COLORS.primary : COLORS.borderStrong}
          />
        ) : (
          <View style={styles.actions}>
            {onCompare && node.object_count > 0 && (
              <TouchableOpacity
                onPress={() => onCompare(node)}
                style={styles.actionBtn}
                accessibilityLabel="Compare shelf scan"
              >
                <Ionicons name="git-compare-outline" size={16} color={COLORS.accent} />
              </TouchableOpacity>
            )}
            {canEdit && onAddChild && (
              <TouchableOpacity
                onPress={() => onAddChild(node)}
                style={styles.actionBtn}
                accessibilityLabel="Add child location"
              >
                <Ionicons name="add-circle-outline" size={17} color={COLORS.primary} />
              </TouchableOpacity>
            )}
            {canEdit && onEdit && (
              <TouchableOpacity
                onPress={() => onEdit(node)}
                style={styles.actionBtn}
                accessibilityLabel="Edit location"
              >
                <Ionicons name="create-outline" size={16} color={COLORS.textSecondary} />
              </TouchableOpacity>
            )}
            {canEdit && onDelete && node.parent_id !== null && (
              <TouchableOpacity
                onPress={() => onDelete(node)}
                style={styles.actionBtn}
                accessibilityLabel="Delete location"
              >
                <Ionicons name="trash-outline" size={16} color={COLORS.danger} />
              </TouchableOpacity>
            )}
          </View>
        )}
      </TouchableOpacity>

      {hasChildren &&
        expanded &&
        node.children!.map((child) => (
          <LocationTreeNode
            key={child.id}
            node={child}
            depth={depth + 1}
            selectedId={selectedId}
            selectable={selectable}
            canEdit={canEdit}
            onSelect={onSelect}
            onAddChild={onAddChild}
            onEdit={onEdit}
            onDelete={onDelete}
            onCompare={onCompare}
          />
        ))}
    </View>
  );
};

const styles = StyleSheet.create({
  row: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: COLORS.surface,
    borderRadius: RADIUS.md,
    paddingVertical: 10,
    paddingHorizontal: SPACING.sm,
    marginBottom: 8,
    borderWidth: 1,
    borderColor: COLORS.border,
    gap: SPACING.sm,
  },
  selectedRow: {
    borderColor: COLORS.primary,
    backgroundColor: COLORS.primaryLight,
  },
  expandBtn: {
    width: 22,
    alignItems: 'center',
    justifyContent: 'center',
  },
  leafDot: {
    width: 6,
    height: 6,
    borderRadius: 3,
    backgroundColor: COLORS.borderStrong,
  },
  iconBox: {
    width: 34,
    height: 34,
    borderRadius: RADIUS.sm,
    backgroundColor: COLORS.primaryLight,
    alignItems: 'center',
    justifyContent: 'center',
  },
  selectedIconBox: {
    backgroundColor: COLORS.primary,
  },
  info: {
    flex: 1,
  },
  nameRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
  },
  name: {
    ...TYPOGRAPHY.bodySemibold,
    color: COLORS.textPrimary,
    flexShrink: 1,
  },
  countPill: {
    backgroundColor: COLORS.surfaceSubtle,
    paddingHorizontal: 6,
    paddingVertical: 1,
    borderRadius: RADIUS.full,
  },
  countText: {
    fontSize: 11,
    fontWeight: '700',
    color: COLORS.textSecondary,
  },
  typeText: {
    fontSize: 11,
    color: COLORS.textMuted,
    marginTop: 1,
  },
  actions: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 2,
  },
  actionBtn: {
    padding: 5,
  },
});
