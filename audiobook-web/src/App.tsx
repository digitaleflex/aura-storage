import { useState } from 'react';
import { Routes, Route, Link, useLocation } from 'react-router-dom';
import {
  Button,
  Card,
  Input,
  Badge,
  AmbianceSwitcher,
  ThemeSwitcher,
  Tabs,
  BottomNav,
  Sidebar,
  Dialog,
  ToastProvider,
  useToast,
  Skeleton,
  EmptyState,
  ErrorState,
  SkipLink,
} from './components';
import { useAmbiance, useMediaSession } from './hooks';
import { AnnouncementBanner } from './components/AnnouncementBanner';
import { OnboardingProvider } from './features/onboarding/OnboardingProvider';
import { PlayerProvider, usePlayer } from './features/player/PlayerContext';
import { usePlayerProgress } from './features/player/usePlayerProgress';
import { ImmersivePlayer } from './features/player/ImmersivePlayer';
import { MiniPlayer } from './features/player/MiniPlayer';
import { OfflineIndicator } from './features/offline';
import { LibraryScreen } from './features/library/LibraryScreen';
import { MomentsScreen } from './features/moments/screens/MomentsScreen';
import { InsightsScreen } from './features/insights/screens/InsightsScreen';
import { YearlyRecapScreen } from './features/insights/screens/YearlyRecapScreen';
import { JourneyScreen } from './features/journey/screens/JourneyScreen';
import { JourneyDetailScreen } from './features/journey/screens/JourneyDetailScreen';
import { AdminScreen } from './features/admin/screens/AdminScreen';
import { AuditeursScreen } from './features/admin/screens/AuditeursScreen';
import { WelcomeScreen } from './features/onboarding/screens/WelcomeScreen';
import { IntentionScreen } from './features/onboarding/screens/IntentionScreen';
import { HomeScreen } from './features/discovery/screens/HomeScreen';
import { CollectionDetailScreen } from './features/discovery/screens/CollectionDetailScreen';
import { InterestsScreen } from './features/onboarding/screens/InterestsScreen';
import { RecommendationsScreen } from './features/onboarding/screens/RecommendationsScreen';
import { PreviewScreen } from './features/onboarding/screens/PreviewScreen';

