const stage = document.querySelector('#brand-stage');
const status = document.querySelector('#build-status');
const boost = document.querySelector('#build-button');
const label = document.querySelector('#button-label');
const pause = document.querySelector('#motion-toggle');
document.querySelector('#year').textContent = new Date().getFullYear();
boost.addEventListener('click', () => {
  if (boost.disabled) return;
  boost.disabled = true;
  label.textContent = 'One extra shot of espresso…';
  status.textContent = 'Coffee acquired. Building enthusiasm: maximum.';
  stage.classList.add('boost');
  setTimeout(() => {
    stage.classList.remove('boost');
    status.textContent = 'Shukran! One step closer to your next chapter.';
    label.textContent = 'Another coffee?';
    boost.disabled = false;
  }, 4000);
});
pause.addEventListener('click', () => {
  const paused = stage.classList.toggle('paused');
  pause.setAttribute('aria-pressed', String(paused));
  pause.setAttribute('aria-label', paused ? 'Resume animation' : 'Pause animation');
  pause.textContent = paused ? '▶' : 'Ⅱ';
});
