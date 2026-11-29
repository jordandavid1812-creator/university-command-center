// AI study pages only. Progressive enhancement: every page works without this file.
// AI-generated text is only ever inserted with textContent, never as HTML.
// Nothing is stored in the browser and no request is made except the Send form's own POST.
(() => {
  'use strict';
  const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  const el = (tag, attributes = {}, text = '') => {
    const node = document.createElement(tag);
    Object.entries(attributes).forEach(([name, value]) => node.setAttribute(name, value));
    if (text) node.textContent = text;
    return node;
  };
  const animate = (node, frames, options) => {
    if (!reduceMotion && node.animate) node.animate(frames, { easing: 'cubic-bezier(.2,.7,.2,1)', fill: 'both', ...options });
  };
  const announce = (() => {
    let region;
    return (message) => {
      if (!region) {
        region = el('p', { class: 'sr-only', role: 'status', 'aria-live': 'polite' });
        document.body.appendChild(region);
      }
      region.textContent = '';
      window.setTimeout(() => { region.textContent = message; }, 50);
    };
  })();

  // Staggered entrance; content is visible without it.
  const reveal = () => {
    document.querySelectorAll('[data-ai-reveal]').forEach((node, index) => {
      animate(node, [{ opacity: 0, transform: 'translateY(12px)' }, { opacity: 1, transform: 'none' }],
        { duration: 420, delay: Math.min(index, 12) * 60 });
    });
  };

  // Waiting animation once Send is pressed.
  const waitOnSend = () => {
    document.querySelectorAll('form[data-ai-send]').forEach((form) => {
      form.addEventListener('submit', () => {
        const wait = document.querySelector('[data-ai-wait]');
        if (wait) wait.hidden = false;
        // One request at a time: the other provider's button stops too.
        document.querySelectorAll('form[data-ai-send] button').forEach((button) => { button.disabled = true; });
      });
    });
  };

  // --- Confetti for a perfect quiz (decorative, skipped when motion is reduced) ---
  const confetti = () => {
    if (reduceMotion) return;
    const canvas = el('canvas', { 'aria-hidden': 'true' });
    Object.assign(canvas.style, { position: 'fixed', inset: '0', width: '100%', height: '100%', pointerEvents: 'none', zIndex: '50' });
    document.body.appendChild(canvas);
    const context = canvas.getContext('2d');
    if (!context) { canvas.remove(); return; }
    canvas.width = window.innerWidth;
    canvas.height = window.innerHeight;
    const colours = ['#176B5B', '#E8B75C', '#254C87', '#A52839', '#146344'];
    const pieces = Array.from({ length: 140 }, () => ({
      x: Math.random() * canvas.width, y: -20 - Math.random() * canvas.height * 0.4,
      vx: (Math.random() - 0.5) * 4, vy: 2 + Math.random() * 4, size: 5 + Math.random() * 6,
      spin: Math.random() * Math.PI, colour: colours[Math.floor(Math.random() * colours.length)],
    }));
    const started = performance.now();
    const frame = (now) => {
      context.clearRect(0, 0, canvas.width, canvas.height);
      pieces.forEach((piece) => {
        piece.x += piece.vx; piece.y += piece.vy; piece.vy += 0.05; piece.spin += 0.1;
        context.save();
        context.translate(piece.x, piece.y);
        context.rotate(piece.spin);
        context.fillStyle = piece.colour;
        context.fillRect(-piece.size / 2, -piece.size / 4, piece.size, piece.size / 2);
        context.restore();
      });
      if (now - started < 3200) window.requestAnimationFrame(frame); else canvas.remove();
    };
    window.requestAnimationFrame(frame);
  };

  const countUp = (node, target, total) => {
    if (reduceMotion) { node.textContent = `${target} / ${total}`; return; }
    const started = performance.now();
    const step = (now) => {
      const progress = Math.min(1, (now - started) / 900);
      node.textContent = `${Math.round(target * (1 - Math.pow(1 - progress, 3)))} / ${total}`;
      if (progress < 1) window.requestAnimationFrame(step);
    };
    window.requestAnimationFrame(step);
  };

  // --- Interactive quiz ---
  const quiz = (root) => {
    const questions = Array.from(root.querySelectorAll('.ai-question'));
    if (!questions.length) return;
    root.classList.add('ai-js');
    const bar = el('div', { class: 'ai-score' });
    const label = el('span', {}, `Score 0 / ${questions.length}`);
    const progress = el('div', { class: 'ai-progress', role: 'progressbar', 'aria-valuemin': '0',
      'aria-valuemax': String(questions.length), 'aria-valuenow': '0', 'aria-label': 'Questions answered' });
    const fill = el('span');
    progress.appendChild(fill);
    bar.append(label, progress);
    root.prepend(bar);
    // Optional timer (owner's choice), never saved.
    const timer = el('div', { class: 'ai-timer' });
    const choice = el('select');
    [['0', 'Off'], ['10', '10 minutes'], ['20', '20 minutes'], ['30', '30 minutes']]
      .forEach(([value, text]) => choice.appendChild(el('option', { value }, text)));
    const timerLabel = el('label', {}, 'Timer');
    timerLabel.appendChild(choice);
    const clock = el('span', { class: 'ai-clock', role: 'timer' });
    timer.append(timerLabel, clock);
    bar.after(timer);
    let deadline = 0;
    let tick = 0;
    const final = el('div', { class: 'ai-final', hidden: '' });
    root.appendChild(final);
    let answered = 0;
    let score = 0;
    // Mistake bank form: shown when finished, wrong ones ticked.
    const save = document.querySelector('[data-ai-mistakes]');
    if (save) save.hidden = true;
    const offerSave = () => {
      if (!save) return;
      const boxes = save.querySelectorAll('input[name="question"]');
      let wrong = 0;
      questions.forEach((question, index) => {
        const missed = question.querySelector('.ai-feedback').dataset.state === 'wrong';
        if (boxes[index]) boxes[index].checked = missed;
        wrong += missed ? 1 : 0;
      });
      save.hidden = !wrong;
      const text = save.querySelector('[data-ai-mistakes-text]');
      if (text) text.textContent = `You got ${wrong} wrong (ticked below). Save them to your Mistake bank to revise later.`;
    };

    const stopTimer = () => { window.clearInterval(tick); tick = 0; clock.textContent = ''; clock.removeAttribute('data-low'); };
    const startTimer = () => {
      stopTimer();
      const seconds = Number(choice.value) * 60;
      if (!seconds || answered === questions.length) return;
      deadline = Date.now() + seconds * 1000;
      const show = () => {
        const left = Math.max(0, Math.ceil((deadline - Date.now()) / 1000));
        clock.textContent = `Time left ${Math.floor(left / 60)}:${String(left % 60).padStart(2, '0')}`;
        clock.toggleAttribute('data-low', left <= 60); // the last minute turns red
        if (!left) timeUp();
      };
      show();
      tick = window.setInterval(show, 250);
    };
    let timedOut = false;
    const timeUp = () => {
      stopTimer();
      timedOut = true;
      questions.forEach((question) => {
        const buttons = Array.from(question.querySelectorAll('.ai-option'));
        if (buttons.some((option) => option.disabled)) return;
        const correct = Number(question.dataset.correct);
        buttons.forEach((option) => { option.disabled = true; });
        buttons[correct].dataset.state = 'right';
        const feedback = question.querySelector('.ai-feedback');
        feedback.dataset.state = 'wrong';
        feedback.textContent = `Time's up. The answer is ${'ABCD'[correct]}.`;
        answered += 1;
      });
      update();
      finish();
    };
    choice.addEventListener('change', startTimer);

    const finish = () => {
      stopTimer();
      final.replaceChildren();
      const number = el('strong');
      // Score ring and breakdown (owner's choice).
      const ring = el('div', { class: 'ai-ring', role: 'img', 'aria-label': `${score} of ${questions.length} correct` });
      ring.style.setProperty('--p', String(Math.round(score / questions.length * 100)));
      ring.appendChild(number);
      const pills = el('ul', { class: 'ai-pills' });
      pills.append(el('li', { class: 'is-right' }, `Correct ${score}`), el('li', { class: 'is-review' }, `Needs Review ${questions.length - score}`));
      if (root.dataset.saved) pills.appendChild(el('li', { class: 'is-saved' }, `Saved to Mistake Bank ${root.dataset.saved}`));
      final.append(el('p', {}, timedOut ? "Time's up" : 'Quiz complete'), ring, pills,
        el('p', {}, score === questions.length ? 'Perfect score. Brilliant work!' :
          score >= questions.length / 2 ? 'Good effort. Review the ones you missed.' : 'Keep practising. Read the reasons and try again.'));
      const again = el('button', { class: 'button', type: 'button' }, 'Try again');
      again.addEventListener('click', reset);
      final.appendChild(again);
      final.hidden = false;
      offerSave();
      final.dispatchEvent(new CustomEvent('ucc:quiz-finished', { bubbles: true, detail: { score, total: questions.length } }));
      animate(final, [{ opacity: 0, transform: 'scale(.94)' }, { opacity: 1, transform: 'none' }], { duration: 450 });
      countUp(number, score, questions.length);
      announce(`Quiz complete. You scored ${score} out of ${questions.length}.`);
      if (score === questions.length) confetti();
      final.scrollIntoView({ behavior: reduceMotion ? 'auto' : 'smooth', block: 'center' });
    };

    const update = () => {
      label.textContent = `Score ${score} / ${questions.length}`;
      progress.setAttribute('aria-valuenow', String(answered));
      fill.style.width = `${(answered / questions.length) * 100}%`;
    };

    const choose = (question, button) => {
      const correct = Number(question.dataset.correct);
      const chosen = Number(button.dataset.index);
      const buttons = Array.from(question.querySelectorAll('.ai-option'));
      buttons.forEach((option) => { option.disabled = true; });
      buttons[correct].dataset.state = 'right';
      const right = chosen === correct;
      if (!right) button.dataset.state = 'wrong';
      const reason = question.querySelector('.ai-reason');
      const feedback = question.querySelector('.ai-feedback');
      feedback.dataset.state = right ? 'right' : 'wrong';
      feedback.textContent = (right ? 'Correct! ' : `Not quite. The answer is ${'ABCD'[correct]}. `) + (reason ? reason.textContent : '');
      animate(feedback, [{ opacity: 0, transform: 'translateY(-4px)' }, { opacity: 1, transform: 'none' }], { duration: 300 });
      if (!right) animate(button, [{ transform: 'translateX(0)' }, { transform: 'translateX(-6px)' }, { transform: 'translateX(6px)' }, { transform: 'translateX(0)' }], { duration: 300 });
      else animate(button, [{ transform: 'scale(1)' }, { transform: 'scale(1.03)' }, { transform: 'scale(1)' }], { duration: 300 });
      announce(feedback.textContent);
      answered += 1;
      if (right) score += 1;
      update();
      if (answered === questions.length) window.setTimeout(finish, reduceMotion ? 0 : 500);
    };

    questions.forEach((question) => {
      const details = question.querySelector('.ai-answer');
      if (details) details.hidden = true;
      question.querySelectorAll('.ai-options li').forEach((item) => {
        const index = Number(item.dataset.index);
        const button = el('button', { class: 'ai-option', type: 'button', 'data-index': String(index) });
        button.append(el('strong', {}, `${'ABCD'[index]}. `), document.createTextNode(item.textContent));
        button.addEventListener('click', () => choose(question, button));
        item.replaceChildren(button);
      });
      question.appendChild(el('p', { class: 'ai-feedback', 'aria-hidden': 'true' }));
    });

    function reset() {
      answered = 0;
      score = 0;
      questions.forEach((question) => {
        question.querySelectorAll('.ai-option').forEach((option) => { option.disabled = false; delete option.dataset.state; });
        const feedback = question.querySelector('.ai-feedback');
        feedback.textContent = '';
        delete feedback.dataset.state;
      });
      final.hidden = true;
      timedOut = false;
      if (save) save.hidden = true;
      update();
      startTimer();
      questions[0].scrollIntoView({ behavior: reduceMotion ? 'auto' : 'smooth', block: 'start' });
      const first = questions[0].querySelector('.ai-option');
      if (first) first.focus({ preventScroll: true });
    }
    update();
  };

  // --- Flashcard deck ---
  const cards = (list) => {
    const all = Array.from(list.querySelectorAll('.ai-card')).map((item) => ({
      front: item.querySelector('.ai-card-front').textContent.trim(),
      back: item.querySelector('.ai-card-back').textContent.trim(),
    }));
    if (!all.length) return;
    let deck = all.slice();
    let position = 0;
    const known = new Set();
    const review = new Set();
    const good = new Set();

    const root = el('div', { class: 'ai-deck', role: 'region', 'aria-label': 'Flashcard deck' });
    const flip = el('button', { class: 'ai-flip', type: 'button', 'aria-pressed': 'false' });
    const inner = el('span', { class: 'ai-flip-inner' });
    const front = el('span', { class: 'ai-face ai-face-front' });
    const back = el('span', { class: 'ai-face ai-face-back' });
    inner.append(front, back);
    flip.appendChild(inner);
    const count = el('p', { class: 'ai-deck-count', 'aria-live': 'polite' });
    const bar = el('div', { class: 'ai-progress ai-deck-progress', role: 'progressbar', 'aria-label': 'Card', 'aria-valuemin': '1' });
    const fill = el('span');
    bar.appendChild(fill);
    const piles = el('p', { class: 'ai-piles' });
    const button = (text, handler) => {
      const node = el('button', { class: 'button secondary', type: 'button' }, text);
      node.addEventListener('click', handler);
      return node;
    };
    const controls = el('div', { class: 'ai-deck-bar' });
    const marks = el('div', { class: 'ai-deck-bar' });

    const show = (direction = 0) => {
      const card = deck[position];
      flip.setAttribute('aria-pressed', 'false');
      flip.dataset.tone = String(position % 5); // a different card colour for each card
      front.textContent = card.front;
      back.textContent = card.back;
      // Long text: smaller font, so cards stay short on phones.
      front.classList.toggle('ai-face-long', card.front.length > 180);
      back.classList.toggle('ai-face-long', card.back.length > 180);
      flip.setAttribute('aria-label', `Card ${position + 1}: ${card.front}. Press to flip.`);
      count.textContent = `Card ${position + 1} of ${deck.length}`;
      bar.setAttribute('aria-valuemax', String(deck.length));
      bar.setAttribute('aria-valuenow', String(position + 1));
      fill.style.width = `${((position + 1) / deck.length) * 100}%`;
      piles.textContent = `Known ${known.size} · Review again ${review.size} · Good ${good.size}`;
      if (direction) animate(flip, [{ opacity: 0, transform: `translateX(${direction * 40}px)` }, { opacity: 1, transform: 'none' }], { duration: 320 });
    };
    const move = (step) => {
      position = (position + step + deck.length) % deck.length;
      show(step);
    };
    const mark = (set) => {
      const card = deck[position];
      [known, review, good].forEach((pile) => pile.delete(card.front));
      set.add(card.front);
      if (known.size === all.length) {
        announce('You know every card in this deck. Well done!');
        if (!reduceMotion) confetti();
      }
      move(1);
    };

    flip.addEventListener('click', () => {
      const turned = flip.getAttribute('aria-pressed') !== 'true';
      flip.setAttribute('aria-pressed', String(turned));
      announce(turned ? `Answer: ${deck[position].back}` : deck[position].front);
    });
    root.addEventListener('keydown', (event) => {
      if (event.key === 'ArrowRight') { move(1); event.preventDefault(); }
      if (event.key === 'ArrowLeft') { move(-1); event.preventDefault(); }
    });
    controls.append(button('← Previous', () => move(-1)), count, button('Next →', () => move(1)));
    // Hard: review pile. Mastered: known pile (owner's choice).
    const rates = el('div', { class: 'ai-rates' });
    [['hard', 'Hard', 'Review again', review], ['good', 'Good', 'Seen it', good], ['mastered', 'Mastered', 'I know it', known]]
      .forEach(([tone, name, hint, set]) => {
        const node = el('button', { class: `ai-rate is-${tone}`, type: 'button' });
        node.append(el('strong', {}, name), el('span', {}, hint));
        node.addEventListener('click', () => mark(set));
        rates.appendChild(node);
      });
    marks.append(button('Shuffle', () => {
        for (let i = deck.length - 1; i > 0; i -= 1) {
          const j = Math.floor(Math.random() * (i + 1));
          [deck[i], deck[j]] = [deck[j], deck[i]];
        }
        position = 0;
        show(1);
        announce('Deck shuffled.');
      }),
      button('Study review pile', () => {
        const pile = all.filter((card) => review.has(card.front));
        if (!pile.length) { announce('Your review pile is empty.'); return; }
        deck = pile;
        position = 0;
        show(1);
        announce(`Studying ${pile.length} cards from your review pile.`);
      }),
      button('All cards', () => { deck = all.slice(); position = 0; show(1); }));
    root.append(bar, flip, rates, controls, piles, marks);
    list.hidden = true;
    list.after(root);
    show();
  };

  // --- Copy result ---
  const copy = (actions) => {
    const source = document.getElementById('ai-result-text');
    if (!source) return;
    // Clipboard API on secure pages; otherwise fall back.
    const write = async (text) => {
      if (navigator.clipboard && window.isSecureContext) return navigator.clipboard.writeText(text);
      const area = el('textarea', { readonly: '', 'aria-hidden': 'true' });
      area.value = text;
      Object.assign(area.style, { position: 'fixed', top: '-1000px', opacity: '0' });
      document.body.appendChild(area);
      area.select();
      const copied = document.execCommand('copy');
      area.remove();
      if (!copied) throw new Error('copy failed');
      return undefined;
    };
    const status = el('span', { class: 'ai-copied', role: 'status' });
    const button = el('button', { class: 'button', type: 'button' }, 'Copy');
    button.addEventListener('click', async () => {
      try {
        await write(source.content.textContent);
        status.textContent = 'Copied';
        animate(status, [{ opacity: 0 }, { opacity: 1 }], { duration: 200 });
      } catch (error) {
        status.textContent = 'Copy failed. Use Download as text instead.';
      }
      window.setTimeout(() => { status.textContent = ''; }, 2500);
    });
    actions.prepend(button);
    actions.appendChild(status);
  };

  // After the browser's Back button, the confirm page is usable again (site.js restores only
  // the buttons it disabled itself).
  window.addEventListener('pageshow', () => {
    document.querySelectorAll('form[data-ai-send] button').forEach((button) => { button.disabled = false; });
    const wait = document.querySelector('[data-ai-wait]');
    if (wait) wait.hidden = true;
  });

  // Printouts show every quiz answer.
  window.addEventListener('beforeprint', () => {
    document.querySelectorAll('.ai-answer').forEach((details) => { details.hidden = false; details.open = true; });
  });

  const start = () => {
    document.querySelectorAll('[data-ai-quiz]').forEach(quiz);
    document.querySelectorAll('[data-ai-cards]').forEach(cards);
    document.querySelectorAll('[data-ai-actions]').forEach(copy);
    waitOnSend();
    reveal();
  };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();
})();
