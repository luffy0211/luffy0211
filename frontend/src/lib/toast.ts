/**
 * Simple toast notification utility.
 * Replaces native alert() with a non-blocking notification.
 */

type ToastType = 'success' | 'error' | 'info';

interface ToastOptions {
  duration?: number;
}

function createToastContainer(): HTMLDivElement {
  let container = document.getElementById('toast-container') as HTMLDivElement;
  if (!container) {
    container = document.createElement('div');
    container.id = 'toast-container';
    container.style.cssText = `
      position: fixed;
      top: 16px;
      right: 16px;
      z-index: 99999;
      display: flex;
      flex-direction: column;
      gap: 8px;
      pointer-events: none;
    `;
    document.body.appendChild(container);
  }
  return container;
}

function showToast(message: string, type: ToastType = 'info', options: ToastOptions = {}) {
  const { duration = 4000 } = options;
  const container = createToastContainer();

  const toast = document.createElement('div');
  const colors = {
    success: { bg: '#f0fdf4', border: '#86efac', text: '#166534', icon: '\u2713' },
    error: { bg: '#fef2f2', border: '#fca5a5', text: '#991b1b', icon: '\u2715' },
    info: { bg: '#eff6ff', border: '#93c5fd', text: '#1e40af', icon: '\u2139' },
  };
  const c = colors[type];

  toast.style.cssText = `
    padding: 12px 16px;
    border-radius: 8px;
    background: ${c.bg};
    border: 1px solid ${c.border};
    color: ${c.text};
    font-size: 14px;
    line-height: 1.4;
    max-width: 400px;
    word-break: break-word;
    box-shadow: 0 4px 12px rgba(0,0,0,0.1);
    pointer-events: auto;
    animation: slideIn 0.2s ease-out;
    cursor: pointer;
  `;
  toast.textContent = `${c.icon} ${message}`;
  toast.onclick = () => {
    toast.style.animation = 'slideOut 0.2s ease-in forwards';
    setTimeout(() => toast.remove(), 200);
  };

  // Add animation styles if not already added
  if (!document.getElementById('toast-animations')) {
    const style = document.createElement('style');
    style.id = 'toast-animations';
    style.textContent = `
      @keyframes slideIn { from { transform: translateX(100%); opacity: 0; } to { transform: translateX(0); opacity: 1; } }
      @keyframes slideOut { from { transform: translateX(0); opacity: 1; } to { transform: translateX(100%); opacity: 0; } }
    `;
    document.head.appendChild(style);
  }

  container.appendChild(toast);

  setTimeout(() => {
    if (toast.parentNode) {
      toast.style.animation = 'slideOut 0.2s ease-in forwards';
      setTimeout(() => toast.remove(), 200);
    }
  }, duration);
}

export const toast = {
  success: (msg: string, opts?: ToastOptions) => showToast(msg, 'success', opts),
  error: (msg: string, opts?: ToastOptions) => showToast(msg, 'error', opts),
  info: (msg: string, opts?: ToastOptions) => showToast(msg, 'info', opts),
};
