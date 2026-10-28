const yard = document.querySelector('#build-zone');
const scene = document.querySelector('#construction-scene');
const status = document.querySelector('#build-status');
const boost = document.querySelector('#build-button');
const label = document.querySelector('#button-label');
const pause = document.querySelector('#motion-toggle');
const reset = document.querySelector('#reset-button');
const blocks = [...document.querySelectorAll('[data-block]')];
const progress = document.querySelector('#game-progress');
const progressFill = document.querySelector('#progress-fill');
const progressLabel = document.querySelector('#progress-label');
const scoreLabel = document.querySelector('#score');
const streakLabel = document.querySelector('#streak');
const reward = document.querySelector('#floating-reward');
const confetti = document.querySelector('#confetti');
const engineer = document.querySelector('#engineer');
const caption = document.querySelector('.scene-caption > span');
const t = text => window.EdurimaLocale.t(text);
let message = 'Our engineer needs a hand. Tap boost to place the first block.';
let captionText = '01 / LAY THE FOUNDATIONS';
let placed = 0;
let score = 0;
let streak = 1;
let lastBoost = 0;
let streakTimer;
let boostTimer;
let rewardTimer;
document.querySelector('#year').textContent = new Date().getFullYear();

function render() {
  progress.setAttribute('aria-valuenow', String(placed));
  progressFill.style.width = `${placed / 9 * 100}%`;
  progressLabel.textContent = `${placed} / 9 ${window.EdurimaLocale.language === 'ar' ? 'وحدات' : 'blocks'}`;
  scoreLabel.textContent = String(score).padStart(3, '0');
  streakLabel.textContent = `×${streak}`;
  label.textContent = t(placed === 9 ? 'Build another round' : 'Boost the build');
  caption.textContent = t(captionText);
  status.textContent = placed === 9 ? (window.EdurimaLocale.language === 'ar' ? `شكراً لمساهمتك! اكتمل البناء بنجاح. ${score} نقطة. هل ترغب في البدء مجدداً؟` : `Shukran, engineer! Mini build complete. ${score} points. Shall we go again?`) : t(message);
  const pauseText = t(yard.classList.contains('paused') ? 'Resume animation' : 'Pause animation');
  pause.setAttribute('aria-label', pauseText);
  pause.title = pauseText;
}

function restart() {
  clearTimeout(streakTimer);
  clearTimeout(boostTimer);
  clearTimeout(rewardTimer);
  placed = 0;
  score = 0;
  streak = 1;
  lastBoost = 0;
  blocks.forEach(block => block.classList.remove('built', 'dropping'));
  yard.classList.remove('complete', 'boosting');
  confetti.replaceChildren();
  reward.classList.remove('show');
  engineer.style.translate = '0px 0px';
  captionText = '01 / LAY THE FOUNDATIONS';
  message = 'Fresh blueprints. Fresh coffee. Ready for another build?';
  render();
}

function celebrate() {
  yard.classList.add('complete');
  captionText = 'MINI BUILD COMPLETE / NICE WORK, ENGINEER';
  render();
  const pieces = Array.from({ length: 32 }, (_, i) => {
    const piece = document.createElement('span');
    piece.style.left = `${(i * 31 + 7) % 100}%`;
    piece.style.animationDelay = `${i % 8 * .06}s`;
    piece.style.rotate = `${i * 19}deg`;
    return piece;
  });
  confetti.replaceChildren(...pieces);
}

boost.addEventListener('click', () => {
  if (placed === 9) {
    restart();
    return;
  }
  const now = performance.now();
  streak = lastBoost && now - lastBoost < 1800 ? Math.min(streak + 1, 3) : 1;
  lastBoost = now;
  const points = 25 * streak;
  score += points;
  const block = blocks[placed];
  block.classList.add('built', 'dropping');
  placed += 1;
  engineer.style.translate = `${Math.floor((placed - 1) / 3) * 196 + 60}px 0px`;
  yard.classList.add('boosting');
  reward.textContent = `+${points}${streak > 1 ? ` · ×${streak}` : ''}`;
  reward.classList.remove('show');
  // Restart the short visual reward for every tap, including rapid streaks.
  void reward.offsetWidth;
  reward.classList.add('show');
  render();
  clearTimeout(streakTimer);
  clearTimeout(boostTimer);
  clearTimeout(rewardTimer);
  streakTimer = setTimeout(() => { streak = 1; render(); }, 1800);
  boostTimer = setTimeout(() => yard.classList.remove('boosting'), 1100);
  rewardTimer = setTimeout(() => reward.classList.remove('show'), 900);
  const messages = [
    'First block placed. That’s how every big idea starts.',
    'Our engineer approves. Keep the coffee coming!',
    'Course foundations: done. Next stop, the workshops.',
    'Workshop walls going up. Room for all your questions.',
    'Nice work! Definitely adding “construction” to your skill set.',
    'Workshops assembled. Time to wire up the live labs.',
    'Labs taking shape. Permission to break things: granted.',
    'One more block. Our engineer is doing a little happy dance.'
  ];
  if (placed === 9) {
    celebrate();
  } else {
    message = messages[placed - 1];
    captionText = placed < 3 ? '01 / LAY THE FOUNDATIONS' : placed < 6 ? '02 / ASSEMBLE THE WORKSHOPS' : '03 / CONNECT THE LABS';
    render();
  }
});
reset.addEventListener('click', restart);
pause.addEventListener('click', () => {
  const paused = yard.classList.toggle('paused');
  document.body?.classList.toggle('motion-paused', paused);
  pause.setAttribute('aria-pressed', String(paused));
  render();
  pause.textContent = paused ? '▶' : 'Ⅱ';
});

document.addEventListener('edurima:languagechange', render);
render();
