import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import '@fontsource-variable/inter';
import '@fontsource/noto-sans-sc/400.css';
import '@fontsource/noto-sans-sc/500.css';
import '@fontsource/noto-sans-hk/400.css';
import '@fontsource/noto-sans-hk/500.css';
import '@fontsource/jetbrains-mono/400.css';
import './theme/tokens.css';
import './theme/base.css';
import './theme/components.css';
import App from './App.jsx';
import { AppProvider, initialUi } from './lib/app.jsx';
import { loadHk } from './lib/hk.js';

const render = () => createRoot(document.getElementById('root')).render(
  <StrictMode>
    <AppProvider>
      <App />
    </AppProvider>
  </StrictMode>,
);
// The 粵語 converter is loaded before the first render, so the page never shows Simplified text first.
if (initialUi() === 'yue') loadHk().then(render, render); else render();
