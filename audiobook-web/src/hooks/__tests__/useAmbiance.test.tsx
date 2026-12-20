import { renderHook, act } from '@testing-library/react';
import { describe, it, expect, beforeEach } from 'vitest';
import { useAmbiance } from '../useAmbiance';

describe('useAmbiance', () => {
  beforeEach(() => {
    localStorage.clear();
    document.documentElement.removeAttribute('data-aura-ambiance');
    document.documentElement.removeAttribute('data-theme');
  });

  it('defaults to discover ambiance', () => {
    const { result } = renderHook(() => useAmbiance());
    expect(result.current.ambiance).toBe('discover');
  });

  it('sets ambiance and persists to localStorage', () => {
    const { result } = renderHook(() => useAmbiance());
    act(() => result.current.setAmbiance('learn'));
    expect(result.current.ambiance).toBe('learn');
    expect(localStorage.getItem('aura-ambiance')).toBe('learn');
  });

  it('restores ambiance from localStorage', () => {
    localStorage.setItem('aura-ambiance', 'night');
    const { result } = renderHook(() => useAmbiance());
    expect(result.current.ambiance).toBe('night');
  });

  it('sets theme and persists', () => {
    const { result } = renderHook(() => useAmbiance());
    act(() => result.current.setTheme('dark'));
    expect(result.current.theme).toBe('dark');
    expect(localStorage.getItem('aura-theme')).toBe('dark');
  });
});