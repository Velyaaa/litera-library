import React, { useEffect, useRef, useState } from "react";
import ePub from "epubjs";
import { ErrorState, Loading } from "./shared";

const themes = {
  light: {
    body: { color: "#28332e", background: "#fff" },
    a: { color: "#36785a" },
  },
  sepia: {
    body: { color: "#514330", background: "#f4ecd9" },
    a: { color: "#7d653e" },
  },
  dark: {
    body: { color: "#d8e0d8", background: "#202923" },
    a: { color: "#9fc9ac" },
  },
};

export default function EpubReader({
  url,
  initial,
  target,
  controls,
  fontSize,
  theme,
  onLocation,
  onOutline,
  onLoading,
}) {
  const area = useRef(null),
    instance = useRef(null),
    current = useRef(null),
    settings = useRef({ fontSize, theme });
  const callbacks = useRef({ onLocation, onOutline });
  callbacks.current = { onLocation, onOutline };
  settings.current = { fontSize, theme };
  const [error, setError] = useState(null),
    [busy, setBusy] = useState(true);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    onLoading?.(busy);
  }, [busy]);
  useEffect(() => {
    let active = true,
      book,
      rendition,
      observer;
    const controller = new AbortController();
    async function open() {
      setBusy(true);
      setError(null);
      try {
        const response = await fetch(url, { signal: controller.signal });
        if (!response.ok)
          throw new Error(
            "Книга тимчасово недоступна. Спробуйте відкрити її знову.",
          );
        const data = await response.arrayBuffer();
        if (!active) return;
        book = ePub({ replacements: "blobUrl" });
        await book.open(data, "binary");
        await book.ready;
        if (!active) return;
        rendition = book.renderTo(area.current, {
          width: "100%",
          height: "100%",
          spread: "none",
          flow: "paginated",
          allowScriptedContent: false,
          allowPopups: false,
        });
        instance.current = { book, rendition };
        rendition.hooks.content.register((contents) => {
          const frame = contents.document.defaultView?.frameElement;
          if (frame) frame.title = "Вміст книги EPUB";
        });
        let previousSize = "";
        observer = new ResizeObserver((entries) => {
          const { width, height } = entries[0].contentRect;
          const size = `${Math.floor(width)}x${Math.floor(height)}`;
          if (active && width > 100 && height > 100 && size !== previousSize) {
            previousSize = size;
            rendition.resize(Math.floor(width), Math.floor(height));
          }
        });
        for (const [name, rules] of Object.entries(themes))
          rendition.themes.register(name, rules);
        rendition.themes.default({
          body: {
            "font-family": "Georgia, serif",
            "line-height": "1.8",
            padding: "0 12px",
          },
          img: { "max-width": "100%", height: "auto" },
          p: { "margin-bottom": "1em" },
        });
        rendition.themes.select(settings.current.theme);
        rendition.themes.fontSize(settings.current.fontSize + "%");
        function relocate(location) {
          if (!active || !location?.start?.cfi) return;
          current.current = location;
          const generated = book.locations.length() > 0;
          const percent = generated
            ? book.locations.percentageFromCfi(location.start.cfi) * 100
            : book.spine.length <= 1
              ? 0
              : (location.start.index / book.spine.length) * 100;
          callbacks.current.onLocation({
            format: "EPUB",
            cfi: location.start.cfi,
            percent: Math.min(
              100,
              Math.max(0, location.atEnd ? 100 : percent || 0),
            ),
            label: `Розділ ${location.start.index + 1} з ${book.spine.length}`,
            sectionPage: location.start.displayed.page,
            sectionPages: location.start.displayed.total,
            canPrevious: !location.atStart,
            canNext: !location.atEnd,
          });
          setBusy(false);
        }
        rendition.on("relocated", relocate);
        rendition.on("keydown", (event) => {
          if (event.key === "ArrowRight") {
            event.preventDefault();
            rendition.next().catch(() => {});
          }
          if (event.key === "ArrowLeft") {
            event.preventDefault();
            rendition.prev().catch(() => {});
          }
        });
        const navigation = await book.loaded.navigation;
        function flatten(items, depth = 0) {
          return (items || []).flatMap((item) => [
            ...(item.href && !/^(?:[a-z]+:|\/)/i.test(item.href)
              ? [{ label: item.label.trim(), target: item.href, depth }]
              : []),
            ...(depth < 3 ? flatten(item.subitems, depth + 1) : []),
          ]);
        }
        if (active) callbacks.current.onOutline(flatten(navigation.toc));
        const start = initial?.cfi;
        try {
          await rendition.display(start || undefined);
        } catch {
          await rendition.display();
        }
        if (!active) return;
        // The rendition manager exists only after the first display completes.
        observer.observe(area.current);
        setBusy(false);
        // Character-based locations keep progress stable as font size and screen width change.
        book.locations
          .generate(1600)
          .then(() => {
            if (active && current.current) relocate(current.current);
          })
          .catch(() => {});
      } catch (error) {
        if (active && error.name !== "AbortError") {
          setError(
            error.message || "Не вдалося відкрити EPUB. Перевірте файл книги.",
          );
          setBusy(false);
        }
      }
    }
    open();
    controls.current = {
      next: () =>
        instance.current?.rendition
          .next()
          .catch(() => setError("Не вдалося перейти до наступної сторінки.")),
      previous: () =>
        instance.current?.rendition
          .prev()
          .catch(() => setError("Не вдалося перейти до попередньої сторінки.")),
      outline: (href) =>
        instance.current?.rendition
          .display(href)
          .catch(() => setError("Розділ недоступний.")),
    };
    return () => {
      active = false;
      controller.abort();
      observer?.disconnect();
      controls.current = null;
      instance.current = null;
      rendition?.destroy();
      book?.destroy();
    };
  }, [url, attempt]);
  useEffect(() => {
    if (target?.cfi && instance.current)
      instance.current.rendition
        .display(target.cfi)
        .catch(() => setError("Закладка недоступна в цій версії книги."));
  }, [target]);
  useEffect(() => {
    if (!instance.current) return;
    const { rendition } = instance.current;
    rendition.themes.select(theme);
    rendition.themes.fontSize(fontSize + "%");
    if (current.current?.start?.cfi)
      rendition.display(current.current.start.cfi).catch(() => {});
  }, [fontSize, theme]);
  return (
    <div className="epub-stage">
      {busy && (
        <div className="reader-loading">
          <Loading />
        </div>
      )}
      {error && (
        <div className="reader-document-error">
          <ErrorState
            message={error}
            retry={() => setAttempt((value) => value + 1)}
          />
        </div>
      )}
      <div
        className="epub-area"
        ref={area}
        aria-label="Вміст книги EPUB"
        aria-busy={busy}
      />
    </div>
  );
}
