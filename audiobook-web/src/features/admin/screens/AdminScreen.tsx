import React from 'react';
import { Link } from 'react-router-dom';
import { Button, Badge, EmptyState, Tabs, Dialog } from '../../../components';
import styles from './AdminScreen.module.css';

interface PaymentOrder {
  id: string;
  listener_id: string;
  plan_code: string;
  plan_version: string;
  status: string;
  amount_xof: number;
  fees_xof: number;
  discount_xof: number;
  currency: string;
  provider: string;
  payment_method: string;
  created_at: string;
  paid_at: string | null;
  expires_at: string;
}

const MOCK_ORDERS: PaymentOrder[] = [
  { id: 'ord-001', listener_id: 'usr-001', plan_code: 'essentiel', plan_version: 'v1', status: 'paid', amount_xof: 1500, fees_xof: 50, discount_xof: 0, currency: 'XOF', provider: 'kkiapay', payment_method: 'momo', created_at: '2026-12-15T10:00:00Z', paid_at: '2026-12-15T10:02:00Z', expires_at: '2027-01-15T10:00:00Z' },
  { id: 'ord-002', listener_id: 'usr-002', plan_code: 'plus', plan_version: 'v1', status: 'pending', amount_xof: 8000, fees_xof: 0, discount_xof: 0, currency: 'XOF', provider: 'kkiapay', payment_method: '', created_at: '2026-12-18T14:00:00Z', paid_at: null, expires_at: '2026-12-18T14:30:00Z' },
  { id: 'ord-003', listener_id: 'usr-003', plan_code: 'premium', plan_version: 'v1', status: 'paid', amount_xof: 15000, fees_xof: 200, discount_xof: 1500, currency: 'XOF', provider: 'kkiapay', payment_method: 'card', created_at: '2026-12-10T08:00:00Z', paid_at: '2026-12-10T08:01:00Z', expires_at: '2027-12-10T08:00:00Z' },
  { id: 'ord-004', listener_id: 'usr-004', plan_code: 'essentiel', plan_version: 'v1', status: 'failed', amount_xof: 1500, fees_xof: 0, discount_xof: 0, currency: 'XOF', provider: 'kkiapay', payment_method: '', created_at: '2026-12-19T09:00:00Z', paid_at: null, expires_at: '2026-12-19T09:30:00Z' },
  { id: 'ord-005', listener_id: 'usr-001', plan_code: 'plus', plan_version: 'v1', status: 'paid', amount_xof: 8000, fees_xof: 100, discount_xof: 0, currency: 'XOF', provider: 'kkiapay', payment_method: 'momo', created_at: '2026-12-20T11:00:00Z', paid_at: '2026-12-20T11:01:00Z', expires_at: '2027-06-20T11:00:00Z' },
];

const STATUS_LABELS: Record<string, string> = {
  pending: 'En attente',
  paid: 'Payé',
  failed: 'Échoué',
  expired: 'Expiré',
  canceled: 'Annulé',
};

const STATUS_TONE: Record<string, 'ok' | 'warn' | 'danger' | 'neutral'> = {
  pending: 'warn',
  paid: 'ok',
  failed: 'danger',
  expired: 'neutral',
  canceled: 'neutral',
};

