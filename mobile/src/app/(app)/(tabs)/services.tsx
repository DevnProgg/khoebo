import { Ionicons } from '@expo/vector-icons';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useRouter } from 'expo-router';
import React, { useMemo, useState } from 'react';
import { ActivityIndicator, Alert, StyleSheet, Text, View } from 'react-native';

import {
  ActionSheet,
  Badge,
  EmptyState,
  ErrorState,
  IconButton,
  ScalePressable,
  Screen,
  SectionHeader,
  TextField,
} from '../../../components/ui';
import { useBusinessRole } from '../../../hooks/useBusinessRole';
import { api } from '../../../lib/api';
import { formatMoney, toNumber } from '../../../lib/format';
import { CURRENCY_CODE, colors, radius, spacing, type } from '../../../lib/theme';
import type { Service } from '../../../lib/types';
import { useAuth } from '../../../providers/AuthProvider';
import { useToast } from '../../../providers/ToastProvider';
import { useLanguage } from '../../../providers/LanguageProvider';

export default function ServicesScreen() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const toast = useToast();
  const { business, hasServices } = useAuth();
  const { t } = useLanguage();
  const { canManage } = useBusinessRole();
  const [search, setSearch] = useState('');
  const [selected, setSelected] = useState<Service | null>(null);

  const services = useQuery({
    queryKey: ['services', business?.id],
    queryFn: () => api.services.list(business!.id),
    enabled: Boolean(business) && hasServices,
  });

  const currency = CURRENCY_CODE;
  const all = useMemo(() => services.data ?? [], [services.data]);
  const filtered = useMemo(() => {
    const term = search.trim().toLowerCase();
    return all.filter((service) => !term || service.name.toLowerCase().includes(term));
  }, [all, search]);

  const averagePrice = all.length
    ? all.reduce((sum, service) => sum + toNumber(service.unit_price), 0) / all.length
    : 0;

  const invalidate = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ['services', business?.id] }),
      queryClient.invalidateQueries({ queryKey: ['overview'] }),
    ]);
  };

  const deactivate = useMutation({
    mutationFn: (service: Service) => api.services.deactivate(business!.id, service.id),
    onSuccess: async () => {
      await invalidate();
      toast.show('Service archived');
    },
    onError: (error: Error) => toast.show(error.message, 'error'),
  });

  const confirmDeactivate = (service: Service) => {
    Alert.alert(
      'Archive service?',
      `${service.name} will no longer be available to sell. Past sales are kept.`,
      [
        { text: 'Cancel', style: 'cancel' },
        {
          text: 'Archive',
          style: 'destructive',
          onPress: () => deactivate.mutate(service),
        },
      ],
    );
  };

  if (!business) {
    return (
      <Screen bottomTab>
        <EmptyState
          icon="storefront-outline"
          title={t('createBusinessFirst')}
          body="Create a business to start offering services."
          actionLabel={t('createBusiness')}
          onAction={() => router.push('/(app)/business-form?mode=create')}
        />
      </Screen>
    );
  }

  if (!hasServices) {
    return (
      <Screen bottomTab>
        <EmptyState
          icon="cube-outline"
          title="No services for this business"
          body="This business sells stocked products only. Change the business type in settings to add services."
        />
      </Screen>
    );
  }

  return (
    <Screen bottomTab refreshing={services.isRefetching} onRefresh={() => services.refetch()}>
      <View style={styles.header}>
        <View style={styles.flex}>
          <Text style={styles.title}>{t('services')}</Text>
          <Text style={styles.subtitle}>Services you offer, with no stock to track.</Text>
        </View>
        {canManage ? (
          <IconButton
            icon="add"
            tone="primary"
            onPress={() => router.push('/(app)/service-form' as never)}
            accessibilityLabel="Add service"
          />
        ) : null}
      </View>

      <View style={styles.summary}>
        <View style={styles.summaryItem}>
          <Text style={styles.summaryLabel}>{t('services')}</Text>
          <Text style={styles.summaryValue}>{all.length}</Text>
        </View>
        <View style={styles.summaryDivider} />
        <View style={styles.summaryItem}>
          <Text style={styles.summaryLabel}>Average price</Text>
          <Text style={styles.summaryValue}>{formatMoney(averagePrice, currency, true)}</Text>
        </View>
      </View>

      <View style={styles.searchRow}>
        <TextField
          icon="search-outline"
          placeholder="Search services"
          value={search}
          onChangeText={setSearch}
          autoCapitalize="none"
          containerStyle={styles.flex}
        />
      </View>

      <SectionHeader title="All services" />

      {services.isLoading ? (
        <View style={styles.loading}>
          <ActivityIndicator color={colors.primary} />
        </View>
      ) : services.isError ? (
        <ErrorState message={services.error.message} onRetry={() => services.refetch()} />
      ) : filtered.length ? (
        <View style={styles.list}>
          {filtered.map((service) => (
            <ScalePressable
              key={service.id}
              onPress={() => setSelected(service)}
              style={styles.row}
              haptic={false}
            >
              <View style={styles.rowIcon}>
                <Ionicons name="sparkles-outline" size={20} color={colors.primary} />
              </View>
              <View style={styles.rowBody}>
                <View style={styles.rowTop}>
                  <Text style={styles.rowName} numberOfLines={1}>
                    {service.name}
                  </Text>
                  <Text style={styles.rowPrice}>{formatMoney(service.unit_price, currency)}</Text>
                </View>
                <View style={styles.rowMeta}>
                  <Text style={styles.rowDescription} numberOfLines={1}>
                    {service.description || 'No description'}
                  </Text>
                  <Badge label="No stock" tone="neutral" />
                </View>
              </View>
              <Ionicons name="ellipsis-vertical" size={17} color={colors.inkMuted} />
            </ScalePressable>
          ))}
        </View>
      ) : (
        <EmptyState
          icon="sparkles-outline"
          title={search ? 'No services found' : 'No services yet'}
          body={
            search
              ? 'Try a different name.'
              : 'Add your first service to start selling your work.'
          }
          actionLabel={!search && canManage ? 'Add service' : undefined}
          onAction={!search && canManage ? () => router.push('/(app)/service-form' as never) : undefined}
        />
      )}

      <ActionSheet
        visible={Boolean(selected)}
        title={selected?.name}
        onClose={() => setSelected(null)}
        actions={[
          ...(canManage
            ? ([
                {
                  label: 'Edit service',
                  icon: 'create-outline',
                  onPress: () =>
                    selected && router.push(`/(app)/service-form?id=${selected.id}` as never),
                },
                {
                  label: 'Archive service',
                  icon: 'archive-outline',
                  destructive: true,
                  onPress: () => selected && confirmDeactivate(selected),
                },
              ] as const)
            : []),
        ]}
      />
    </Screen>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1 },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    marginTop: spacing.sm,
  },
  title: {
    ...type.title,
    color: colors.ink,
  },
  subtitle: {
    ...type.small,
    color: colors.inkSoft,
    marginTop: 2,
  },
  summary: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: colors.primaryMist,
    borderRadius: radius.xl,
    borderWidth: 1,
    borderColor: colors.line,
    paddingVertical: spacing.lg,
    marginTop: spacing.xl,
  },
  summaryItem: {
    flex: 1,
    alignItems: 'center',
    gap: 3,
  },
  summaryLabel: {
    ...type.tiny,
    color: colors.inkMuted,
    letterSpacing: 0,
  },
  summaryValue: {
    ...type.bodyStrong,
    color: colors.ink,
    fontSize: 17,
  },
  summaryDivider: {
    width: StyleSheet.hairlineWidth,
    height: 28,
    backgroundColor: colors.lineStrong,
  },
  searchRow: {
    flexDirection: 'row',
    marginTop: spacing.lg,
  },
  loading: {
    paddingVertical: spacing.xxl,
    alignItems: 'center',
  },
  list: {
    gap: spacing.md,
  },
  row: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    backgroundColor: colors.white,
    borderRadius: radius.lg,
    borderWidth: 1,
    borderColor: colors.line,
    padding: spacing.md,
  },
  rowIcon: {
    width: 42,
    height: 42,
    borderRadius: 13,
    backgroundColor: colors.primarySoft,
    alignItems: 'center',
    justifyContent: 'center',
  },
  rowBody: {
    flex: 1,
    gap: 5,
  },
  rowTop: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    gap: spacing.sm,
  },
  rowName: {
    ...type.bodyStrong,
    color: colors.ink,
    fontSize: 14,
    flex: 1,
  },
  rowPrice: {
    ...type.small,
    color: colors.ink,
    fontWeight: '700',
  },
  rowMeta: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: spacing.sm,
  },
  rowDescription: {
    ...type.tiny,
    color: colors.inkMuted,
    letterSpacing: 0,
    fontWeight: '500',
    flex: 1,
  },
});
