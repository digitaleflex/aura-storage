import { useState } from "react";
import { Dialog } from "../../components/Dialog";
import type { ApplicationItem } from "../../lib/api";

/** Rename an application. The stable id is never editable. */
export function EditApplicationDialog({
  application,
  pending,
  onClose,
  onSubmit,
}: {
  application: ApplicationItem;
  pending: boolean;
  onClose: () => void;
  onSubmit: (name: string) => void;
}) {
  const [name, setName] = useState(application.name);
  const trimmed = name.trim();
  const invalid = trimmed.length === 0 || trimmed.length > 63;
  return (
    <Dialog open title="Modifier l'application" onClose={onClose}>
      <form
        className="form"
        onSubmit={(e) => {
          e.preventDefault();
          if (!invalid) onSubmit(trimmed);
        }}
      >
        <label className="field">
          <span>Nom</span>
          <input
            type="text"
            value={name}
            maxLength={63}
            required
            autoFocus
            onChange={(e) => setName(e.target.value)}
          />
        </label>
        <p className="muted">
          Identifiant stable : <code>{application.id}</code>
        </p>
        <div className="dialog-actions">
          <button type="button" className="btn" onClick={onClose}>
            Annuler
          </button>
          <button
            type="submit"
            className="btn btn-primary"
            disabled={invalid || pending}
          >
            {pending ? "Enregistrement…" : "Enregistrer"}
          </button>
        </div>
      </form>
    </Dialog>
  );
}
