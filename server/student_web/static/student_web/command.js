"use strict";
// Command Centre (dashboard). Source: frontend/src/command.ts (compiled to command.js).
//
// - The class scale: drag the handle, click or tap the scale, use the mouse wheel or trackpad, or the
//   arrow keys (0.01; Shift for 0.10) to try a CGPA. The big number, the class and the distance to the
//   next class follow it; a dashed "Actual" marker and "Reset to Actual" bring you back.
// - "Plan the grades you need": pick a goal and the credits, see the semester GPA it needs.
// - "What if?": a semester GPA and its credits, or a grade per ungraded course, move the scale.
//   All of this is worked out in this browser from numbers already on the page. Nothing is saved or sent.
// - Your own daily tasks: ticking or removing one posts the same form the page has (so it is saved to
//   your account) and updates the ring, the steps and the XP in place. Any problem falls back to the
//   ordinary form post. Adding a task is an ordinary form post.
// - Timetable: the day strip and the Day View | Week Grid toggle switch in place.
// - GPA Predictor: grade pills for ungraded courses move a sticky live simulated CGPA bar.
// - Celebrations: finishing Today's mission, a new level or a streak milestone shows one short
//   moment (confetti and a gentle vibration where supported). The browser remembers only which
//   moments were shown (for example "mission-2026-11-27", "level-3"); never grades or names.
// - Without JavaScript the scale is a picture of your actual CGPA, the two buttons open the full
//   planner and predictor pages, and the task forms post normally.
const STORE = 'ucc-celebrated';
const MILESTONES = [3, 7, 14, 30, 60, 100];
const reduceMotion = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches;
const round2 = (value) => Math.round(value * 100) / 100;
const up2 = (value) => Math.ceil(value * 100 - 1e-6) / 100; // "0.01 more" is never too little
function readData() {
    const node = document.getElementById('ucc-whatif');
    if (!node?.textContent)
        return null;
    try {
        return JSON.parse(node.textContent);
    }
    catch {
        return null;
    }
}
/** The class for a CGPA: the highest band whose lowest CGPA it reaches. */
function classFor(cgpa, bands) {
    return [...bands].sort((a, b) => b.low - a.low).find((band) => cgpa + 1e-9 >= band.low) ?? null;
}
/** The next class above a CGPA, if there is one. */
function nextBand(cgpa, bands) {
    return [...bands].sort((a, b) => a.low - b.low).find((band) => band.low > cgpa + 1e-9) ?? null;
}
/** A number typed by the student: at most four decimal places, inside [low, high], or null. */
function typed(input, low, high) {
    const text = input?.value.trim() ?? '';
    if (!/^\d+(\.\d{1,4})?$/.test(text))
        return null;
    const value = Number(text);
    return value >= low && value <= high ? value : null;
}
function strongSentence(target, before, strong, after) {
    const bold = document.createElement('strong');
    bold.textContent = strong;
    target.replaceChildren(before, bold, after);
}
/** Put the interactive scale and the two buttons in place of the ladder's bar (the picture shown
    without JavaScript). The ladder's own planner link is dropped: the solid button replaces it. */
