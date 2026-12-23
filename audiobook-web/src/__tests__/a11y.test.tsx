import { render, screen } from '@testing-library/react';
import { describe, it, vi } from 'vitest';
import {
  Badge,
  BottomNav,
  Button,
  Card,
  Dialog,
  EmptyState,
  ErrorState,
  Input,
  Sidebar,
  Skeleton,
  SkipLink,
  Tabs,
  Toast,
} from '../components';
import { expectNoA11yViolations } from '../test/axe';

/**
 * Tests d'accessibilité automatisés (axe-core + jsdom) sur les composants
 * cœur du design system. La couverture réelle est reportée dans
 * src/__tests__/a11y-checklist.md.
 */
describe('accessibilité automatique (axe-core)', () => {
  it('Button', async () => {
    const { container } = render(
      <div>
        <Button variant="primary">Principal</Button>
        <Button variant="secondary">Secondaire</Button>
        <Button variant="ghost">Fantôme</Button>
        <Button disabled>Désactivé</Button>
      </div>,
    );
    await expectNoA11yViolations(container);
  });

  it('Badge', async () => {
    const { container } = render(
      <div>
        <Badge>Par défaut</Badge>
        <Badge variant="accent">Nouveau</Badge>
        <Badge variant="success">Disponible</Badge>
        <Badge variant="warning">Bientôt</Badge>
        <Badge variant="danger">Indisponible</Badge>
        <Badge variant="outline">Catégorie</Badge>
      </div>,
    );
    await expectNoA11yViolations(container);
  });

  it('Input avec label, aide et erreur', async () => {
    const { container } = render(
      <div>
        <Input label="Votre nom" helperText="Affiché dans votre profil." />
        <Input label="Email" errorText="Adresse invalide." />
      </div>,
    );
    await expectNoA11yViolations(container);
  });

  it('Card avec couverture, titre et contenu', async () => {
    const { container } = render(
      <div>
        <Card
          coverImage="https://example.test/cover.jpg"
          coverAlt="Couverture de L'Éveil"
          title="L'Éveil"
          subtitle="Marie Laurent · 8 h 12"
        >
          <Badge variant="accent">Nouveau</Badge>
        </Card>
        <Card title="Sans couverture" subtitle="Auteur inconnu" />
      </div>,
    );
    await expectNoA11yViolations(container);
  });

  it('Tabs', async () => {
    const { container } = render(
      <Tabs
        tabs={[
          { id: 'a', label: 'Découvrir', content: <p>Contenu A</p> },
          { id: 'b', label: 'Apprendre', content: <p>Contenu B</p> },
          { id: 'c', label: 'Se détendre', content: <p>Contenu C</p> },
        ]}
      />,
    );
    await expectNoA11yViolations(container);
  });

  it('Sidebar', async () => {
    const { container } = render(
      <Sidebar
        title="Menu"
        items={[
          { id: 'home', label: 'Accueil', icon: '🏠' },
          { id: 'library', label: 'Bibliothèque', icon: '📚' },
        ]}
        value="home"
        onChange={() => undefined}
      />,
    );
    await expectNoA11yViolations(container);
  });

  it('BottomNav', async () => {
    const { container } = render(
      <BottomNav
        items={[
          { id: 'home', label: 'Accueil', icon: '🏠' },
          { id: 'library', label: 'Biblio', icon: '📚' },
        ]}
        value="home"
        onChange={() => undefined}
      />,
    );
    await expectNoA11yViolations(container);
  });

  it('SkipLink', async () => {
    const { container } = render(<SkipLink />);
    await expectNoA11yViolations(container);
  });

  it('EmptyState', async () => {
    const { container } = render(
      <EmptyState
        icon="📚"
        title="Aucun livre pour le moment"
        description="Votre bibliothèque est vide."
        action={<Button variant="primary">Ajouter un livre</Button>}
      />,
    );
    await expectNoA11yViolations(container);
  });

  it('ErrorState', async () => {
    const { container } = render(<ErrorState onRetry={() => undefined} />);
    await expectNoA11yViolations(container);
  });

  it('Skeleton', async () => {
    const { container } = render(
      <div>
        <Skeleton variant="card" />
        <Skeleton variant="text" lines={4} />
        <Skeleton variant="avatar" />
      </div>,
    );
    await expectNoA11yViolations(container);
  });

  it('Dialog ouvert (portail)', async () => {
    render(
      <Dialog
        open
        onClose={() => undefined}
        title="Confirmation"
        footer={
          <>
            <Button variant="ghost">Annuler</Button>
            <Button variant="primary">Confirmer</Button>
          </>
        }
      >
        <p>Êtes-vous sûr de vouloir continuer ?</p>
      </Dialog>,
    );
    screen.getByRole('dialog');
    await expectNoA11yViolations(document.body);
  });

  it('Toast', async () => {
    const { container } = render(
      <Toast
        id="toast-1"
        variant="success"
        title="Succès"
        message="Opération réussie."
        onDismiss={vi.fn()}
      />,
    );
    await expectNoA11yViolations(container);
  });
});
