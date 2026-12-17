import { useState } from "react";
import { Dialog } from "../../components/Dialog";
import type { SpaceItem } from "../../lib/api";

/** Rename / re-environment a space. The owning application is read-only. */
export function EditSpaceDialog({
  space,
  applicationName,
  pending,
  onClose,
  onSubmit,
}: {
  space: SpaceItem;
  applicationName: string;
  pending: boolean;
  onClose: () => void;
  onSubmit: (patch: { name: string; environment: string }) => void;
}) {
  const [name, setName] = useState(space.name);
  const [environment, setEnvironment] = useState(space.environment);
  const trimmedName = name.trim();
  const trimmedEnv = environment.trim();
  const invalid =
    trimmedName.length === 0 ||
    trimmedName.length > 63 ||
    trimmedEnv.length === 0 ||
    trimmedEnv.length > 32;
  return (
    <Dialog open title="Modifier l'espace" onClose={onClose}>
      <form
        className="form"
        onSubmit={(e) => {
          e.preventDefault();
          if (!invalid) onSubmit({ name: trimmedName, environment: trimmedEnv });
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
        <label className="field">
          <span>Environnement</span>
          <input
            type="text"
            value={environment}
            maxLength={32}
            required
            onChange={(e) => setEnvironment(e.target.value)}
          />
        </label>
        <p className="muted">
          Application : <strong>{applicationName}</strong> - l'association à une
          application n'est pas modifiable. Identifiant stable :{" "}
          <code>{space.id}</code>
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
