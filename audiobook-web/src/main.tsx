import React from 'react';
import ReactDOM from 'react-dom/client';
import { BrowserRouter } from 'react-router-dom';
import App from './App';
import './styles/global.css';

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