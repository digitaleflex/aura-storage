/** Logo AURA — charte « Nuit & Aurore » : disque Aurore, arc et point Nuit.
 *  Le même dessin sert au portail public, à la console et aux icônes. */
export function VaultMark({ size = 26 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" role="img" aria-label="AURA Vault">
      <circle cx="16" cy="16" r="15.5" fill="#FF7A45" />
      <path
        d="M8 20.6a8 8 0 0 1 16 0"
        fill="none"
        stroke="#0E0D12"
        strokeWidth="2.9"
        strokeLinecap="round"
      />
      <circle cx="16" cy="20.6" r="2.6" fill="#0E0D12" />
    </svg>
  );
}
