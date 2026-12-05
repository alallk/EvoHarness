import { $, expect } from '@wdio/globals';

describe('Janela inicial', () => {
  it('mostra o frontend local do EvoHarness Desktop', async () => {
    await expect($('main h1')).toHaveText('EvoHarness Desktop');
  });
});
