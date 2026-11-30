// Dancing dots while something is being sent. Source: frontend/src/busy.ts (compiled to busy.js,
// loaded by site.js).
//
// - Owner's choice: instead of the word "Working…", a pressed button shows three dots that bounce in
//   the button's own colour until the next page arrives. site.js still writes "Working…" into the
//   button (screen readers hear it, and it keeps the button the same width); here it is hidden from
//   sight and the dots are drawn over it. Icon-only buttons keep their icon.
// - With reduced motion the dots stay still. Without JavaScript nothing changes.

function dots(): HTMLSpanElement {
  const holder = document.createElement('span');
  holder.className = 'busy-dots';
  holder.setAttribute('aria-hidden', 'true');
  holder.append(document.createElement('i'), document.createElement('i'), document.createElement('i'));
  return holder;
}

// Bubble phase, after site.js has marked the form busy and written "Working…".
document.addEventListener('submit', (event) => {
  const form = event.target;
  if (!(form instanceof HTMLFormElement) || event.defaultPrevented || form.getAttribute('aria-busy') !== 'true') return;
  form.querySelectorAll<HTMLButtonElement>('button[data-busy-original]').forEach((button) => {
    if (button.querySelector('.tool-icon, .busy-dots')) return;
    button.classList.add('is-busy');
    button.append(dots());
  });
});

// Back/forward cache: site.js restores the words; take the dots away too.
window.addEventListener('pageshow', () => {
  document.querySelectorAll('.is-busy').forEach((button) => {
    button.classList.remove('is-busy');
    button.querySelector('.busy-dots')?.remove();
  });
});

export {};  // a module: its names stay its own
