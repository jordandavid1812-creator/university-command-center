// Show/hide password. Source: frontend/src/password.ts (compiled to password.js, loaded by site.js).
//
// - Owner's choice: every password box (sign-up, login, password change and reset, account deletion)
//   gets an eye button inside it. Pressing it shows the password as plain text; pressing again hides it.
// - The button says what it will do ("Show password" / "Hide password") and its pressed state, so it
//   works with a keyboard and screen readers. Nothing is stored or sent.
// - Before a form is sent the box goes back to hidden, so the browser never saves it as plain text.
// - Without JavaScript the boxes are ordinary password boxes.

function toggle(input: HTMLInputElement, button: HTMLButtonElement, show: boolean): void {
  input.type = show ? 'text' : 'password';
  button.setAttribute('aria-pressed', String(show));
  button.classList.toggle('is-shown', show);
  const label = button.querySelector('.sr-only');
  if (label) label.textContent = show ? 'Hide password' : 'Show password';
}

function add(input: HTMLInputElement): void {
  if (input.dataset.eye) return;
  input.dataset.eye = '1';
  const field = document.createElement('span');
  field.className = 'pw-field';
  input.before(field);
  field.appendChild(input);
  const button = document.createElement('button');
  button.type = 'button';
  button.className = 'pw-toggle';
  if (input.id) button.setAttribute('aria-controls', input.id);
  const icon = document.createElement('i');
  icon.className = 'pw-icon';
  icon.setAttribute('aria-hidden', 'true');
  const label = document.createElement('span');
  label.className = 'sr-only';
  button.append(icon, label);
  field.appendChild(button);
  toggle(input, button, false);
  button.addEventListener('click', () => {
    toggle(input, button, input.type === 'password');
    input.focus({ preventScroll: true });
  });
  input.form?.addEventListener('submit', () => toggle(input, button, false), true);
}

function start(): void {
  document.querySelectorAll<HTMLInputElement>('input[type="password"]').forEach(add);
}

if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();
export {};  // a module: its names stay its own
