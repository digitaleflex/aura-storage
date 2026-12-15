import { useState } from "react";
import { Dialog } from "../../components/Dialog";
import type { SpaceItem, SpaceQuota } from "../../lib/api";
import { bytesToGib, formatBytes, gibToBytes } from "./adminDisplay";

/** Monthly storage/egress ceilings for one space. Empty means "no quota". */
export function SpaceQuotasDialog({
  space,
  quota,
  storedBytes,
  egressBytes,
  pending,
  onClose,
  onSubmit,
}: {
  space: SpaceItem;
  quota: SpaceQuota;
  storedBytes: number;
  egressBytes: number;
  pending: boolean;
  onClose: () => void;
  onSubmit: (input: {
    storage_bytes: number | null;
    egress_bytes_monthly: number | null;
  }) => void;
}) {
  const [storage, setStorage] = useState(bytesToGib(quota.storage_bytes));
  const [egress, setEgress] = useState(bytesToGib(quota.egress_bytes_monthly));
  const invalid =
    (storage.trim() !== "" && gibToBytes(storage) === null) ||
    (egress.trim() !== "" && gibToBytes(egress) === null);
  return (
    <Dialog open title={`Quotas — ${space.name}`} onClose={onClose}>
      <form
        className="form"
        onSubmit={(e) => {
          e.preventDefault();
          if (invalid) return;
          onSubmit({
            storage_bytes: gibToBytes(storage),
            egress_bytes_monthly: gibToBytes(egress),
          });
        }}
      >
        <p className="muted">
          Usage actuel : {formatBytes(storedBytes)} stockés et{" "}
          {formatBytes(egressBytes)} de trafic estimé ce mois. Le stockage est
          refusé au-delà de son quota ; le trafic est estimé à partir des
          intentions émises.
        </p>
        <label className="field">
          <span>Quota de stockage (Go, vide = aucun)</span>
          <input
            type="number"
            min="0"
            step="1"
            value={storage}
            onChange={(e) => setStorage(e.target.value)}
            aria-invalid={storage.trim() !== "" && gibToBytes(storage) === null}
          />
        </label>
        <label className="field">
          <span>Quota de trafic mensuel (Go, vide = aucun)</span>
          <input
            type="number"
            min="0"
            step="1"
            value={egress}
            onChange={(e) => setEgress(e.target.value)}
            aria-invalid={egress.trim() !== "" && gibToBytes(egress) === null}
          />
        </label>
        <div className="dialog-actions">
          <button type="button" className="btn" onClick={onClose}>
            Annuler
          </button>
          <button type="submit" className="btn btn-primary" disabled={invalid || pending}>
            {pending ? "Enregistrement…" : "Enregistrer"}
          </button>
        </div>
      </form>
    </Dialog>
  );
}
