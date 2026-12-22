// Remembers where a reader stopped. It is kept only in their own browser and never sent to the website.
const bookmark = (() => {
  const key = 'fallen-aeons-place';
  function read() {
    try { const saved = JSON.parse(localStorage.getItem(key)); if (saved && saved.chapters) return saved; } catch {}
    return { last: null, chapters: {} };
  }
  function write(saved) { try { localStorage.setItem(key, JSON.stringify(saved)); } catch {} }
  return {
    placeIn(id) { return Number(read().chapters[id]?.at) || 0; },
    save(id, at, of, finished) {
      const saved = read();
      if (at > 0) saved.chapters[id] = { at, of }; else delete saved.chapters[id];
      saved.last = { id, finished };
      write(saved);
    },
    // Where "Continue" should lead: the chapter being read, or the next one if that was finished.
    next() {
      const saved = read(), links = [...document.querySelectorAll('a[data-chapter]')];
      const index = links.findIndex(link => link.dataset.chapter === saved.last?.id);
      if (index < 0) return null;
      const link = links[index + (saved.last.finished ? 1 : 0)];
      if (!link) return null;
      const place = saved.chapters[saved.last.id];
      const percent = place && !saved.last.finished ? Math.max(1, Math.min(99, Math.round(place.at / place.of * 100))) : 0;
      return { id: link.dataset.chapter, href: link.getAttribute('href'), name: link.dataset.title.split(' · ')[0], percent, isNew: saved.last.finished };
    }
  };
})();
const continueLink = document.getElementById('continue-reading');
const continueTo = continueLink && bookmark.next();
if (continueTo) {
  continueLink.href = continueTo.href;
  continueLink.textContent = continueTo.isNew ? `Read next: ${continueTo.name}` : `Continue ${continueTo.name}` + (continueTo.percent ? ` · ${continueTo.percent}%` : '');
  continueLink.hidden = false;
  document.getElementById('begin-reading').classList.remove('primary');
}
