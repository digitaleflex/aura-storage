import { useState } from "react";
import { Dialog } from "../../components/Dialog";
import type { PartnerSite } from "../../lib/api";

/** Edit the trust metadata of a partner site. The key and the space are fixed. */
export function EditPartnerDialog({
  site,
  pending,
  onClose,
  onSubmit,
}: {
  site: PartnerSite;
  pending: boolean;
  onClose: () => void;
  onSubmit: (patch: {
    name: string;
    site_url: string;
    default_ttl_seconds: number | null;
    notes: string;
  }) => void;
}) {
  const [name, setName] = useState(site.name);
  const [siteUrl, setSiteUrl] = useState(site.site_url);
  const [ttl, setTtl] = useState(
    site.default_ttl_seconds === null ? "" : String(site.default_ttl_seconds),
  );
  const [notes, setNotes] = useState(site.notes);
  const trimmedName = name.trim();
  const trimmedUrl = siteUrl.trim();
  const parsedTtl = Number.parseInt(ttl, 10);
  const ttlInvalid = ttl.trim() !== "" && (!Number.isFinite(parsedTtl) || parsedTtl < 60);
  const invalid =
    trimmedName.length === 0 || trimmedName.length > 63 || trimmedUrl.length < 8;
  return (
    <Dialog open title={`Modifier ${site.name}`} onClose={onClose}>
      <form
        className="form"
        onSubmit={(e) => {
          e.preventDefault();
          if (invalid || ttlInvalid) return;
          onSubmit({
            name: trimmedName,
            site_url: trimmedUrl,
            default_ttl_seconds: ttl.trim() === "" ? null : parsedTtl,
            notes: notes.trim(),
          });
        }}
      >
        <label className="field">
          <span>Nom du site</span>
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
          <span>Origine (https)</span>
          <input
            type="url"
            value={siteUrl}
            required
            onChange={(e) => setSiteUrl(e.target.value)}
          />
        </label>
        <label className="field">
          <span>TTL média conseillé (secondes, vide = aucun)</span>
          <input
            type="number"
            min="60"
            max="604800"
            value={ttl}
            onChange={(e) => setTtl(e.target.value)}
            aria-invalid={ttlInvalid ? "true" : undefined}
          />
        </label>
        <label className="field">
          <span>Notes</span>
          <textarea
            rows={3}
            value={notes}
            maxLength={2000}
            onChange={(e) => setNotes(e.target.value)}
          />
        </label>
        <p className="muted">
          Espace et clé non modifiables : pour changer d'espace, créez une
          nouvelle intégration et révoquez l'ancienne.
        </p>
        <div className="dialog-actions">
          <button type="button" className="btn" onClick={onClose}>
            Annuler
          </button>
          <button
            type="submit"
            className="btn btn-primary"
            disabled={invalid || ttlInvalid || pending}
          >
            {pending ? "Enregistrement…" : "Enregistrer"}
          </button>
        </div>
      </form>
    </Dialog>
  );
}
