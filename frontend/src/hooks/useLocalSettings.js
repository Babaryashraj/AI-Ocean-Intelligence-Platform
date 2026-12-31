import { useCallback, useEffect, useState } from 'react';

const STORAGE_KEY = 'ocean_intel_ui_settings_v1';

const DEFAULT_SETTINGS = {
  basemapId: 'carto-dark',
  defaultBasinId: 'indian-ocean',
  showGraticule: true,
  coordinateFormat: 'decimal', // 'decimal' | 'dms'
  speedUnit: 'knots', // 'knots' | 'kmh' | 'ms'
  tempUnit: 'celsius', // 'celsius' | 'kelvin'
  compactSidebar: false,
  healthProbePath: '/api/health',
};

function readStoredSettings() {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return DEFAULT_SETTINGS;
    const parsed = JSON.parse(raw);
    return { ...DEFAULT_SETTINGS, ...parsed };
  } catch {
    return DEFAULT_SETTINGS;
  }
}

export function useLocalSettings() {
  const [settings, setSettings] = useState(readStoredSettings);

  useEffect(() => {
    try {
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify(settings));
    } catch {
      // Ignore storage quota or private-mode restrictions
    }
  }, [settings]);

  const updateSetting = useCallback((key, value) => {
    setSettings((prev) => ({ ...prev, [key]: value }));
  }, []);

  const resetSettings = useCallback(() => {
    setSettings(DEFAULT_SETTINGS);
  }, []);

  return { settings, updateSetting, resetSettings, defaults: DEFAULT_SETTINGS };
}
