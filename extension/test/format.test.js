const F = require('../src/lib/format');

const today = new Date(2026, 10, 19); // 19 Nov 2026

describe('expiryText', () => {
  test.each([
    ['2026-11-18', 'Expired'],
    ['2026-11-19', 'Expires today'],
    ['2026-11-20', 'Expires tomorrow'],
    ['2026-11-29', 'Expires in 10 days'],
    ['2027-06-01', 'Expires 2027-06-01'],
    ['2076-11-19', 'No expiry'],
  ])('%s -> %s', (date, text) => expect(F.expiryText(date, today)).toBe(text));

  test('expiring soon within a week', () => {
    expect(F.isExpiringSoon('2026-11-25', today)).toBe(true);
    expect(F.isExpiringSoon('2026-12-25', today)).toBe(false);
  });
});

describe('parseAmount', () => {
  test.each([['12.5', '12.50'], ['3', '3.00'], ['4,99', '4.99'], [' 10.00 ', '10.00']])(
    '%s -> %s', (input, out) => expect(F.parseAmount(input)).toBe(out),
  );
  test.each(['', '0', '-1', 'abc', '1.234', '1e3'])('rejects %s', (input) => {
    expect(() => F.parseAmount(input)).toThrow();
  });
});

describe('formatValue', () => {
  test('money uses the balance', () => {
    expect(F.formatValue({ value_type: 'money', balance: '37.5', currency: 'GBP' }, 'en-GB')).toBe('£37.50');
  });
  test('percentage', () => expect(F.formatValue({ value_type: 'percentage', value: '10.00' })).toBe('10% off'));
});

describe('uniqueItems', () => {
  test('removes duplicates and sorts by expiry', () => {
    const a = { id: 'a', expiry_date: '2027-01-01' };
    const b = { id: 'b', expiry_date: '2026-12-01' };
    expect(F.uniqueItems([[a, b], [a]]).map((i) => i.id)).toEqual(['b', 'a']);
  });
});
