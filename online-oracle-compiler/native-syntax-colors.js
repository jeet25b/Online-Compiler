/* Keep C/C++ syntax colors visible even if Monaco's theme token mapping changes. */
(() => {
  'use strict';
  const root = document.querySelector('.native-ide');
  if (!root) return;
  let decorateTimer = 0;

  function decorate(editor) {
    const model = editor?.getModel();
    if (!model || !window.monaco?.editor) return;
    const decorations = [];
    monaco.editor.tokenize(model.getValue(), model.getLanguageId()).forEach((tokens, row) => {
      const line = model.getLineContent(row + 1);
      tokens.forEach((token, index) => {
        const rawType = String(token.type || '').toLowerCase();
        const start = token.offset;
        const nextOffset = tokens[index + 1]?.offset ?? line.length;
        const tokenText = line.slice(start, nextOffset).trimEnd();
        const end = start + tokenText.length;
        if (end <= start) return;

        let category = '';
        if (rawType.includes('directive') || rawType === 'metatag') category = 'directive';
        else if (rawType.startsWith('keyword')) category = 'keyword';
        else if (rawType.startsWith('type')) category = 'type';
        else if (rawType.startsWith('string')) category = 'string';
        else if (rawType.startsWith('number')) category = 'number';
        else if (rawType.startsWith('comment')) category = 'comment';
        else if (rawType.startsWith('identifier') || rawType.startsWith('predefined')) {
          category = /^\s*\(/.test(line.slice(end)) ? 'function' : 'identifier';
        }
        if (!category) return;
        decorations.push({
          range: new monaco.Range(row + 1, start + 1, row + 1, end + 1),
          options: { inlineClassName: `native-syntax-${category}` },
        });
      });
    });
    editor.__syntaxColorDecorations = editor.deltaDecorations(editor.__syntaxColorDecorations || [], decorations);
  }

  root.addEventListener('native-editor-ready', () => {
    const editor = root.nativeCompiler?.editor;
    if (!editor) return;
    const schedule = () => {
      clearTimeout(decorateTimer);
      decorateTimer = setTimeout(() => decorate(editor), 90);
    };
    decorate(editor);
    editor.onDidChangeModelContent(schedule);
  });
})();