export const AdminScreen: React.FC = () => {
  const [activeTab, setActiveTab] = React.useState('orders');
  const [statusFilter, setStatusFilter] = React.useState('all');
  const [selectedOrder, setSelectedOrder] = React.useState<PaymentOrder | null>(null);

  const filtered = statusFilter === 'all'
    ? MOCK_ORDERS
    : MOCK_ORDERS.filter((o) => o.status === statusFilter);

  const totalRevenue = MOCK_ORDERS
    .filter((o) => o.status === 'paid')
    .reduce((sum, o) => sum + o.amount_xof - o.discount_xof, 0);

  const activeSubs = MOCK_ORDERS.filter((o) => o.status === 'paid').length;

  return (
    <main id="main-content" className={styles.screen}>
      <header className={styles.header}>
        <Link to="/" className={styles.back}>← Accueil</Link>
        <h1 className={styles.title}>Administration AURA</h1>
        <p className={styles.subtitle}>Gestion des abonnements et paiements.</p>
      </header>

      <section className={styles.kpis}>
        <div className={styles.kpi}>
          <span className={styles.kpiLabel}>Commandes</span>
          <strong className={styles.kpiValue}>{MOCK_ORDERS.length}</strong>
        </div>
        <div className={styles.kpi}>
          <span className={styles.kpiLabel}>Abonnements actifs</span>
          <strong className={styles.kpiValue}>{activeSubs}</strong>
        </div>
        <div className={styles.kpi}>
          <span className={styles.kpiLabel}>Revenus (XOF)</span>
          <strong className={styles.kpiValue}>{totalRevenue.toLocaleString('fr-FR')}</strong>
        </div>
        <div className={styles.kpi}>
          <span className={styles.kpiLabel}>Échouées</span>
          <strong className={styles.kpiValue}>{MOCK_ORDERS.filter((o) => o.status === 'failed').length}</strong>
        </div>
      </section>

      <Tabs
        tabs={[
          { id: 'orders', label: 'Commandes' },
          { id: 'subscriptions', label: 'Abonnements' },
          { id: 'promo', label: 'Codes promo' },
        ]}
        value={activeTab}
        onChange={setActiveTab}
      />

      {activeTab === 'orders' && (
        <section className={styles.section}>
          <div className={styles.filters}>
            <label htmlFor="status-filter" className={styles.filterLabel}>Statut</label>
            <select
              id="status-filter"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className={styles.filterSelect}
            >
              <option value="all">Tous</option>
              {Object.entries(STATUS_LABELS).map(([k, v]) => (
                <option key={k} value={k}>{v}</option>
              ))}
            </select>
          </div>

          <div className={styles.tableWrap}>
            <table className={styles.table}>
              <thead>
                <tr>
                  <th>Commande</th>
                  <th>Auditeur</th>
                  <th>Plan</th>
                  <th>Montant</th>
                  <th>Statut</th>
                  <th>Date</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((o) => (
                  <tr key={o.id}>
                    <td className={styles.mono}>{o.id.slice(0, 8)}</td>
                    <td>{o.listener_id}</td>
                    <td>{o.plan_code}</td>
                    <td>{o.amount_xof.toLocaleString('fr-FR')} XOF</td>
                    <td>
                      <Badge variant={STATUS_TONE[o.status] === 'ok' ? 'success' : STATUS_TONE[o.status] === 'danger' ? 'danger' : STATUS_TONE[o.status] === 'warn' ? 'warning' : 'default'}>
                        {STATUS_LABELS[o.status] ?? o.status}
                      </Badge>
                    </td>
                    <td>{new Date(o.created_at).toLocaleDateString('fr-FR')}</td>
                    <td>
                      <Button variant="ghost" size="sm" onClick={() => setSelectedOrder(o)}>
                        Détail
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {filtered.length === 0 && (
            <EmptyState title="Aucune commande" description="Aucune commande ne correspond au filtre." />
          )}
        </section>
      )}

      {activeTab === 'subscriptions' && (
        <section className={styles.section}>
          <EmptyState title="Abonnements" description="Vue des abonnements actifs et expirés (à connecter à l'API)." />
        </section>
      )}

      {activeTab === 'promo' && (
        <section className={styles.section}>
          <EmptyState title="Codes promo" description="Gestion des codes promo (à connecter à l'API)." />
        </section>
      )}

      {selectedOrder && (
        <Dialog open={true} onClose={() => setSelectedOrder(null)} title="Détail de la commande">
          <div className={styles.detail}>
            <dl className={styles.detailList}>
              <dt>Commande</dt><dd className={styles.mono}>{selectedOrder.id}</dd>
              <dt>Auditeur</dt><dd>{selectedOrder.listener_id}</dd>
              <dt>Plan</dt><dd>{selectedOrder.plan_code} ({selectedOrder.plan_version})</dd>
              <dt>Montant catalogue</dt><dd>{selectedOrder.amount_xof.toLocaleString('fr-FR')} XOF</dd>
              <dt>Remise</dt><dd>{selectedOrder.discount_xof.toLocaleString('fr-FR')} XOF</dd>
              <dt>Frais</dt><dd>{selectedOrder.fees_xof.toLocaleString('fr-FR')} XOF</dd>
              <dt>Total débité</dt><dd><strong>{(selectedOrder.amount_xof - selectedOrder.discount_xof + selectedOrder.fees_xof).toLocaleString('fr-FR')} XOF</strong></dd>
              <dt>Devise</dt><dd>{selectedOrder.currency}</dd>
              <dt>Fournisseur</dt><dd>{selectedOrder.provider}</dd>
              <dt>Méthode</dt><dd>{selectedOrder.payment_method || '—'}</dd>
              <dt>Statut</dt><dd><Badge variant={STATUS_TONE[selectedOrder.status] === 'ok' ? 'success' : STATUS_TONE[selectedOrder.status] === 'danger' ? 'danger' : STATUS_TONE[selectedOrder.status] === 'warn' ? 'warning' : 'default'}>{STATUS_LABELS[selectedOrder.status] ?? selectedOrder.status}</Badge></dd>
              <dt>Créée le</dt><dd>{new Date(selectedOrder.created_at).toLocaleString('fr-FR')}</dd>
              <dt>Payée le</dt><dd>{selectedOrder.paid_at ? new Date(selectedOrder.paid_at).toLocaleString('fr-FR') : '—'}</dd>
              <dt>Expire le</dt><dd>{new Date(selectedOrder.expires_at).toLocaleString('fr-FR')}</dd>
            </dl>
            <div className={styles.detailActions}>
              <Button variant="secondary" size="sm" onClick={() => setSelectedOrder(null)}>Fermer</Button>
            </div>
          </div>
        </Dialog>
      )}
    </main>
  );
};