import React from 'react';
import { Button, Dialog, Input } from '../../../components';
import {
  fetchPreferences,
  savePreferences,
  type ListenerPreferences,
} from '../../../services/recommendations';

export interface PreferencesDialogProps {
  open: boolean;
  onClose: () => void;
  onSaved?: () => void;
}

const EMPTY: ListenerPreferences = {
  preferred_languages: [],
  preferred_category_slugs: [],
  preferred_authors: [],
  preferred_narrators: [],
  min_duration_ms: null,
  max_duration_ms: null,
  prefer_completed: false,
};

function splitList(value: string): string[] {
  return value
    .split(',')
    .map((part) => part.trim())
    .filter(Boolean);
}

function minutesToMs(value: string): number | null {
  const minutes = Number(value);
  return value.trim() && Number.isFinite(minutes) && minutes >= 0
    ? Math.round(minutes * 60000)
    : null;
}

function msToMinutes(value: number | null): string {
  return value == null ? '' : String(Math.round(value / 60000));
}

export const PreferencesDialog: React.FC<PreferencesDialogProps> = ({
  open,
  onClose,
  onSaved,
}) => {
  const [prefs, setPrefs] = React.useState<ListenerPreferences>(EMPTY);
  const [loading, setLoading] = React.useState(false);
  const [saving, setSaving] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  React.useEffect(() => {
    if (!open) return;
    let active = true;
    setLoading(true);
    setError(null);
    fetchPreferences()
      .then((loaded) => {
        if (active) setPrefs(loaded);
      })
      .catch(() => {
        if (active) setError('Impossible de charger vos préférences pour le moment.');
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [open]);

  const update = (patch: Partial<ListenerPreferences>) =>
    setPrefs((previous) => ({ ...previous, ...patch }));

  const save = async () => {
    setSaving(true);
    setError(null);
    try {
      await savePreferences(prefs);
      onSaved?.();
      onClose();
    } catch {
      setError('Vos préférences n’ont pas pu être enregistrées. Réessayez.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <Dialog
      open={open}
      onClose={onClose}
      title="Mes préférences de découverte"
      footer={
        <>
          <Button variant="ghost" onClick={onClose} disabled={saving}>
            Annuler
          </Button>
          <Button variant="primary" onClick={save} disabled={loading || saving}>
            {saving ? 'Enregistrement…' : 'Enregistrer'}
          </Button>
        </>
      }
    >
      <p>
        Ces champs orientent les suggestions. Tout est facultatif et modifiable à
        tout moment.
      </p>
      <Input
        label="Langues (codes séparés par des virgules)"
        value={prefs.preferred_languages.join(', ')}
        onChange={(event) => update({ preferred_languages: splitList(event.target.value) })}
        placeholder="fr, en"
      />
      <Input
        label="Catégories"
        value={prefs.preferred_category_slugs.join(', ')}
        onChange={(event) => update({ preferred_category_slugs: splitList(event.target.value) })}
        placeholder="histoire, finance"
      />
      <Input
        label="Auteurs"
        value={prefs.preferred_authors.join(', ')}
        onChange={(event) => update({ preferred_authors: splitList(event.target.value) })}
      />
      <Input
        label="Narrateurs"
        value={prefs.preferred_narrators.join(', ')}
        onChange={(event) => update({ preferred_narrators: splitList(event.target.value) })}
      />
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 'var(--aura-space-3)' }}>
        <Input
          label="Durée minimale (min)"
          type="number"
          min={0}
          value={msToMinutes(prefs.min_duration_ms)}
          onChange={(event) => update({ min_duration_ms: minutesToMs(event.target.value) })}
        />
        <Input
          label="Durée maximale (min)"
          type="number"
          min={0}
          value={msToMinutes(prefs.max_duration_ms)}
          onChange={(event) => update({ max_duration_ms: minutesToMs(event.target.value) })}
        />
      </div>
      <label style={{ display: 'flex', gap: 'var(--aura-space-2)', alignItems: 'center' }}>
        <input
          type="checkbox"
          checked={prefs.prefer_completed}
          onChange={(event) => update({ prefer_completed: event.target.checked })}
        />
        Inclure des livres déjà terminés
      </label>
      {error && <p role="alert" style={{ color: 'var(--aura-danger, #b42318)' }}>{error}</p>}
    </Dialog>
  );
};

export default PreferencesDialog;
