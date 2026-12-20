import { useState } from 'react';
import { Routes, Route } from 'react-router-dom';
import { Button, Card, Input, Badge } from './components';

type Ambiance = 'discover' | 'learn' | 'relax' | 'night';
type Theme = 'light' | 'dark' | 'system';

const AMBIANCES: { id: Ambiance; label: string }[] = [
  { id: 'discover', label: 'Discover' },
  { id: 'learn', label: 'Learn' },
  { id: 'relax', label: 'Relax' },
  { id: 'night', label: 'Night' },
];

const THEMES: { id: Theme; label: string }[] = [
  { id: 'light', label: 'Clair' },
  { id: 'dark', label: 'Sombre' },
  { id: 'system', label: 'Système' },
];

function Showcase() {
  const [ambiance, setAmbiance] = useState<Ambiance>('discover');
  const [theme, setTheme] = useState<Theme>('dark');
  const [name, setName] = useState('');

  const applyAmbiance = (a: Ambiance) => {
    setAmbiance(a);
    document.documentElement.setAttribute('data-aura-ambiance', a);
  };

  const applyTheme = (t: Theme) => {
    setTheme(t);
    if (t === 'system') {
      document.documentElement.removeAttribute('data-theme');
    } else {
      document.documentElement.setAttribute('data-theme', t);
    }
  };

  return (
    <main style={{ padding: 'var(--aura-space-6)', maxWidth: 1100, margin: '0 auto' }}>
      <header style={{ marginBottom: 'var(--aura-space-7)' }}>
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

      <section style={{ marginBottom: 'var(--aura-space-7)' }}>
        <h2 style={{ fontSize: 'var(--aura-text-xl)', marginBottom: 'var(--aura-space-3)' }}>
          Ambiance
        </h2>
        <div style={{ display: 'flex', gap: 'var(--aura-space-2)', flexWrap: 'wrap' }}>
          {AMBIANCES.map((a) => (
            <Button
              key={a.id}
              variant={ambiance === a.id ? 'primary' : 'secondary'}
              size="sm"
              onClick={() => applyAmbiance(a.id)}
            >
              {a.label}
            </Button>
          ))}
        </div>
      </section>

      <section style={{ marginBottom: 'var(--aura-space-7)' }}>
        <h2 style={{ fontSize: 'var(--aura-text-xl)', marginBottom: 'var(--aura-space-3)' }}>
          Thème
        </h2>
        <div style={{ display: 'flex', gap: 'var(--aura-space-2)', flexWrap: 'wrap' }}>
          {THEMES.map((t) => (
            <Button
              key={t.id}
              variant={theme === t.id ? 'primary' : 'secondary'}
              size="sm"
              onClick={() => applyTheme(t.id)}
            >
              {t.label}
            </Button>
          ))}
        </div>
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
    </main>
  );
}

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Showcase />} />
    </Routes>
  );
}