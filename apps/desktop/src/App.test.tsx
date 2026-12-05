import { renderToStaticMarkup } from 'react-dom/server';
import { expect, it } from 'vitest';
import { App } from './App';

it('renderiza o título da janela inicial', () => {
  expect(renderToStaticMarkup(<App />)).toContain('<h1>EvoHarness Desktop</h1>');
});
