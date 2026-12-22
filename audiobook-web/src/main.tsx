import React from 'react';
import ReactDOM from 'react-dom/client';
import { BrowserRouter } from 'react-router-dom';
import App from './App';
import { pruneExpiredDownloads, registerServiceWorker } from './features/offline';
import './styles/global.css';

// Offline support is a production enhancement. In development the service
// worker would cache Vite's transient module graph, which is more harmful than
// helpful.
if (import.meta.env.PROD) {
  void registerServiceWorker();
  void pruneExpiredDownloads();
}

// Restauration des préférences d'ambiance/thème avant le premier rendu
try {
  const ambiance = localStorage.getItem('aura-ambiance');
  if (ambiance) {
    document.documentElement.setAttribute('data-aura-ambiance', ambiance);
  }
  const theme = localStorage.getItem('aura-theme');
  if (theme && theme !== 'system') {
    document.documentElement.setAttribute('data-theme', theme);
  } else if (theme === 'system') {
    document.documentElement.removeAttribute('data-theme');
  }
} catch {
  // ignore
}

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <BrowserRouter>
      <App />
    </BrowserRouter>
  </React.StrictMode>,
);