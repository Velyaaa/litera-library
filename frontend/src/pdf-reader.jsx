import React, { useEffect, useRef, useState } from "react";
import { getDocument, GlobalWorkerOptions, TextLayer } from "pdfjs-dist";
import workerUrl from "pdfjs-dist/build/pdf.worker.min.mjs?url";
import "pdfjs-dist/web/pdf_viewer.css";
import { ErrorState, Loading } from "./shared";

GlobalWorkerOptions.workerSrc = workerUrl;

export default function PdfReader({
  url,
  initial,
  target,
  controls,
  zoom,
  onLocation,
  onOutline,
  onLoading,
}) {
  const container = useRef(null),
    canvas = useRef(null),
    textLayer = useRef(null),
    renderTask = useRef(null);
  const onLocationRef = useRef(onLocation),
    onOutlineRef = useRef(onOutline);
  onLocationRef.current = onLocation;
  onOutlineRef.current = onOutline;
  const [pdf, setPdf] = useState(null),
    [page, setPage] = useState(initial?.page || 1);
  const [attempt, setAttempt] = useState(0);
  const [width, setWidth] = useState(700),
    [error, setError] = useState(null),
    [busy, setBusy] = useState(true);
  useEffect(() => {
    onLoading?.(busy);
  }, [busy]);

  useEffect(() => {
    const observer = new ResizeObserver((entries) =>
      setWidth(Math.max(220, entries[0].contentRect.width - 40)),
    );
    observer.observe(container.current);
    return () => observer.disconnect();
  }, []);
  useEffect(() => {
    let active = true;
    setPdf(null);
    setBusy(true);
    setError(null);
    const task = getDocument({
      url,
      cMapUrl: "/pdfjs/cmaps/",
      cMapPacked: true,
      standardFontDataUrl: "/pdfjs/standard_fonts/",
      wasmUrl: "/pdfjs/wasm/",
      isEvalSupported: false,
      enableXfa: false,
      disableAutoFetch: true,
      disableStream: true,
    });
    task.promise
      .then(async (document) => {
        if (!active) return;
        setPdf(document);
        setPage((value) => Math.min(value, document.numPages));
        const outline = await document.getOutline().catch(() => []);
        async function flatten(items, depth = 0) {
          const result = [];
          for (const item of items || []) {
            let destination =
              typeof item.dest === "string"
                ? await document.getDestination(item.dest)
                : item.dest;
            let number;
            try {
              number =
                destination?.[0] && typeof destination[0] === "object"
                  ? (await document.getPageIndex(destination[0])) + 1
                  : Number.isInteger(destination?.[0])
                    ? destination[0] + 1
                    : null;
            } catch {}
            if (number)
              result.push({ label: item.title, target: number, depth });
            if (depth < 3)
              result.push(...(await flatten(item.items, depth + 1)));
          }
          return result;
        }
        if (active) onOutlineRef.current(await flatten(outline));
      })
      .catch(() => {
        if (active) {
          setError(
            "Не вдалося відкрити PDF. Спробуйте завантажити книгу повторно.",
          );
          setBusy(false);
        }
      });
    return () => {
      active = false;
      renderTask.current?.cancel();
      task.destroy();
    };
  }, [url, attempt]);
  useEffect(() => {
    if (pdf && target?.page)
      setPage(Math.min(Math.max(1, target.page), pdf.numPages));
  }, [target, pdf]);
  useEffect(() => {
    controls.current = {
      next: () => setPage((value) => Math.min(pdf?.numPages || 1, value + 1)),
      previous: () => setPage((value) => Math.max(1, value - 1)),
      go: (value) =>
        setPage(Math.min(Math.max(1, Number(value) || 1), pdf?.numPages || 1)),
      outline: (value) => setPage(value),
    };
    return () => {
      controls.current = null;
    };
  }, [pdf]);
  useEffect(() => {
    if (!pdf) return;
    let active = true,
      layer;
    setBusy(true);
    setError(null);
    async function render() {
      try {
        if (renderTask.current)
          await renderTask.current.promise.catch(() => {});
        const documentPage = await pdf.getPage(Math.min(page, pdf.numPages));
        if (!active) return;
        const base = documentPage.getViewport({ scale: 1 });
        const viewport = documentPage.getViewport({
          scale: (width / base.width) * zoom,
        });
        const ratio = Math.min(
          devicePixelRatio || 1,
          2,
          Math.sqrt(16000000 / (viewport.width * viewport.height)),
        );
        const surface = canvas.current;
        surface.width = Math.floor(viewport.width * ratio);
        surface.height = Math.floor(viewport.height * ratio);
        surface.style.width = viewport.width + "px";
        surface.style.height = viewport.height + "px";
        const wrapper = textLayer.current;
        wrapper.replaceChildren();
        wrapper.style.setProperty("--scale-factor", viewport.scale);
        wrapper.style.setProperty("--total-scale-factor", viewport.scale);
        wrapper.style.setProperty("--scale-round-x", "1px");
        wrapper.style.setProperty("--scale-round-y", "1px");
        renderTask.current = documentPage.render({
          canvasContext: surface.getContext("2d"),
          viewport,
          transform: ratio === 1 ? null : [ratio, 0, 0, ratio, 0, 0],
        });
        await renderTask.current.promise;
        if (!active) return;
        layer = new TextLayer({
          textContentSource: await documentPage.getTextContent(),
          container: wrapper,
          viewport,
        });
        await layer.render();
        if (!active) return;
        onLocationRef.current({
          format: "PDF",
          page,
          total_pages: pdf.numPages,
          percent:
            pdf.numPages <= 1 ? 100 : ((page - 1) / (pdf.numPages - 1)) * 100,
          label: `Сторінка ${page}`,
          canPrevious: page > 1,
          canNext: page < pdf.numPages,
        });
        container.current.scrollTop = 0;
        setBusy(false);
      } catch (error) {
        if (
          active &&
          error.name !== "RenderingCancelledException" &&
          error.name !== "AbortException"
        ) {
          setError(
            "Не вдалося відобразити сторінку PDF. Спробуйте іншу сторінку або відкрийте книгу знову.",
          );
          setBusy(false);
        }
      }
    }
    render();
    return () => {
      active = false;
      renderTask.current?.cancel();
      layer?.cancel();
    };
  }, [pdf, page, width, zoom]);
  return (
    <div className="pdf-scroll" ref={container} aria-busy={busy}>
      {busy && (
        <div className="reader-loading">
          <Loading />
        </div>
      )}
      {error && (
        <ErrorState
          message={error}
          retry={() => setAttempt((value) => value + 1)}
        />
      )}
      <div
        className="pdf-sheet"
        aria-label={`Сторінка ${page}`}
        style={{ visibility: pdf && !error ? "visible" : "hidden" }}
      >
        <canvas ref={canvas} role="img" aria-label={`PDF, сторінка ${page}`} />
        <div className="textLayer" ref={textLayer} />
      </div>
    </div>
  );
}
