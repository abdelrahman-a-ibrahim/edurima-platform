const button = document.querySelector('#build-button');
const buttonLabel = document.querySelector('#button-label');
const terminal = document.querySelector('#terminal-output');
const workshop = document.querySelector('#workshop');
const caption = document.querySelector('#scene-caption');
const motionToggle = document.querySelector('#motion-toggle');
let building = false;
document.querySelector('#year').textContent = new Date().getFullYear();

const delay = (ms) => new Promise(resolve => setTimeout(resolve, ms));
button.addEventListener('click', async () => {
  if (building) return;
  building = true;
  button.disabled = true;
  buttonLabel.textContent = 'Building…';
  workshop.classList.add('running');
  const steps = [
    ['✓ Curiosity installed. No prerequisites required.', 'Laying the foundations…'],
    ['✓ Courses stacked. Questions encouraged.', 'Making room for the big questions.'],
    ['✓ Labs connected. Permission to break things.', 'A little trial. A little error.'],
    ['↳ One more coffee. Then back to building.', 'Even robots need a coffee break.'],
    ['✓ Demo build complete. The real thing is coming.', 'You helped. Our engineer says shukran!']
  ];
  for (const [output, label] of steps) {
    terminal.textContent = output;
    caption.textContent = label;
    await delay(1500);
  }
  workshop.classList.remove('running');
  buttonLabel.textContent = 'Build it again';
  button.disabled = false;
  building = false;
});

motionToggle.addEventListener('click', () => {
  const paused = workshop.classList.toggle('paused');
  motionToggle.setAttribute('aria-pressed', String(paused));
  motionToggle.setAttribute('aria-label', paused ? 'Resume ambient animation' : 'Pause ambient animation');
  motionToggle.textContent = paused ? '▶' : 'Ⅱ';
});
