const asset = path => new URL(path, import.meta.url).href;
let libraryPromise;

function loadLibrary() {
  if (!libraryPromise) {
    libraryPromise = import('./vendor/pdf.min.mjs').then(library => {
      library.GlobalWorkerOptions.workerSrc = asset('./vendor/pdf.worker.min.mjs');
      return library;
    }).catch(error => {
      libraryPromise = undefined;
      throw error;
    });
  }
  return libraryPromise;
}

function retryButton(label, action) {
  const button = document.createElement('button');
  button.type = 'button';
  button.className = 'paper-preview-retry';
  button.textContent = label;
  button.addEventListener('click', action, { once: true });
  return button;
}

function rasterize(page, cssWidth, pixelRatio) {
  const base = page.getViewport({ scale: 1 });
  // Keep very large drawings and long, narrow pages within mobile canvas limits.
  const scale = Math.min(
    cssWidth * pixelRatio / base.width,
    Math.sqrt(5_000_000 / (base.width * base.height)),
    8192 / Math.max(base.width, base.height)
  );
  const viewport = page.getViewport({ scale });
  const canvas = document.createElement('canvas');
  canvas.width = Math.max(1, Math.ceil(viewport.width));
  canvas.height = Math.max(1, Math.ceil(viewport.height));
  const task = page.render({ canvas, canvasContext: canvas.getContext('2d'), viewport });
  return { task, canvas };
}

function displayCanvas(target, image) {
  target.width = image.width;
  target.height = image.height;
  target.getContext('2d').drawImage(image, 0, 0);
  image.width = image.height = 0;
}

