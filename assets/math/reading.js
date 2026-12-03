// The writer's TeX has already been isolated before Markdown. Load the local
// typesetter only for notes that need it; native MathML supplies accessible math.
(() => {
  const prose = document.querySelector('.blog-prose');
  const library = document.currentScript?.dataset.katex;
  if (!prose || !library) return;

  // Some versions of Kramdown emit non-executable math/tex script elements.
  for (const script of prose.querySelectorAll('script[type]')) {
    const type = script.type.trim();
    if (!/^math\/tex(?:\s*;\s*mode\s*=\s*display)?$/i.test(type)) continue;
    if (script.closest('code, pre')) continue;
    const span = document.createElement('span');
    span.className = 'reading-math';
    span.dataset.display = /display/i.test(type) ? 'block' : 'inline';
    span.textContent = script.textContent;
    script.replaceWith(span);
  }

  // Kramdown can emit literal MathJax delimiters for legacy note filenames
  // that its restricted include_relative reader cannot open.
  if (prose.hasAttribute('data-kramdown-delimiters')) {
    const walker = document.createTreeWalker(prose, NodeFilter.SHOW_TEXT);
    const nodes = [];
    while (walker.nextNode()) nodes.push(walker.currentNode);
    for (const node of nodes) {
      if (node.parentElement.closest('code, pre, script, style, textarea, math, .reading-math')) continue;
      const pattern = /\\\(([^]*?)\\\)|\\\[([^]*?)\\\]/g;
      const matches = Array.from(node.data.matchAll(pattern));
      if (!matches.length) continue;
      const fragment = document.createDocumentFragment();
      let offset = 0;
      for (const match of matches) {
        fragment.append(node.data.slice(offset, match.index));
        const span = document.createElement('span');
        span.className = 'reading-math';
        span.dataset.display = match[1] === undefined ? 'block' : 'inline';
        span.textContent = match[1] ?? match[2];
        fragment.append(span);
        offset = match.index + match[0].length;
      }
      fragment.append(node.data.slice(offset));
      node.replaceWith(fragment);
    }
  }

  const expressions = prose.querySelectorAll('.reading-math');
  if (!expressions.length) return;
  const libraryScript = document.createElement('script');
  libraryScript.src = library;
  libraryScript.onload = () => {
    for (const expression of expressions) {
      if (expression.closest('pre, code')) continue;
      try {
        window.katex.render(expression.textContent, expression, {
          displayMode: expression.dataset.display === 'block',
          output: 'mathml',
          trust: false,
          throwOnError: true,
          strict: 'ignore',
        });
      } catch {
        // Keep the exact, readable TeX if a command is unsupported.
      }
    }
  };
  document.head.append(libraryScript);
})();
