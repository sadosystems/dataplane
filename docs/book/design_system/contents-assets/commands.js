// Command icon geometry and feedback interval: https://rargo.rs/index.js
const icons = `<svg class="copy" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="9" y="9" width="12" height="12" rx="1"/><path d="M5 15H4a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v1"/></svg><svg class="check" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 6 9 17l-5-5"/></svg>`;
for (const row of document.querySelectorAll('.command')) {
  const label = row.querySelector('.cmd-text');
  const button = document.createElement('button');
  button.className = 'copy-cmd';
  button.type = 'button';
  button.innerHTML = icons;
  const name = 'Copy command: ' + label.textContent;
  function feedback(message) {
    button.title = message;
    button.setAttribute('aria-label', message);
  }
  feedback(name);
  let timer;
  button.addEventListener('click', async () => {
    clearTimeout(timer);
    try {
      await navigator.clipboard.writeText(label.textContent);
      button.classList.add('copied');
      feedback('Copied!');
    } catch {
      // Leave the command selected if the browser blocks clipboard access.
      const range = document.createRange();
      range.selectNodeContents(label);
      const selection = window.getSelection();
      selection.removeAllRanges();
      selection.addRange(range);
      feedback('Command selected. Use the browser copy command.');
    }
    timer = setTimeout(() => { button.classList.remove('copied'); feedback(name); }, 1400);
  });
  row.appendChild(button);
}
