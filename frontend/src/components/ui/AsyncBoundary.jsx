import { Database, Link2Off } from 'lucide-react';
import { EmptyState } from './EmptyState.jsx';
import { ErrorState } from './ErrorState.jsx';
import { LoadingState } from './LoadingState.jsx';
import { SuccessState } from './SuccessState.jsx';

/**
 * Reusable boundary for rendering standardized API lifecycle states
 * from `useAsyncState` without assuming unverified backend schemas.
 */
export function AsyncBoundary({
  state,
  onRetry,
  loadingTitle,
  loadingDescription,
  pendingTitle = 'Endpoint pending configuration',
  emptyTitle = 'No records returned',
  emptyDescription = 'The configured endpoint responded with an empty payload.',
  errorTitle = 'Unable to retrieve data',
  successTitle = 'Response received',
  successDescription,
  compact = false,
  children,
}) {
  if (!state) return null;

  if (state.isLoading) {
    return (
      <LoadingState
        title={loadingTitle}
        description={loadingDescription}
        compact={compact}
      />
    );
  }

  if (state.isPendingConfig) {
    return (
      <EmptyState
        icon={Link2Off}
        title={pendingTitle}
        description={state.error?.message}
        compact={compact}
      />
    );
  }

  if (state.isError) {
    return (
      <ErrorState
        title={errorTitle}
        message={state.error?.message}
        code={state.error?.code}
        status={state.error?.status}
        onRetry={onRetry}
        compact={compact}
      />
    );
  }

  if (state.isEmpty) {
    return (
      <EmptyState
        icon={Database}
        title={emptyTitle}
        description={emptyDescription}
        compact={compact}
      />
    );
  }

  if (state.isSuccess) {
    if (typeof children === 'function') {
      return children(state.data, state.meta);
    }

    const metaLabel = state.meta
      ? `${state.meta.kind} · ${state.meta.itemCount} item${state.meta.itemCount === 1 ? '' : 's'}`
      : null;

    return (
      <SuccessState
        title={successTitle}
        description={successDescription}
        metaLabel={metaLabel}
        compact={compact}
      />
    );
  }

  return (
    <EmptyState
      icon={Database}
      title={emptyTitle}
      description={emptyDescription}
      compact={compact}
    />
  );
}
