// Serialize writes and coalesce rapid navigation so an older request cannot overwrite a newer page.
export function createProgressSaver(send, onStatus) {
  let pending = null,
    inFlight = null,
    timer = null,
    active = true,
    stopped = false;
  function status(value) {
    if (active) onStatus(value);
  }
  async function flush(keepalive = false) {
    clearTimeout(timer);
    if (inFlight) {
      const ok = await inFlight;
      if (ok && pending && !stopped) return flush(keepalive);
      return ok;
    }
    if (!pending || stopped) return;
    const current = pending;
    pending = null;
    status("saving");
    inFlight = send(current, keepalive)
      .then(() => {
        status(pending ? "pending" : "saved");
        return true;
      })
      .catch((error) => {
        if (!pending) pending = current;
        if ([401, 403, 404, 409].includes(error.status)) stopped = true;
        status(error.status === 409 ? "changed" : "error");
        // Retry explicitly; never spin or silently discard a failed write.
        return false;
      })
      .finally(() => {
        inFlight = null;
      });
    const ok = await inFlight;
    if (ok && pending && !stopped) return flush(keepalive);
    return ok;
  }
  return {
    enqueue(position) {
      if (stopped) return;
      pending = position;
      status("pending");
      clearTimeout(timer);
      timer = setTimeout(() => flush(), 1000);
    },
    retry() {
      stopped = false;
      return flush();
    },
    flush,
    close() {
      active = false;
      clearTimeout(timer);
      return flush(true);
    },
  };
}