function initialize(root) {
  const element = role => root.querySelector('[data-preview-' + role + ']');
  const openButton = element('open');
  const cover = element('cover');
  const status = element('status');
  const dialog = element('dialog');
  const closeButton = element('close');
  const previous = element('prev');
  const next = element('next');
  const count = element('count');
  const pageCanvas = element('page');
  const scroll = element('scroll');
  if (![openButton, cover, status, dialog, closeButton, previous, next, count, pageCanvas, scroll].every(Boolean)) return;

  let pdf;
  let requestedPage = 1;
  let displayedPage = 0;
  let displayedWidth = 0;
  let generation = 0;
  let rendering;
  let retryPage;
  let resizeFrame = 0;

  async function loadCover() {
    root.dataset.state = 'loading';
    status.textContent = 'Loading paper preview…';
    openButton.disabled = true;
    let loading;
    try {
      // The template supplies only the published URL. No parameters or private
      // draft endpoints participate in the preview.
      const url = new URL(root.dataset.pdfUrl, document.baseURI);
      if (!['https:', 'http:'].includes(url.protocol) || url.username || url.password) {
        throw new Error('Invalid public PDF URL');
      }
      const [library, bytes] = await Promise.all([
        loadLibrary(),
        fetch(url, { credentials: 'omit', referrerPolicy: 'no-referrer' }).then(response => {
          if (!response.ok) throw new Error('Unable to read the PDF');
          return response.arrayBuffer();
        })
      ]);
      loading = library.getDocument({
        data: new Uint8Array(bytes),
        isEvalSupported: false,
        cMapUrl: asset('./vendor/cmaps/'),
        cMapPacked: true,
        standardFontDataUrl: asset('./vendor/standard_fonts/'),
        wasmUrl: asset('./vendor/wasm/'),
        iccUrl: asset('./vendor/iccs/')
      });
      const loaded = await loading.promise;
      const first = await loaded.getPage(1);
      const width = Math.min(720, Math.max(360, root.clientWidth));
      const { task, canvas } = rasterize(first, width, Math.min(2, window.devicePixelRatio || 1));
      await task.promise;
      displayCanvas(cover, canvas);
      pdf = loaded;
      status.textContent = '';
      root.dataset.state = 'ready';
      openButton.disabled = false;
    } catch {
      if (loading) await loading.destroy().catch(() => {});
      root.dataset.state = 'error';
      status.textContent = 'Preview unavailable. You can still open the PDF. ';
      status.append(retryButton('Retry preview', loadCover));
    }
  }

  function renderWidth() {
    const style = getComputedStyle(scroll);
    return Math.max(1, Math.floor(scroll.clientWidth
      - (parseFloat(style.paddingLeft) || 0) - (parseFloat(style.paddingRight) || 0)));
  }

  function cancelPage() {
    generation++;
    rendering?.cancel();
    rendering = undefined;
    retryPage?.remove();
    retryPage = undefined;
    scroll.removeAttribute('aria-busy');
  }

  async function showPage(number) {
    if (!pdf || !dialog.open) return;
    const pageNumber = Math.min(pdf.numPages, Math.max(1, number));
    const width = renderWidth();
    cancelPage();
    const current = generation;
    requestedPage = pageNumber;
    previous.disabled = pageNumber === 1;
    next.disabled = pageNumber === pdf.numPages;
    const label = 'Page ' + pageNumber + ' of ' + pdf.numPages;
    if (displayedPage === pageNumber && displayedWidth === width) {
      count.textContent = label;
      return;
    }
    count.textContent = 'Loading page ' + pageNumber + ' of ' + pdf.numPages + '…';
    scroll.setAttribute('aria-busy', 'true');
    let scratch;
    try {
      const page = await pdf.getPage(pageNumber);
      if (current !== generation) return;
      const { task, canvas } = rasterize(page, width, Math.min(2, window.devicePixelRatio || 1));
      rendering = task;
      scratch = canvas;
      await task.promise;
      if (current !== generation) return;
      displayCanvas(pageCanvas, canvas);
      pageCanvas.style.width = width + 'px';
      pageCanvas.style.height = 'auto';
      pageCanvas.setAttribute('aria-label', label);
      if (displayedPage !== pageNumber) scroll.scrollTop = 0;
      displayedPage = pageNumber;
      displayedWidth = width;
      count.textContent = label;
    } catch {
      if (current !== generation) return;
      count.textContent = 'Page ' + pageNumber + ' could not be displayed.';
      retryPage = retryButton('Retry page', () => showPage(pageNumber));
      count.after(retryPage);
    } finally {
      if (scratch) scratch.width = scratch.height = 0;
      if (current === generation) {
        rendering = undefined;
        scroll.removeAttribute('aria-busy');
      }
    }
  }

  openButton.addEventListener('click', () => {
    if (!pdf || dialog.open) return;
    if (!dialog.showModal) {
      window.open(root.dataset.pdfUrl, '_blank', 'noopener,noreferrer');
      return;
    }
    dialog.showModal();
    closeButton.focus({ preventScroll: true });
    showPage(requestedPage);
  });
  closeButton.addEventListener('click', event => {
    event.preventDefault();
    dialog.close();
  });
  dialog.addEventListener('close', () => {
    if (dialog.open) return;
    cancelPage();
    openButton.focus({ preventScroll: true });
  });
  previous.addEventListener('click', () => showPage(requestedPage - 1));
  next.addEventListener('click', () => showPage(requestedPage + 1));
  dialog.addEventListener('keydown', event => {
    if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
    if (event.target.closest('input, select, textarea, [contenteditable="true"]')) return;
    const pages = { ArrowLeft: requestedPage - 1, ArrowRight: requestedPage + 1, Home: 1, End: pdf.numPages };
    if (!Object.hasOwn(pages, event.key)) return;
    event.preventDefault();
    showPage(pages[event.key]);
  });

  // The native scrollbar can appear after the initial render. Only a width
  // change warrants repainting; scrolling through a tall page keeps its place.
  let lastObservedWidth = 0;
  const resized = () => {
    if (!dialog.open) return;
    const width = renderWidth();
    if (width === lastObservedWidth) return;
    lastObservedWidth = width;
    cancelAnimationFrame(resizeFrame);
    resizeFrame = requestAnimationFrame(() => showPage(requestedPage));
  };
  if (typeof ResizeObserver === 'function') new ResizeObserver(resized).observe(scroll);
  else window.addEventListener('resize', resized);

  loadCover();
}

document.querySelectorAll('.paper-preview[data-pdf-url]').forEach(initialize);
