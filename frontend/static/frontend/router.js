export function navigate(path, { replace = false } = {}) {
  const url = new URL(path, location.origin);
  if (url.origin !== location.origin) return;
  history[replace ? "replaceState" : "pushState"](
    {},
    "",
    url.pathname + url.search + url.hash,
  );
  window.dispatchEvent(new Event("routechange"));
}
