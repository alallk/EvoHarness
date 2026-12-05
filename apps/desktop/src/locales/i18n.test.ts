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
});