function insertScale(root) {
    const template = root.querySelector('template[data-cc-scale]');
    const units = root.querySelector('.cc-kpi-class .cc-units');
    if (!template || !units)
        return;
    const parts = template.content.cloneNode(true);
    const planner = parts.querySelector('a[data-cc-open="cc-plan"]');
    if (parts.querySelector('[data-cc-dial]'))
        root.querySelectorAll('.cc-kpi-class :is(.ladder-track,.ladder-names)').forEach((node) => node.remove());
    root.querySelectorAll('.cc-kpi-class .ladder-next a').forEach((link) => {
        if (planner && link.getAttribute('href') === planner.getAttribute('href')) {
            link.previousSibling?.remove();
            link.remove();
        }
    });
    units.after(parts);
    template.remove();
}
function setupScale(root) {
    const data = readData();
    const number = root.querySelector('[data-cc-cgpa]');
    if (!data || !number || !(data.units > 0))
        return;
    insertScale(root);
    const actual = data.points / data.units;
    const shownActual = number.textContent ?? actual.toFixed(2);
    const low = data.low ?? 0;
    const high = data.max;
    const badge = root.querySelector('[data-cc-badge]');
    const className = root.querySelector('.cc-kpi-class .ladder-class');
    const next = root.querySelector('.cc-kpi-class .ladder-next');
    const saved = { name: className?.textContent ?? '', next: next ? [...next.childNodes].map((node) => node.cloneNode(true)) : [] };
    const dial = root.querySelector('[data-cc-dial]');
    const track = root.querySelector('[data-cc-track]');
    const handle = root.querySelector('[data-cc-handle]');
    const tip = root.querySelector('[data-cc-tip]');
    const ghost = root.querySelector('[data-cc-ghost]');
    const dialReset = root.querySelector('[data-cc-dial-reset]');
    const whatIf = root.querySelector('[data-cc-whatif]');
    const plan = root.querySelector('[data-cc-plan]');
    const chipReset = root.querySelector('[data-cc-reset]');
    const first = data.bands.length ? Math.max(...data.bands.map((band) => band.low)) : Infinity;
    const picked = new Map();
    let value = actual;
    const percent = (cgpa) => (high > low ? (Math.min(high, Math.max(low, cgpa)) - low) / (high - low) * 100 : 0);
    /** Show a CGPA everywhere (null: the actual one, exactly as the page first showed it). */
    const show = (cgpa, source = 'scale') => {
        const real = cgpa === null || Math.abs(cgpa - actual) < 0.005;
        value = cgpa === null ? actual : Math.min(high, Math.max(low, round2(cgpa)));
        const text = real ? shownActual : value.toFixed(2);
        number.textContent = text;
        if (badge)
            badge.hidden = real;
        if (source !== 'chips' && picked.size) {
            picked.clear();
            whatIf?.querySelectorAll('.cc-chip').forEach((chip) => chip.setAttribute('aria-pressed', 'false'));
        }
        if (chipReset)
            chipReset.hidden = !picked.size;
        if (dial) {
            dial.style.setProperty('--value', `${percent(value)}%`);
            dial.classList.toggle('is-first', value + 1e-9 >= first);
            if (ghost)
                ghost.hidden = real;
            if (tip)
                tip.textContent = `${real ? 'You' : 'What if'} · ${text}`;
        }
        if (dialReset)
            dialReset.hidden = real || (picked.size > 0);
        const band = classFor(value, data.bands);
        if (className)
            className.textContent = real ? saved.name : band ? band.name : 'Below the Pass band';
        if (handle?.getAttribute('role') === 'slider') {
            handle.setAttribute('aria-valuenow', value.toFixed(2));
            handle.setAttribute('aria-valuetext', `${text}${band ? `, ${band.name}` : ''}${real ? ', your actual CGPA' : ', a what-if'}`);
        }
        if (!next)
            return;
        if (real) {
            next.replaceChildren(...saved.next.map((node) => node.cloneNode(true)));
            return;
        }
        if (source === 'chips') {
            strongSentence(next, '', `With these grades your CGPA would be ${text}.`, ' This is only a what-if. Your saved grades have not changed.');
            return;
        }
        const above = nextBand(value, data.bands);
        const distance = above ? `${up2(above.low - value).toFixed(2)} more would reach ${above.name}.` : data.bands.length ? 'That is in the top class.' : `A CGPA of ${text}.`;
        strongSentence(next, '', distance, ' A what-if only: your saved grades have not changed.');
    };
    // The scale itself.
    if (dial && track && handle) {
        dial.classList.add('is-live');
        track.removeAttribute('role');
        track.removeAttribute('aria-label');
        handle.setAttribute('role', 'slider');
        handle.tabIndex = 0;
        handle.setAttribute('aria-label', 'Try a CGPA on the class scale');
        handle.setAttribute('aria-valuemin', low.toFixed(2));
        handle.setAttribute('aria-valuemax', high.toFixed(2));
        handle.setAttribute('aria-orientation', 'horizontal');
        const fromX = (x) => {
            const box = track.getBoundingClientRect();
            if (box.width > 0)
                show(low + Math.min(1, Math.max(0, (x - box.left) / box.width)) * (high - low));
        };
        let dragging = null;
        track.addEventListener('pointerdown', (event) => {
            if (event.button !== 0)
                return;
            event.preventDefault();
            dragging = event.pointerId;
            track.setPointerCapture(event.pointerId);
            dial.classList.add('is-dragging');
            handle.focus({ preventScroll: true });
            fromX(event.clientX);
        });
        track.addEventListener('pointermove', (event) => { if (dragging === event.pointerId)
            fromX(event.clientX); });
        const stop = (event) => {
            if (dragging !== event.pointerId)
                return;
            dragging = null;
            dial.classList.remove('is-dragging');
        };
        track.addEventListener('pointerup', stop);
        track.addEventListener('pointercancel', stop);
        let wheel = 0;
        track.addEventListener('wheel', (event) => {
            event.preventDefault();
            const delta = Math.abs(event.deltaX) > Math.abs(event.deltaY) ? event.deltaX : -event.deltaY;
            wheel += event.deltaMode === 0 ? delta / 25 : delta; // pixels (trackpads) or lines (mouse wheels)
            const steps = Math.trunc(wheel);
            if (!steps)
                return;
            wheel -= steps;
            show(value + steps * (event.shiftKey ? 0.1 : 0.01));
        }, { passive: false });
        handle.addEventListener('keydown', (event) => {
            const step = event.shiftKey ? 0.1 : 0.01;
            const moves = { ArrowRight: step, ArrowUp: step, ArrowLeft: -step, ArrowDown: -step, PageUp: 0.1, PageDown: -0.1 };
            if (event.key in moves)
                show(value + moves[event.key]);
            else if (event.key === 'Home')
                show(low);
            else if (event.key === 'End')
                show(high);
            else
                return;
            event.preventDefault();
        });
    }
    show(null); // the slider's starting values
    dialReset?.addEventListener('click', () => { show(null); (handle?.getAttribute('role') === 'slider' ? handle : number).focus?.(); });
    // The two buttons open their panel in place (without JavaScript they are links to the full pages).
    const openers = [...root.querySelectorAll('a[data-cc-open]')];
    const panels = openers.map((link) => document.getElementById(link.dataset.ccOpen ?? ''));
    openers.forEach((link, index) => {
        const panel = panels[index];
        if (!panel)
            return;
        link.setAttribute('role', 'button');
        link.setAttribute('aria-expanded', 'false');
        link.setAttribute('aria-controls', panel.id);
        const toggle = (event) => {
            event.preventDefault();
            const open = link.getAttribute('aria-expanded') !== 'true';
            openers.forEach((other, i) => {
                other.setAttribute('aria-expanded', String(open && i === index));
                const each = panels[i];
                if (each)
                    each.hidden = !(open && i === index);
            });
            show(null); // each panel starts from the actual CGPA
            if (open)
                panel.querySelector('button, input')?.focus();
        };
        link.addEventListener('click', toggle);
        link.addEventListener('keydown', (event) => { if (event.key === ' ')
            toggle(event); });
    });
    // Target planner: the semester GPA needed for a goal, from the CGPA and credits.
    if (plan) {
        const target = plan.querySelector('[data-cc-target]');
        const done = plan.querySelector('[data-cc-done-units]');
        const coming = plan.querySelector('[data-cc-next-units]');
        const result = plan.querySelector('[data-cc-plan-result]');
        const preview = plan.querySelector('[data-cc-preview]');
        const work = () => {
            plan.querySelectorAll('.cc-goal').forEach((chip) => chip.setAttribute('aria-pressed', String(chip.dataset.goal === target?.value.trim())));
            const goal = typed(target, 0, high);
            const credits = typed(done, 0, 1000000);
            const more = typed(coming, 0.0001, 1000000);
            if (preview)
                preview.disabled = goal === null;
            if (!result)
                return;
            if (goal === null) {
                result.textContent = `Enter a target CGPA from 0 to ${high.toFixed(2)}.`;
                return;
            }
            if (credits === null || more === null) {
                result.textContent = "Enter your credits done and this semester's credits.";
                return;
            }
            const need = (goal * (credits + more) - actual * credits) / more;
            if (need > high + 1e-9)
                strongSentence(result, 'Not reachable this semester: it would need ', up2(need).toFixed(2), ` a semester, above the ${high.toFixed(2)} maximum. Try a nearer goal.`);
            else if (need <= 0)
                strongSentence(result, `You stay at or above ${goal.toFixed(2)} with any result this semester: `, 'no minimum', '.');
            else
                strongSentence(result, 'You need a semester GPA of ', up2(need).toFixed(2), ` on ${more} credits to reach ${goal.toFixed(2)}.`);
        };
        plan.addEventListener('click', (event) => {
            const chip = event.target.closest('.cc-goal');
            if (chip && target) {
                target.value = chip.dataset.goal ?? '';
                work();
            }
        });
        plan.addEventListener('input', work);
        preview?.addEventListener('click', () => {
            const goal = typed(target, 0, high);
            if (goal !== null)
                show(goal, 'plan');
        });
    }
    // What if: a semester GPA and its credits, or a grade for each ungraded course.
    if (whatIf) {
        const slider = whatIf.querySelector('[data-cc-sem]');
        const out = whatIf.querySelector('[data-cc-sem-out]');
        const credits = whatIf.querySelector('[data-cc-sem-units]');
        const result = whatIf.querySelector('[data-cc-sem-result]');
        const semester = () => {
            const gpa = Number(slider?.value);
            if (out)
                out.textContent = gpa.toFixed(2);
            const more = typed(credits, 0.0001, 1000000);
            if (!result)
                return;
            if (more === null || !Number.isFinite(gpa)) {
                result.textContent = "Enter this semester's credits to see your new CGPA.";
                return;
            }
            const projected = (data.points + gpa * more) / (data.units + more);
            strongSentence(result, 'Your CGPA would be ', projected.toFixed(2), '. A what-if only: nothing is saved.');
            show(projected, 'whatif');
        };
        slider?.addEventListener('input', semester);
        credits?.addEventListener('input', semester);
        whatIf.addEventListener('click', (event) => {
            const chip = event.target.closest('.cc-chip');
            if (!chip)
                return;
            const code = chip.dataset.code ?? '';
            const grade = chip.dataset.grade ?? '';
            const again = picked.get(code) === grade;
            whatIf.querySelectorAll(`.cc-chip[data-code="${CSS.escape(code)}"]`)
                .forEach((other) => other.setAttribute('aria-pressed', 'false'));
            if (again)
                picked.delete(code);
            else {
                picked.set(code, grade);
                chip.setAttribute('aria-pressed', 'true');
            }
            if (!picked.size) {
                show(null, 'chips');
                return;
            }
            let points = data.points;
            let units = data.units;
            for (const course of data.courses) {
                const letter = picked.get(course.code);
                if (letter === undefined)
                    continue;
                points += (data.grades[letter] ?? 0) * course.units;
                units += course.units;
            }
            show(units > 0 ? points / units : 0, 'chips');
        });
        chipReset?.addEventListener('click', () => {
            picked.clear();
            whatIf.querySelectorAll('.cc-chip').forEach((chip) => chip.setAttribute('aria-pressed', 'false'));
            show(null, 'chips');
        });
    }
}
/** Ticking or removing your own task: the same form, posted in place, then the page follows. */
function setupTasks(root) {
    const list = root.querySelector('.cc-steps');
    if (!list || !window.fetch)
        return;
    const studiedBefore = root.dataset.ccStudied === '1';
    let xp = Number(root.dataset.ccXp) || 0;
    const xpLow = Number(root.dataset.ccXpLow) || 0;
    const xpNext = Number(root.dataset.ccXpNext) || 0;
    const studiedNow = () => studiedBefore || !!list.querySelector('.cc-task.is-done');
    let studied = studiedNow();
    const refresh = () => {
        // The first study activity of the day (a ticked task counts) earns the study day's +10 XP.
        const now = studiedNow();
        if (now !== studied) {
            xp += now ? 10 : -10;
            studied = now;
            list.querySelector('[data-key="study"]')?.classList.toggle('is-done', now);
            const level = root.querySelector('[data-cc-xp-text]');
            if (level)
                level.textContent = `${xp} XP`;
            const bar = root.querySelector('.cc-xp-bar');
            if (bar && xpNext > xpLow) {
                const share = Math.max(0, Math.min(100, Math.round(100 * (xp - xpLow) / (xpNext - xpLow))));
                bar.setAttribute('aria-valuenow', String(share));
                bar.querySelector('span')?.style.setProperty('width', `${share}%`);
                const left = root.querySelector('[data-cc-next]');
                if (left?.firstChild)
                    left.firstChild.textContent = (left.firstChild.textContent ?? '').replace(/^\d+/, String(Math.max(0, xpNext - xp)));
            }
        }
        list.querySelectorAll('.cc-step').forEach((step) => {
            const key = step.dataset.key;
            if (key === 'study' || key === 'practise' || step.classList.contains('cc-task')) {
                const pill = step.querySelector('.cc-xp-pill');
                if (pill)
                    pill.hidden = studied || step.classList.contains('is-done');
            }
        });
        const steps = [...list.querySelectorAll('.cc-step')];
        const total = steps.length;
        const done = steps.filter((step) => step.classList.contains('is-done')).length;
        const ring = root.querySelector('[data-cc-ring]');
        if (ring) {
            ring.style.setProperty('--ring', String(total ? Math.round(100 * done / total) : 0));
            ring.setAttribute('aria-label', `Today's mission: ${done} of ${total} done`);
            const count = ring.querySelector('span');
            if (count)
                count.textContent = `${done}/${total}`;
        }
        const note = root.querySelector('[data-cc-note]');
        if (note)
            note.textContent = done === total ? 'All done. Brilliant work today.' : done === 0 ? 'Small steps add up. Start with any one.' : `${total - done} to go. Keep the momentum.`;
        const before = Number(root.dataset.ccDone);
        root.dataset.ccDone = String(done);
        root.dataset.ccTotal = String(total);
        if (total > 0 && done === total && before !== done)
            missionDone(root);
    };
    list.addEventListener('submit', async (event) => {
        const form = event.target;
        const step = form.closest('.cc-task');
        if (!step)
            return;
        event.preventDefault();
        const button = form.querySelector('button');
        if (button)
            button.disabled = true;
        let ok = false;
        try {
            const reply = await fetch(form.action, { method: 'POST', body: new FormData(form), credentials: 'same-origin',
                redirect: 'manual', headers: { 'X-UCC-Fetch': '1' } });
            ok = reply.status === 204;
        }
        catch {
            ok = false;
        }
        if (button)
            button.disabled = false;
        if (!ok) {
            form.submit();
            return;
        } // signed out, a problem or an old page: the ordinary post explains
        if (form.classList.contains('cc-task-remove')) {
            const next = step.nextElementSibling?.querySelector('button') ?? root.querySelector('.cc-add summary');
            step.remove();
            next?.focus();
        }
        else {
            const done = !step.classList.contains('is-done');
            step.classList.toggle('is-done', done);
            button?.setAttribute('aria-pressed', String(done));
            const field = form.querySelector('input[name="done"]');
            if (field)
                field.value = done ? '0' : '1';
        }
        refresh();
    });
}
function shown() {
    try {
        return new Set(JSON.parse(localStorage.getItem(STORE) ?? '[]'));
    }
    catch {
        return new Set();
    }
}
function remember(keys) {
    try {
        localStorage.setItem(STORE, JSON.stringify([...keys].slice(-40)));
    }
    catch { /* private mode: fine */ }
}
function confetti(canvas) {
    const context = canvas.getContext('2d');
    if (!context)
        return;
    const scale = window.devicePixelRatio || 1;
    canvas.width = innerWidth * scale;
    canvas.height = innerHeight * scale;
    context.scale(scale, scale);
    const colours = ['#E8B75C', '#C99A3C', '#FFFFFF', '#5E9F86', '#9CC6B4'];
    const pieces = Array.from({ length: 110 }, () => ({
        x: innerWidth / 2, y: innerHeight / 2.4, vx: (Math.random() - .5) * 13, vy: -Math.random() * 12 - 4,
        size: 5 + Math.random() * 6, spin: Math.random() * 6, colour: colours[Math.floor(Math.random() * colours.length)]
    }));
    const start = performance.now();
    const frame = (now) => {
        context.clearRect(0, 0, innerWidth, innerHeight);
        for (const p of pieces) {
            p.vy += .32;
            p.x += p.vx;
            p.y += p.vy;
            p.spin += .2;
            context.save();
            context.translate(p.x, p.y);
            context.rotate(p.spin);
            context.fillStyle = p.colour;
            context.fillRect(-p.size / 2, -p.size / 3, p.size, p.size * .66);
            context.restore();
        }
        if (now - start < 2600)
            requestAnimationFrame(frame);
        else
            context.clearRect(0, 0, innerWidth, innerHeight);
    };
    requestAnimationFrame(frame);
}
function celebrate(medal, title, text) {
    const previous = document.activeElement;
    const overlay = document.createElement('div');
    overlay.className = 'cc-celebrate';
    overlay.setAttribute('role', 'dialog');
    overlay.setAttribute('aria-modal', 'true');
    overlay.setAttribute('aria-labelledby', 'cc-celebrate-title');
    const canvas = document.createElement('canvas');
    const card = document.createElement('div');
    card.className = 'cc-celebrate-card';
    const icon = document.createElement('p');
    icon.className = 'cc-medal';
    icon.setAttribute('aria-hidden', 'true');
    icon.textContent = medal;
    const heading = document.createElement('h2');
    heading.id = 'cc-celebrate-title';
    heading.textContent = title;
    const body = document.createElement('p');
    body.textContent = text;
    const close = document.createElement('button');
    close.type = 'button';
    close.textContent = 'Keep going';
    card.append(icon, heading, body, close);
    overlay.append(canvas, card);
    document.body.append(overlay);
    const done = () => { overlay.remove(); document.removeEventListener('keydown', onKey); previous?.focus?.(); };
    const onKey = (event) => { if (event.key === 'Escape' || event.key === 'Tab') {
        event.preventDefault();
        if (event.key === 'Escape')
            done();
        else
            close.focus();
    } };
    close.addEventListener('click', done);
    overlay.addEventListener('click', (event) => { if (event.target === overlay)
        done(); });
    document.addEventListener('keydown', onKey);
    close.focus();
    if (!reduceMotion()) {
        confetti(canvas);
        try {
            navigator.vibrate?.([30, 50, 30]);
        }
        catch { /* not supported */ }
    }
}
function setupCelebrations(root) {
    if (!(Number(root.dataset.ccLevel) >= 1))
        return; // no Command Centre data: remember nothing
    const keys = shown();
    const firstVisit = !keys.size;
    const today = root.dataset.ccToday ?? '';
    const level = Number(root.dataset.ccLevel);
    const streak = Number(root.dataset.ccStreak);
    const done = Number(root.dataset.ccDone);
    const total = Number(root.dataset.ccTotal);
    const moments = [];
    if (Number.isInteger(level) && level > 1 && !keys.has(`level-${level}`)) {
        const name = root.querySelector('.cc-level-name')?.textContent ?? `Level ${level}`;
        moments.push([`level-${level}`, '\u{1F3C5}', 'You levelled up!', `${name}. Your effort is adding up.`]);
    }
    if (MILESTONES.includes(streak) && !keys.has(`streak-${streak}-${today}`)) {
        moments.push([`streak-${streak}-${today}`, '\u{1F525}', `${streak}-day streak!`, `${streak} days in a row. That is how First Class is built.`]);
    }
    if (total > 0 && done === total && !keys.has(`mission-${today}`)) {
        moments.push([`mission-${today}`, '\u{1F3AF}', 'Mission complete!', 'Every step done today. See you tomorrow.']);
    }
    // The very first visit only records where you are, so nobody is congratulated for nothing.
    for (const [key] of moments)
        keys.add(key);
    if (firstVisit) {
        keys.add(`level-${level}`);
        remember(keys);
        return;
    }
    remember(keys);
    const best = moments[moments.length - 1];
    if (best)
        window.setTimeout(() => celebrate(best[1], best[2], best[3]), 500);
}
/** A mission finished on this page (by ticking your own tasks) is celebrated once, like on a reload. */
function missionDone(root) {
    const keys = shown();
    const key = `mission-${root.dataset.ccToday ?? ''}`;
    if (keys.has(key))
        return;
    keys.add(key);
    remember(keys);
    celebrate('\u{1F3AF}', 'Mission complete!', 'Every step done today. See you tomorrow.');
}
/** Timetable (timetable.html): the day strip and the Day View | Week Grid toggle switch in place,
    and the address keeps the choice. Without JavaScript they are links that reload the page. */
