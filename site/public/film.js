// The films of the pages. One plays only while it is on screen, and never for a visitor who asked for less motion. Its button stops it, or starts it.
const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;

for (const reel of document.querySelectorAll(".reel")) {
  const film = reel.querySelector("video"), button = reel.querySelector(".halt"), from = +film.dataset.from || 0, to = +film.dataset.to || 0; let wanted = !calm, seen = false, rest = 0;
  const want = (yes) => { wanted = yes; button.ariaPressed = String(!yes); button.ariaLabel = yes ? "Stop the film" : "Play the film"; };
  const go = () => {
    clearTimeout(rest); if (!wanted || !seen || document.hidden) return film.pause();
    if (to && (film.currentTime < from || film.currentTime >= to)) film.currentTime = from;
    film.play().catch((e) => { if (e.name === "NotAllowedError") want(false); });  // a phone that saves its battery
  };
  film.addEventListener("playing", () => film.classList.add("on"));  // until then, its picture
  // a passage ends on its picture, stays there a moment, and starts again
  if (to) film.addEventListener("timeupdate", () => { if (film.paused || film.currentTime < to) return; film.pause(); film.classList.remove("on"); rest = setTimeout(go, 2600); });
  button.onclick = () => { want(!wanted); go(); };
  want(wanted);
  new IntersectionObserver(([e]) => { seen = e.isIntersecting; go(); }, {rootMargin: "30% 0px"}).observe(reel);
  document.addEventListener("visibilitychange", go);
}
