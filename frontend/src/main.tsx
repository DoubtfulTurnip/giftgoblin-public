import React from 'react'
import ReactDOM from 'react-dom/client'
import App from './App'
import { isBundledAndroid } from './utils/serverConnection'
import './index.css'

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
)

if ('serviceWorker' in navigator && import.meta.env.PROD && !isBundledAndroid()) {
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/sw.js').catch(() => {});
  });
}
