import { describe, expect, it } from 'vitest';
import ptBR from './pt-BR.json';
import en from './en.json';
import i18n from './index';

describe('desktop translations', () => {
  it('keeps the same keys in both supported languages and defaults to pt-BR', () => {
    expect(Object.keys(en).sort()).toEqual(Object.keys(ptBR).sort());
    expect(Object.values(en).every((value) => value.trim())).toBe(true);
    expect(Object.values(ptBR).every((value) => value.trim())).toBe(true);
    expect(i18n.language).toBe('pt-BR');
  });

  it.each(['pt-BR', 'en'])('resolves execution phases without fallback in %s', (language) => {
    const phases = ['agent', 'diagnostic', 'implementation', 'internal_task', 'test_first', 'validation', 'pause'];
    const translate = i18n.getFixedT(language);

    for (const phase of phases) {
      const key = `control.phase.${phase}`;
      const resource = i18n.getResource(language, 'translation', key);
      expect(resource, key).toEqual(expect.stringMatching(/\S/));
      expect(translate(key), key).toBe(resource);
    }
  });
});