function setupTimetable() {
    const dayView = document.querySelector('[data-day-view]');
    const weekGrid = document.querySelector('[data-week-grid]');
    const toggles = [...document.querySelectorAll('[data-tt-view]')];
    const days = [...document.querySelectorAll('[data-tt-day]')];
    if (!dayView)
        return;
    const mark = (link, on) => {
        link.classList.toggle('is-active', on);
        const label = link.querySelector('.sr-only');
        if (label)
            label.textContent = (label.textContent ?? '').replace(/ \(selected\)$/, '') + (on ? ' (selected)' : '');
        else if (on) {
            const extra = document.createElement('span');
            extra.className = 'sr-only';
            extra.textContent = ' (selected)';
            link.append(extra);
        }
    };
    let day = days.find((link) => link.classList.contains('is-active'))?.dataset.ttDay ?? '0';
    const remember = (view) => {
        try {
            history.replaceState(null, '', view === 'week' ? '?view=week' : `?view=day&day=${day}`);
        }
        catch { /* fine */ }
    };
    toggles.forEach((link) => link.addEventListener('click', (event) => {
        const view = link.dataset.ttView ?? 'day';
        if (view === 'week' && !weekGrid)
            return; // no classes yet: the link explains with a reload
        event.preventDefault();
        dayView.hidden = view !== 'day';
        if (weekGrid)
            weekGrid.hidden = view !== 'week';
        toggles.forEach((other) => mark(other, other === link));
        remember(view);
    }));
    days.forEach((link) => link.addEventListener('click', (event) => {
        event.preventDefault();
        day = link.dataset.ttDay ?? '0';
        document.querySelectorAll('[data-tt-panel]').forEach((panel) => { panel.hidden = panel.dataset.ttPanel !== day; });
        days.forEach((other) => mark(other, other === link));
        const viewDay = toggles.find((other) => other.dataset.ttView === 'day');
        if (viewDay)
            viewDay.href = `?view=day&day=${day}`;
        remember('day');
    }));
}
/** GPA Predictor (predictor.html): tapping a grade for an ungraded course moves the live simulated
    CGPA in the sticky bar, next to the saved CGPA, and says when it reaches a higher class. Saved
    grades are never changed and nothing is sent; graded courses' picks only affect the server's
    "selected courses" result. */
