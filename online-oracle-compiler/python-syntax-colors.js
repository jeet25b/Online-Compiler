/* Reapply Python token colors after Monaco finishes its initial tokenization. */
(() => {
  'use strict';
  const root = document.querySelector('.python-workspace');
  if (!root) return;

  let refreshTimer = 0;
  function colorTokens() {
    const editor = root.nativeCompiler?.editor;
    const model = editor?.getModel();
    if (!model || model.getLanguageId() !== 'python' || !window.monaco?.editor) return;

    const decorations = [];
    monaco.editor.tokenize(model.getValue(), 'python').forEach((tokens, lineNumber) => {
      const line = model.getLineContent(lineNumber + 1);
      tokens.forEach((token, index) => {
        const type = String(token.type || '').split('.')[0].toLowerCase();
        const start = token.offset;
        const end = tokens[index + 1]?.offset ?? line.length;
        if (end <= start) return;

        let category = '';
        if (type === 'keyword') category = 'reserved-keyword';
        else if (type === 'string') category = 'syntax-string';
        else if (type === 'number') category = 'syntax-number';
        else if (type === 'comment') category = 'syntax-comment';
        else if (type === 'identifier') {
          const text = line.slice(start, end).trimEnd();
          category = /^\s*\(/.test(line.slice(start + text.length)) ? 'syntax-function' : 'syntax-identifier';
        }
        if (!category) return;

        decorations.push({
          range: new monaco.Range(lineNumber + 1, start + 1, lineNumber + 1, end + 1),
          options: { inlineClassName: `code-${category}` },
        });
      });
    });

    editor.__keywordDecorations = editor.deltaDecorations(editor.__keywordDecorations || [], decorations);
  }

  function refreshAfterTokenization() {
    [0, 80, 250, 700].forEach(delay => setTimeout(colorTokens, delay));
  }

  root.addEventListener('native-editor-ready', () => {
    const editor = root.nativeCompiler?.editor;
    if (!editor) return;
    refreshAfterTokenization();
    editor.onDidChangeModelContent(() => {
      clearTimeout(refreshTimer);
      refreshTimer = setTimeout(colorTokens, 100);
    });
    document.addEventListener('ooc-theme-change', refreshAfterTokenization);
  });
})();
