(() => {
  const page = document.querySelector("[data-auto-scroll-speed]");
  const pixelsPerSecond = Number(page?.dataset.autoScrollSpeed);
  if (!Number.isFinite(pixelsPerSecond) || pixelsPerSecond <= 0) {
    return;
  }

  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    return;
  }

  let direction = 1;
  let previousTime;

  document.documentElement.style.scrollBehavior = "auto";

  function scroll(time) {
    if (previousTime !== undefined) {
      const elapsed = Math.min(time - previousTime, 100);
      const maxScroll = document.documentElement.scrollHeight - window.innerHeight;
      if (maxScroll > 0) {
        const nextScroll = window.scrollY + direction * pixelsPerSecond * elapsed / 1000;

        if (nextScroll >= maxScroll - 1) {
          window.scrollTo(0, maxScroll);
          direction = -1;
        } else if (nextScroll <= 0) {
          window.scrollTo(0, 0);
          direction = 1;
        } else {
          window.scrollTo(0, nextScroll);
        }
      }
    }

    previousTime = time;
    window.requestAnimationFrame(scroll);
  }

  window.requestAnimationFrame(scroll);
})();
