import { act, renderHook, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { ApiError } from './client';
import { useApiResource } from './hooks';

function deferred<T>() {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((res) => {
    resolve = res;
  });
  return { promise, resolve };
}

describe('useApiResource', () => {
  it('reports loading until the first response arrives', async () => {
    const pending = deferred<string>();
    const { result } = renderHook(() => useApiResource(() => pending.promise, []));

    expect(result.current.loading).toBe(true);
    expect(result.current.data).toBeNull();
    expect(result.current.error).toBeNull();

    await act(async () => pending.resolve('loaded'));

    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(result.current.data).toBe('loaded');
  });

  it('keeps the previous data visible while a dependency change refetches', async () => {
    const second = deferred<string>();
    const load = vi.fn((id: number) => (id === 1 ? Promise.resolve('first') : second.promise));
    const { result, rerender } = renderHook(
      ({ id }) => useApiResource(() => load(id), [id]),
      { initialProps: { id: 1 } },
    );

    await waitFor(() => expect(result.current.data).toBe('first'));

    rerender({ id: 2 });
    expect(result.current.loading).toBe(true);
    expect(result.current.data).toBe('first');

    await act(async () => second.resolve('second'));
    await waitFor(() => expect(result.current.data).toBe('second'));
    expect(result.current.loading).toBe(false);
  });

  it('surfaces request errors and clears data', async () => {
    const { result } = renderHook(() =>
      useApiResource(() => Promise.reject(new ApiError('backend degraded', 503)), []),
    );

    await waitFor(() => expect(result.current.error?.status).toBe(503));
    expect(result.current.error?.message).toBe('backend degraded');
    expect(result.current.data).toBeNull();
    expect(result.current.loading).toBe(false);
  });

  it('wraps non-API failures as network errors', async () => {
    const { result } = renderHook(() =>
      useApiResource(() => Promise.reject(new Error('boom')), []),
    );

    await waitFor(() => expect(result.current.error).not.toBeNull());
    expect(result.current.error).toMatchObject({ status: 0, message: 'boom' });
  });

  it('does not load while disabled, and reloads when re-enabled', async () => {
    let shouldFail = true;
    const load = vi.fn(() =>
      shouldFail ? Promise.reject(new ApiError('offline', 503)) : Promise.resolve('recovered'),
    );
    const { result, rerender } = renderHook(
      ({ enabled }) => useApiResource(load, [], { enabled }),
      { initialProps: { enabled: true } },
    );

    await waitFor(() => expect(result.current.error?.status).toBe(503));

    rerender({ enabled: false });
    expect(result.current.loading).toBe(false);
    expect(load).toHaveBeenCalledTimes(1);

    shouldFail = false;
    rerender({ enabled: true });
    await waitFor(() => expect(result.current.data).toBe('recovered'));
    expect(result.current.error).toBeNull();
    expect(load).toHaveBeenCalledTimes(2);
  });

  it('retries the request through reload', async () => {
    const load = vi
      .fn<() => Promise<string>>()
      .mockRejectedValueOnce(new ApiError('temporary', 500))
      .mockResolvedValueOnce('ok');
    const { result } = renderHook(() => useApiResource(load, []));

    await waitFor(() => expect(result.current.error?.status).toBe(500));

    act(() => result.current.reload());

    await waitFor(() => expect(result.current.data).toBe('ok'));
    expect(result.current.error).toBeNull();
    expect(load).toHaveBeenCalledTimes(2);
  });
});