function Showcase() {
  const { ambiance, theme, setAmbiance, setTheme } = useAmbiance();
  const { showToast } = useToast();
  const [name, setName] = useState('');
  const [tab, setTab] = useState('a');
  const [nav, setNav] = useState('home');
  const [side, setSide] = useState('home');
  const [dialogOpen, setDialogOpen] = useState(false);

  return (
    <>
      <header style={{ padding: 'var(--aura-space-6)', maxWidth: 1100, margin: '0 auto', marginBottom: 'var(--aura-space-4)' }}>
        <h1
          style={{
            fontFamily: 'var(--aura-font-editorial)',
            fontSize: 'var(--aura-text-4xl)',
            lineHeight: 'var(--aura-line-height-tight)',
            marginBottom: 'var(--aura-space-2)',
          }}
        >
          AURA — Écouter. Comprendre. Évoluer.
        </h1>
        <p style={{ color: 'var(--aura-text-secondary)', fontSize: 'var(--aura-text-lg)' }}>
          Vitrine du système de design (EPIC UX-01).
        </p>
      </header>

      <nav aria-label="Navigation principale" style={{ padding: '0 var(--aura-space-6)', maxWidth: 1100, margin: '0 auto', marginBottom: 'var(--aura-space-4)' }}>
        <span style={{ color: 'var(--aura-text-secondary)', fontSize: 'var(--aura-text-sm)' }}>
          Navigation de démonstration
        </span>
      </nav>

      <main id="main-content" style={{ padding: 'var(--aura-space-6)', maxWidth: 1100, margin: '0 auto' }}>

      <section style={{ marginBottom: 'var(--aura-space-7)' }}>
        <h2 style={{ fontSize: 'var(--aura-text-xl)', marginBottom: 'var(--aura-space-4)' }}>
          Onboarding (EPIC UX-02)
        </h2>
        <Link to="/bienvenue">
          <Button variant="primary">Lancer l’onboarding</Button>
        </Link>
      </section>

      <section style={{ marginBottom: 'var(--aura-space-7)' }}>
        <h2 style={{ fontSize: 'var(--aura-text-xl)', marginBottom: 'var(--aura-space-4)' }}>
          Lecteur & Bibliothèque (EPIC UX-04)
        </h2>
        <div style={{ display: 'flex', gap: 'var(--aura-space-3)', flexWrap: 'wrap' }}>
          <Link to="/bibliotheque">
            <Button variant="secondary">Ma bibliothèque</Button>
          </Link>
          <Link to="/ecoute/eveil-interieur">
            <Button variant="primary">Ouvrir le lecteur</Button>
          </Link>
        </div>
      </section>

      <section style={{ marginBottom: 'var(--aura-space-7)' }}>
        <h2 style={{ fontSize: 'var(--aura-text-xl)', marginBottom: 'var(--aura-space-3)' }}>
          Ambiance
        </h2>
        <AmbianceSwitcher value={ambiance} onChange={setAmbiance} />
      </section>

      <section style={{ marginBottom: 'var(--aura-space-7)' }}>
        <h2 style={{ fontSize: 'var(--aura-text-xl)', marginBottom: 'var(--aura-space-3)' }}>
          Thème
        </h2>
        <ThemeSwitcher value={theme} onChange={setTheme} />
      </section>

      <section style={{ marginBottom: 'var(--aura-space-7)' }}>
        <h2 style={{ fontSize: 'var(--aura-text-xl)', marginBottom: 'var(--aura-space-4)' }}>
          Boutons
        </h2>
        <div style={{ display: 'flex', gap: 'var(--aura-space-3)', flexWrap: 'wrap', alignItems: 'center' }}>
          <Button variant="primary" size="sm">
            Petit
          </Button>
          <Button variant="primary" size="md">
            Principal
          </Button>
          <Button variant="primary" size="lg">
            Grand
          </Button>
          <Button variant="secondary">Secondaire</Button>
          <Button variant="ghost">Fantôme</Button>
          <Button variant="primary" disabled>
            Désactivé
          </Button>
        </div>
      </section>

      <section style={{ marginBottom: 'var(--aura-space-7)' }}>
        <h2 style={{ fontSize: 'var(--aura-text-xl)', marginBottom: 'var(--aura-space-4)' }}>
          Badges
        </h2>
        <div style={{ display: 'flex', gap: 'var(--aura-space-2)', flexWrap: 'wrap' }}>
          <Badge>Par défaut</Badge>
          <Badge variant="accent">Nouveau</Badge>
          <Badge variant="success">Disponible</Badge>
          <Badge variant="warning">Bientôt</Badge>
          <Badge variant="danger">Indisponible</Badge>
          <Badge variant="outline">Catégorie</Badge>
        </div>
      </section>

      <section style={{ marginBottom: 'var(--aura-space-7)' }}>
        <h2 style={{ fontSize: 'var(--aura-text-xl)', marginBottom: 'var(--aura-space-4)' }}>
          Champ de saisie
        </h2>
        <div style={{ maxWidth: 420 }}>
          <Input
            label="Votre nom"
            placeholder="Entrez votre nom"
            value={name}
            onChange={(e) => setName(e.target.value)}
            helperText="Affiché dans votre profil."
          />
        </div>
      </section>

      <section>
        <h2 style={{ fontSize: 'var(--aura-text-xl)', marginBottom: 'var(--aura-space-4)' }}>
          Cartes
        </h2>
        <div
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fill, minmax(200px, 1fr))',
            gap: 'var(--aura-space-5)',
          }}
        >
          <Card
            coverImage="https://picsum.photos/seed/aura1/300/450"
            title="L'Éveil"
            subtitle="Marie Laurent · 8 h 12"
          >
            <Badge variant="accent">Nouveau</Badge>
          </Card>
          <Card
            coverImage="https://picsum.photos/seed/aura2/300/450"
            title="Silence intérieur"
            subtitle="Jean Moreau · 5 h 40"
          >
            <Badge variant="success">Disponible</Badge>
          </Card>
          <Card title="Sans couverture" subtitle="Auteur inconnu">
            <p style={{ fontSize: 'var(--aura-text-sm)', color: 'var(--aura-text-secondary)' }}>
              Exemple de carte sans image de couverture.
            </p>
          </Card>
        </div>
      </section>

      <section style={{ marginBottom: 'var(--aura-space-7)' }}>
        <h2 style={{ fontSize: 'var(--aura-text-xl)', marginBottom: 'var(--aura-space-4)' }}>
          Onglets
        </h2>
        <Tabs
          tabs={[
            { id: 'a', label: 'Découvrir', content: <p>Contenu de l'onglet Découvrir.</p> },
            { id: 'b', label: 'Apprendre', content: <p>Contenu de l'onglet Apprendre.</p> },
            { id: 'c', label: 'Se détendre', content: <p>Contenu de l'onglet Se détendre.</p> },
          ]}
          value={tab}
          onChange={setTab}
        />
      </section>

      <section style={{ marginBottom: 'var(--aura-space-7)' }}>
        <h2 style={{ fontSize: 'var(--aura-text-xl)', marginBottom: 'var(--aura-space-4)' }}>
          Navigation latérale
        </h2>
        <Sidebar
          title="Menu"
          items={[
            { id: 'home', label: 'Accueil', icon: '🏠' },
            { id: 'library', label: 'Bibliothèque', icon: '📚', badge: <Badge variant="accent">3</Badge> },
            { id: 'settings', label: 'Paramètres', icon: '⚙️' },
          ]}
          value={side}
          onChange={setSide}
        />
      </section>

      <section style={{ marginBottom: 'var(--aura-space-7)' }}>
        <h2 style={{ fontSize: 'var(--aura-text-xl)', marginBottom: 'var(--aura-space-4)' }}>
          Barre de navigation mobile
        </h2>
        <div style={{ position: 'relative', height: 96 }}>
          <BottomNav
            items={[
              { id: 'home', label: 'Accueil', icon: '🏠' },
              { id: 'search', label: 'Recherche', icon: '🔍' },
              { id: 'library', label: 'Biblio', icon: '📚' },
              { id: 'progress', label: 'Progrès', icon: '📈' },
              { id: 'profile', label: 'Profil', icon: '👤' },
            ]}
            value={nav}
            onChange={setNav}
          />
        </div>
      </section>

      <section style={{ marginBottom: 'var(--aura-space-7)' }}>
        <h2 style={{ fontSize: 'var(--aura-text-xl)', marginBottom: 'var(--aura-space-4)' }}>
          Boîte de dialogue
        </h2>
        <Button onClick={() => setDialogOpen(true)}>Ouvrir la boîte de dialogue</Button>
        <Dialog
          open={dialogOpen}
          onClose={() => setDialogOpen(false)}
          title="Confirmation"
          footer={
            <>
              <Button variant="ghost" onClick={() => setDialogOpen(false)}>
                Annuler
              </Button>
              <Button variant="primary" onClick={() => setDialogOpen(false)}>
                Confirmer
              </Button>
            </>
          }
        >
          <p>Êtes-vous sûr de vouloir continuer ?</p>
        </Dialog>
      </section>

      <section style={{ marginBottom: 'var(--aura-space-7)' }}>
        <h2 style={{ fontSize: 'var(--aura-text-xl)', marginBottom: 'var(--aura-space-4)' }}>
          Notifications
        </h2>
        <div style={{ display: 'flex', gap: 'var(--aura-space-3)', flexWrap: 'wrap' }}>
          <Button
            onClick={() =>
              showToast({ variant: 'success', title: 'Succès', message: 'Opération réussie.' })
            }
          >
            Succès
          </Button>
          <Button
            onClick={() =>
              showToast({ variant: 'error', title: 'Erreur', message: 'Une erreur est survenue.' })
            }
          >
            Erreur
          </Button>
          <Button
            onClick={() =>
              showToast({ variant: 'info', message: 'Information importante.' })
            }
          >
            Info
          </Button>
        </div>
      </section>

      <section style={{ marginBottom: 'var(--aura-space-7)' }}>
        <h2 style={{ fontSize: 'var(--aura-text-xl)', marginBottom: 'var(--aura-space-4)' }}>
          Squelettes
        </h2>
        <div style={{ display: 'grid', gap: 'var(--aura-space-4)', maxWidth: 320 }}>
          <Skeleton variant="card" />
          <Skeleton variant="text" lines={4} />
          <div style={{ display: 'flex', gap: 'var(--aura-space-3)', alignItems: 'center' }}>
            <Skeleton variant="avatar" />
            <Skeleton variant="text" lines={2} />
          </div>
        </div>
      </section>

      <section style={{ marginBottom: 'var(--aura-space-7)' }}>
        <h2 style={{ fontSize: 'var(--aura-text-xl)', marginBottom: 'var(--aura-space-4)' }}>
          État vide
        </h2>
        <EmptyState
          icon="📚"
          title="Aucun livre pour le moment"
          description="Votre bibliothèque est vide. Ajoutez votre premier audiobook pour commencer."
          action={<Button variant="primary">Ajouter un livre</Button>}
        />
      </section>

      <section>
        <h2 style={{ fontSize: 'var(--aura-text-xl)', marginBottom: 'var(--aura-space-4)' }}>
          État d'erreur
        </h2>
        <ErrorState onRetry={() => showToast({ variant: 'info', message: 'Nouvelle tentative…' })} />
      </section>
      </main>
      <footer style={{ padding: 'var(--aura-space-6)', maxWidth: 1100, margin: '0 auto', color: 'var(--aura-text-secondary)', fontSize: 'var(--aura-text-sm)' }}>
        AURA — Système de design (EPIC UX-01)
      </footer>
    </>
  );
}

function AppShell() {
  const location = useLocation();
  const player = usePlayer();
  useMediaSession(player);
  usePlayerProgress();
  const hideMini = location.pathname.startsWith('/ecoute');
  return (
    <>
      <SkipLink />
      <OfflineIndicator />
      <AnnouncementBanner />
      <Routes>
        <Route path="/" element={<HomeScreen />} />
        <Route path="/showcase" element={<Showcase />} />
        <Route path="/collections/:slug" element={<CollectionDetailScreen />} />
        <Route path="/bienvenue" element={<WelcomeScreen />} />
        <Route path="/bienvenue/intention" element={<IntentionScreen />} />
        <Route path="/bienvenue/interets" element={<InterestsScreen />} />
        <Route path="/bienvenue/recommandations" element={<RecommendationsScreen />} />
        <Route path="/bienvenue/apercu" element={<PreviewScreen />} />
        <Route path="/ecoute/:slug" element={<ImmersivePlayer />} />
        <Route path="/bibliotheque" element={<LibraryScreen />} />
        <Route path="/moments" element={<MomentsScreen />} />
        <Route path="/activite" element={<InsightsScreen />} />
        <Route path="/activite/annee" element={<YearlyRecapScreen />} />
        <Route path="/parcours" element={<JourneyScreen />} />
        <Route path="/parcours/:slug" element={<JourneyDetailScreen />} />
        <Route path="/admin" element={<AdminScreen />} />
        <Route path="/admin/auditeurs" element={<AuditeursScreen />} />
        <Route path="/auditeurs" element={<AuditeursScreen />} />
      </Routes>
      {!hideMini && <MiniPlayer />}
    </>
  );
}

export default function App() {
  return (
    <ToastProvider>
      <OnboardingProvider>
        <PlayerProvider>
          <AppShell />
        </PlayerProvider>
      </OnboardingProvider>
    </ToastProvider>
  );
}