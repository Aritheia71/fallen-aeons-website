const search = document.querySelector('#lore-search');
search?.addEventListener('input', () => {
  const term = search.value.toLowerCase().trim();
  document.querySelectorAll('.lore-group').forEach(group => {
    const categoryMatches = group.querySelector('summary').textContent.toLowerCase().includes(term);
    let any = false;
    group.querySelectorAll('a').forEach(link => {
      link.hidden = !(categoryMatches || link.textContent.toLowerCase().includes(term));
      if (!link.hidden) any = true;
    });
    group.hidden = !!term && !any && !categoryMatches;
    if (term && !group.hidden) group.open = true;
  });
});
let dirty = false;
document.querySelectorAll('.editor-form').forEach(form => {
  form.addEventListener('input', () => { dirty = true; const status = document.querySelector('#dirty-status'); if(status) status.textContent = 'Unsaved changes'; });
  form.addEventListener('submit', () => { dirty = false; });
});
window.addEventListener('beforeunload', event => { if(dirty) { event.preventDefault(); event.returnValue = ''; } });
const topButton = document.querySelector('#back-to-top');
if (topButton) {
  const update = () => { topButton.hidden = window.scrollY < 600; };
  window.addEventListener('scroll', update, { passive: true });
  topButton.addEventListener('click', () => window.scrollTo({ top: 0, behavior: 'instant' }));
  update();
}
document.querySelectorAll('form[data-confirm]').forEach(form => {
  form.addEventListener('submit', event => { if (!confirm(form.dataset.confirm)) event.preventDefault(); });
});
