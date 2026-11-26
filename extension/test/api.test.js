const { Client, ApiError, normaliseVaultUrl, originPattern } = require('../src/lib/api');

function fakeFetch(status, body) {
  const calls = [];
  const fn = async (url, options) => {
    calls.push({ url, options });
    return { ok: status >= 200 && status < 300, status, json: async () => body };
  };
  fn.calls = calls;
  return fn;
}

describe('normaliseVaultUrl', () => {
  test.each([
    ['https://vault.example.com/', 'https://vault.example.com'],
    ['https://vault.example.com/en/user/api-tokens', 'https://vault.example.com'],
    ['vault.example.com', 'https://vault.example.com'],
    ['http://localhost:8000', 'http://localhost:8000'],
  ])('%s -> %s', (input, expected) => expect(normaliseVaultUrl(input)).toBe(expected));

  test('rejects empty input', () => expect(() => normaliseVaultUrl('  ')).toThrow());
  test('rejects other protocols', () => expect(() => normaliseVaultUrl('ftp://vault.example.com')).toThrow());

  test('permission pattern covers only the vault', () => {
    expect(originPattern('https://vault.example.com/en/')).toBe('https://vault.example.com/*');
  });
});

describe('Client', () => {
  test('sends the bearer token and no cookies', async () => {
    const fetch = fakeFetch(200, { username: 'alice' });
    const me = await new Client('https://vault.example.com', 'vv_abc', fetch).me();
    expect(me.username).toBe('alice');
    expect(fetch.calls[0].url).toBe('https://vault.example.com/api/v1/me');
    expect(fetch.calls[0].options.headers.Authorization).toBe('Bearer vv_abc');
    expect(fetch.calls[0].options.credentials).toBe('omit');
  });

  test('401 becomes an ApiError with status 401', async () => {
    const client = new Client('https://vault.example.com', 'bad', fakeFetch(401, { error: 'no' }));
    await expect(client.me()).rejects.toMatchObject({ status: 401 });
  });

  test('409 keeps the response body (current balance)', async () => {
    const client = new Client('https://vault.example.com', 't', fakeFetch(409, { error: 'too much', balance: '5.00' }));
    await expect(client.spend('id', '10')).rejects.toMatchObject({ status: 409, body: { balance: '5.00' } });
  });

  test('network failure becomes status 0', async () => {
    const client = new Client('https://vault.example.com', 't', async () => { throw new TypeError('offline'); });
    await expect(client.shops()).rejects.toMatchObject({ status: 0 });
  });

  test('shop filter is URL-encoded', async () => {
    const fetch = fakeFetch(200, { items: [] });
    await new Client('https://v.example.com', 't', fetch).items('M&S');
    expect(fetch.calls[0].url).toBe('https://v.example.com/api/v1/items?shop=M%26S');
  });

  test('spend posts JSON', async () => {
    const fetch = fakeFetch(201, { balance: '40.00' });
    const result = await new Client('https://v.example.com', 't', fetch).spend('abc', 10);
    expect(result.balance).toBe('40.00');
    expect(fetch.calls[0].options.method).toBe('POST');
    expect(JSON.parse(fetch.calls[0].options.body)).toEqual({ amount: '10' });
  });

  test('ApiError is an Error', () => expect(new ApiError('x', 500)).toBeInstanceOf(Error));
});

describe('rate limiting', () => {
  test('429 gets a friendly message', async () => {
    const client = new Client('https://vault.example.com', 't', fakeFetch(429, { error: 'Too many requests.' }));
    await expect(client.me()).rejects.toMatchObject({ status: 429, message: 'Too many requests. Please wait a minute and try again.' });
  });
});
