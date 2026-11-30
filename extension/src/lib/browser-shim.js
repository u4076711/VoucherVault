/*
 * Chrome exposes the extension APIs as `chrome.*`; Firefox as `browser.*`
 * (and, in Manifest V3, also `chrome.*`). Make sure `chrome` always exists
 * so the rest of the code can use one name.
 */
(function (root) {
  if (typeof root.chrome === 'undefined' && typeof root.browser !== 'undefined') {
    root.chrome = root.browser;
  }
})(typeof self !== 'undefined' ? self : this);
