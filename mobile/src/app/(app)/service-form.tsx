import { Ionicons } from '@expo/vector-icons';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useLocalSearchParams, useRouter } from 'expo-router';
import React, { useEffect, useState } from 'react';
import { Alert, KeyboardAvoidingView, Platform, StyleSheet, Text, View } from 'react-native';

import {
  Button,
  Card,
  EmptyState,
  ErrorState,
  Header,
  LoadingView,
  Reveal,
  Screen,
  TextField,
} from '../../components/ui';
import { useBusinessRole } from '../../hooks/useBusinessRole';
import { api } from '../../lib/api';
import { colors, radius, spacing, type } from '../../lib/theme';
import { useAuth } from '../../providers/AuthProvider';
import { useToast } from '../../providers/ToastProvider';

function numberOrZero(value: string) {
  const parsed = Number(value.replace(',', '.'));
  return Number.isFinite(parsed) ? parsed : 0;
}

export default function ServiceFormScreen() {
  const router = useRouter();
  const toast = useToast();
  const queryClient = useQueryClient();
  const { id } = useLocalSearchParams<{ id?: string }>();
  const { business, hasServices } = useAuth();
  const { canManage } = useBusinessRole();
  const editing = Boolean(id);
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [unitPrice, setUnitPrice] = useState('');
  const [ready, setReady] = useState(!id);

  const service = useQuery({
    queryKey: ['service', business?.id, id],
    queryFn: () => api.services.get(business!.id, id!),
    enabled: Boolean(business && id),
  });

  useEffect(() => {
    if (!service.data || ready) return;
    setName(service.data.name);
    setDescription(service.data.description ?? '');
    setUnitPrice(String(service.data.unit_price ?? 0));
    setReady(true);
  }, [service.data, ready]);

  const invalidate = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ['services', business?.id] }),
      queryClient.invalidateQueries({ queryKey: ['overview'] }),
    ]);
  };

  const save = useMutation({
    mutationFn: async () => {
      if (!business) throw new Error('Choose a business first.');
      const payload = {
        name: name.trim(),
        description: description.trim() || null,
        unit_price: numberOrZero(unitPrice),
      };
      if (id) return api.services.update(business.id, id, payload);
      return api.services.create(business.id, payload);
    },
    onSuccess: async () => {
      await invalidate();
      toast.show(editing ? 'Service updated' : 'Service added');
      router.back();
    },
    onError: (error: Error) => toast.show(error.message, 'error'),
  });

  const archive = useMutation({
    mutationFn: () => api.services.deactivate(business!.id, id!),
    onSuccess: async () => {
      await invalidate();
      toast.show('Service archived');
      router.back();
    },
    onError: (error: Error) => toast.show(error.message, 'error'),
  });

  const confirmArchive = () => {
    Alert.alert(
      'Archive service?',
      'It will disappear from the selling screen but its history stays intact.',
      [
        { text: 'Cancel', style: 'cancel' },
        { text: 'Archive', style: 'destructive', onPress: () => archive.mutate() },
      ],
    );
  };

  const submit = () => {
    if (!name.trim()) {
      toast.show('Give the service a name.', 'error');
      return;
    }
    if (numberOrZero(unitPrice) < 0) {
      toast.show('Price cannot be negative.', 'error');
      return;
    }
    save.mutate();
  };

  if (!business) {
    return (
      <Screen>
        <Header title={editing ? 'Edit service' : 'New service'} />
        <EmptyState icon="storefront-outline" title="Create a business first" />
      </Screen>
    );
  }

  if (!canManage) {
    return (
      <Screen>
        <Header title={editing ? 'Edit service' : 'New service'} />
        <EmptyState
          icon="lock-closed-outline"
          title="Owner or admin only"
          body="Ask an owner or admin to manage services."
        />
      </Screen>
    );
  }

  if (!hasServices) {
    return (
      <Screen>
        <Header title={editing ? 'Edit service' : 'New service'} />
        <EmptyState
          icon="cube-outline"
          title="Services are off"
          body="Change this business type to Service or Both in settings to manage services."
        />
      </Screen>
    );
  }

  if (editing && service.isLoading && !ready) {
    return (
      <Screen>
        <Header title="Edit service" />
        <LoadingView />
      </Screen>
    );
  }

  if (editing && service.isError) {
    return (
      <Screen>
        <Header title="Edit service" />
        <ErrorState message={service.error.message} onRetry={() => service.refetch()} />
      </Screen>
    );
  }

  return (
    <KeyboardAvoidingView
      style={styles.flex}
      behavior={Platform.OS === 'ios' ? 'padding' : undefined}
    >
      <Screen>
        <Header
          title={editing ? 'Edit service' : 'New service'}
          subtitle={editing ? name || 'Update the details' : 'Add something you do.'}
        />

        <Reveal>
          <Card style={styles.preview}>
            <View style={styles.previewIcon}>
              <Ionicons name="sparkles-outline" size={26} color={colors.primary} />
            </View>
            <View style={styles.flex}>
              <Text style={styles.previewName} numberOfLines={1}>
                {name.trim() || 'Service name'}
              </Text>
              <Text style={styles.previewMeta}>
                No stock · LSL {numberOrZero(unitPrice).toFixed(2)}
              </Text>
            </View>
          </Card>
        </Reveal>

        <View style={styles.form}>
          <TextField
            label="Service name"
            placeholder="e.g. Haircut"
            value={name}
            onChangeText={setName}
            icon="sparkles-outline"
            autoCapitalize="sentences"
          />
          <TextField
            label="Description"
            placeholder="Optional details about this service"
            value={description}
            onChangeText={setDescription}
            icon="document-text-outline"
            multiline
          />
          <TextField
            label="Price (LSL)"
            placeholder="0.00"
            value={unitPrice}
            onChangeText={setUnitPrice}
            icon="cash-outline"
            keyboardType="decimal-pad"
          />
          <Card style={styles.note}>
            <Ionicons name="information-circle-outline" size={18} color={colors.primary} />
            <Text style={styles.noteText}>
              Services are sold without stock movements or cost of goods.
            </Text>
          </Card>

          <Button
            title={editing ? 'Save changes' : 'Add service'}
            icon={editing ? 'checkmark-circle-outline' : 'add-circle-outline'}
            onPress={submit}
            loading={save.isPending}
            disabled={save.isPending}
          />

          {editing ? (
            <Button
              title="Archive service"
              variant="danger"
              icon="archive-outline"
              onPress={confirmArchive}
              loading={archive.isPending}
              disabled={archive.isPending}
            />
          ) : null}
        </View>
      </Screen>
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1 },
  preview: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    backgroundColor: colors.surfaceAlt,
  },
  previewIcon: {
    width: 52,
    height: 52,
    borderRadius: radius.lg,
    backgroundColor: colors.primarySoft,
    alignItems: 'center',
    justifyContent: 'center',
  },
  previewName: {
    ...type.bodyStrong,
    color: colors.ink,
    fontSize: 16,
  },
  previewMeta: {
    ...type.small,
    color: colors.inkMuted,
    fontSize: 12,
    marginTop: 2,
  },
  form: {
    gap: spacing.lg,
    marginTop: spacing.xl,
  },
  note: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: spacing.sm,
    backgroundColor: colors.primaryMist,
  },
  noteText: {
    ...type.small,
    color: colors.inkSoft,
    flex: 1,
    fontSize: 12,
    lineHeight: 18,
  },
});
