/* Display helpers for the popup. */
(function (root, factory) {
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.VVFormat = api;
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  function formatMoney(amount, currency, locale) {
    const value = Number(amount);
    if (!Number.isFinite(value)) return String(amount);
    try {
      return new Intl.NumberFormat(locale || undefined, { style: 'currency', currency: currency || 'EUR' }).format(value);
    } catch (e) {
      return value.toFixed(2) + ' ' + (currency || '');
    }
  }

  function formatValue(item, locale) {
    if (item.value_type === 'percentage') return Number(item.value) + '% off';
    if (item.value_type === 'multiplier') return Number(item.value) + 'x points';
    return formatMoney(item.balance, item.currency, locale);
  }

  /* Days from today (local) to an ISO date string "YYYY-MM-DD". */
  function daysUntil(isoDate, today) {
    const parts = String(isoDate).split('-').map(Number);
    if (parts.length !== 3 || parts.some(Number.isNaN)) return null;
    const target = Date.UTC(parts[0], parts[1] - 1, parts[2]);
    const now = today || new Date();
    const start = Date.UTC(now.getFullYear(), now.getMonth(), now.getDate());
    return Math.round((target - start) / 86400000);
  }

  function expiryText(isoDate, today) {
    const days = daysUntil(isoDate, today);
    if (days === null) return '';
    if (days < 0) return 'Expired';
    if (days === 0) return 'Expires today';
    if (days === 1) return 'Expires tomorrow';
    if (days <= 30) return 'Expires in ' + days + ' days';
    if (days > 365 * 40) return 'No expiry';
    return 'Expires ' + isoDate;
  }

  function isExpiringSoon(isoDate, today) {
    const days = daysUntil(isoDate, today);
    return days !== null && days >= 0 && days <= 7;
  }

  /* Validate a spend amount typed by the user. Returns a string "12.50" or throws. */
  function parseAmount(text) {
    const cleaned = String(text || '').trim().replace(',', '.');
    if (!/^\d+(\.\d{1,2})?$/.test(cleaned) || Number(cleaned) <= 0) {
      throw new Error('Enter an amount like 12.50');
    }
    return Number(cleaned).toFixed(2);
  }

  /* Keep one entry per item id (an item can match more than one shop entry). */
  function uniqueItems(lists) {
    const seen = new Set();
    const out = [];
    lists.forEach(function (list) {
      (list || []).forEach(function (item) {
        if (!seen.has(item.id)) {
          seen.add(item.id);
          out.push(item);
        }
      });
    });
    out.sort(function (a, b) { return String(a.expiry_date).localeCompare(String(b.expiry_date)); });
    return out;
  }

  return {
    formatMoney: formatMoney, formatValue: formatValue, daysUntil: daysUntil, expiryText: expiryText,
    isExpiringSoon: isExpiringSoon, parseAmount: parseAmount, uniqueItems: uniqueItems,
  };
});
