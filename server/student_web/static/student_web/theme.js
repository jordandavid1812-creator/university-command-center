// Display mode switch. Source: frontend/src/theme.ts (compiled to theme.js, loaded by site.js).
//
// - Owner's choice: pressing System, Light or Dark (top bar, phone menu or Settings) changes the page
//   at once, with no reload. The choice is then saved in the background through the same form
//   (POST /settings/display/ with X-UCC-Fetch: 1, answered with an empty 204).
// - Saved only in the ucc_display cookie (AGENTS.md: never in the database or browser storage). The
//   server reads that cookie and writes the right stylesheet into <head>, so every page opens in the
//   chosen mode with no flash and no inline script (the site's CSP allows none).
// - Without JavaScript the same buttons are ordinary form posts that come back to the same page.
const MODES = ['system', 'light', 'dark'];
const MEDIA = { system: 'screen and (prefers-color-scheme: dark)', dark: 'screen', light: 'not all' };
const NAMES = { system: 'System', light: 'Light', dark: 'Dark' };
/** The dark stylesheet link; made only when a page opened in Light is switched to Dark or System. */
function darkSheet() {
    let link = document.querySelector('link[rel="stylesheet"][href*="/theme-dark.css"]');
    if (!link) {
        link = document.createElement('link');
        link.rel = 'stylesheet';
        link.href = new URL('theme-dark.css', import.meta.url).href; // keeps the deployment ?v= stamp
        link.media = MEDIA.light;
        document.head.appendChild(link);
    }
    return link;
}
/** Shows the mode now: the stylesheet, the root marker and every switch on the page. */
function apply(mode) {
    const link = mode === 'light' ? document.querySelector('link[rel="stylesheet"][href*="/theme-dark.css"]')
        : darkSheet();
    if (link)
        link.media = MEDIA[mode];
    document.documentElement.dataset.theme = mode;
    document.querySelectorAll('.theme-switch button[name="theme"]').forEach((button) => {
        button.setAttribute('aria-pressed', String(button.value === mode));
    });
    document.querySelectorAll('input[type="radio"][name="theme"]').forEach((radio) => {
        radio.checked = radio.value === mode;
    });
}
function announce(form, text) {
    let status = form.querySelector('[data-theme-status]');
    if (!status) {
        status = document.createElement('span');
        status.className = 'sr-only';
        status.setAttribute('role', 'status');
        status.dataset.themeStatus = '';
        form.appendChild(status);
    }
    status.textContent = text;
}
let saving = Promise.resolve();
function choose(form, mode) {
    const before = (document.documentElement.dataset.theme ?? 'system');
    apply(mode);
    announce(form, `Display set to ${NAMES[mode]}.`);
    const body = new FormData(form);
    body.set('theme', mode);
    // Saves run one after another, so the last button pressed is the one kept.
    saving = saving.then(async () => {
        let ok = false;
        try {
            const reply = await fetch(form.action, { method: 'POST', body, credentials: 'same-origin', redirect: 'manual',
                headers: { 'X-UCC-Fetch': '1' } });
            ok = reply.status === 204;
        }
        catch {
            ok = false;
        }
        if (!ok) {
            apply(before);
            announce(form, 'Could not save the display mode. Try again.');
        }
    });
}
function start() {
    const form = document.querySelector('form.theme-switch, form.display-form');
    if (!form)
        return;
    const current = form.querySelector('button[name="theme"][aria-pressed="true"]')?.value
        ?? form.querySelector('input[name="theme"]:checked')?.value ?? 'system';
    document.documentElement.dataset.theme = MODES.includes(current) ? current : 'system';
    // Capture phase: runs before site.js's "Working…" feedback, which then sees the handled event.
    document.addEventListener('submit', (event) => {
        const target = event.target;
        if (!(target instanceof HTMLFormElement) || !target.matches('form.theme-switch, form.display-form'))
            return;
        const pressed = event.submitter instanceof HTMLButtonElement && event.submitter.name === 'theme'
            ? event.submitter.value : target.querySelector('input[name="theme"]:checked')?.value;
        if (!pressed || !MODES.includes(pressed))
            return; // let the server explain
        event.preventDefault();
        choose(target, pressed);
    }, true);
    // Settings: picking a radio button is enough; "Save display" still works.
    document.querySelectorAll('form.display-form input[type="radio"][name="theme"]').forEach((radio) => {
        radio.addEventListener('change', () => {
            if (radio.checked && radio.form && MODES.includes(radio.value))
                choose(radio.form, radio.value);
        });
    });
}
if (document.readyState === 'loading')
    document.addEventListener('DOMContentLoaded', start);
else
    start();
export {};