function setupPredictor(form) {
    const node = document.getElementById('ucc-predict');
    const bar = form.querySelector('[data-live-bar]');
    const sim = form.querySelector('[data-live-sim]');
    const status = form.querySelector('[data-live-class]');
    if (!node?.textContent || !bar || !sim || !status)
        return;
    let data;
    try {
        data = JSON.parse(node.textContent);
    }
    catch {
        return;
    }
    const saved = data.units > 0 ? data.points / data.units : null;
    const rank = (cgpa) => cgpa === null ? -1
        : data.bands.filter((band) => cgpa + 1e-9 >= band.low).length; // how many class floors it clears
    const savedRank = rank(saved);
    bar.hidden = false;
    const update = () => {
        let points = data.points;
        let units = data.units;
        let picked = 0;
        for (const [id, credit] of Object.entries(data.courses)) {
            const choice = form.querySelector(`input[name="grade_${id}"]:checked`);
            const value = choice?.value ? data.grades[choice.value] : undefined;
            if (value === undefined)
                continue;
            points += value * credit;
            units += credit;
            picked += 1;
        }
        const cgpa = units > 0 ? points / units : null;
        sim.textContent = cgpa === null ? '–' : cgpa.toFixed(2);
        const band = cgpa === null ? null : classFor(cgpa, data.bands);
        const up = picked > 0 && rank(cgpa) > savedRank;
        const down = picked > 0 && rank(cgpa) < savedRank;
        bar.classList.toggle('is-up', up);
        bar.classList.toggle('is-down', down);
        if (!picked)
            status.textContent = 'Tap a grade above to see your CGPA move.';
        else if (!data.bands.length)
            status.textContent = `${picked} course${picked === 1 ? '' : 's'} included`;
        else if (up && band)
            status.textContent = `Up to ${band.name}!`;
        else if (band)
            status.textContent = down ? `Down to ${band.name}` : `Still ${band.name}`;
        else
            status.textContent = 'Below the Pass band';
    };
    form.addEventListener('change', update);
    update();
}
function start() {
    setupTimetable();
    const predictor = document.querySelector('form[data-predictor]');
    if (predictor)
        setupPredictor(predictor);
    const root = document.querySelector('[data-cc]');
    if (!root)
        return;
    setupScale(root);
    setupTasks(root);
    setupCelebrations(root);
}
if (document.readyState === 'loading')
    document.addEventListener('DOMContentLoaded', start);
else
    start();
