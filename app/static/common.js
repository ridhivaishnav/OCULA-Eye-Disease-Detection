// Shared by every page: notifications, escaping and the theme switch
// Toast
function showToast(msg, type = 'info') {
  const container = document.getElementById('toast-box');
  const toast = document.createElement('div');
  toast.className = 'toast';
  
  let iconColor = 'var(--cyan-bright)';
  if (type === 'error') iconColor = 'var(--red-accent)';
  if (type === 'success') iconColor = 'var(--green-accent)';

  toast.innerHTML = `
    <span style="color:${iconColor}; font-weight:bold; font-size:1.1rem;">•</span>
    <span>${escapeHtml(msg)}</span>
  `;
  container.appendChild(toast);

  setTimeout(() => {
    toast.style.opacity = '0';
    toast.style.transform = 'translateY(10px)';
    toast.style.transition = 'all 0.3s ease';
    setTimeout(() => toast.remove(), 300);
  }, 3500);
}

function escapeHtml(str) {
  if (!str) return '';
  return String(str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#039;');
}

// =============================================================
// DARK / LIGHT THEME TOGGLE
// =============================================================
function initTheme() {
  const savedTheme = localStorage.getItem('ocula_theme') || 'dark';
  applyTheme(savedTheme);
}

function toggleTheme() {
  const isLight = document.body.classList.contains('light-mode');
  const newTheme = isLight ? 'dark' : 'light';
  applyTheme(newTheme);
  localStorage.setItem('ocula_theme', newTheme);
  showToast(`Switched to ${newTheme === 'light' ? 'Light' : 'Dark'} Mode`, 'info');
}

function applyTheme(theme) {
  const sunIcon = document.getElementById('theme-sun-icon');
  const moonIcon = document.getElementById('theme-moon-icon');
  const label = document.getElementById('theme-toggle-label');

  if (theme === 'light') {
    document.body.classList.add('light-mode');
    if (sunIcon) sunIcon.style.display = 'none';
    if (moonIcon) moonIcon.style.display = 'inline-block';
    if (label) label.innerText = 'Dark Mode';
  } else {
    document.body.classList.remove('light-mode');
    if (sunIcon) sunIcon.style.display = 'inline-block';
    if (moonIcon) moonIcon.style.display = 'none';
    if (label) label.innerText = 'Light Mode';
  }
}
