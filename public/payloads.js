// QR Studio payload builders — pure functions, no network, no storage.
// Runs in the browser (window.QRPayloads) and under Node for tests.
(function (root) {
  'use strict';

  // Wi-Fi QR format (ZXing): WIFI:T:WPA;S:ssid;P:password;H:true;;
  // Backslash-escape \ ; , : " inside values.
  function escapeWifi(value) {
    return String(value == null ? '' : value).replace(/([\\;,:"])/g, '\\$1');
  }

  // vCard 3.0 text escaping: backslash, comma, semicolon, newline.
  function escapeVCard(value) {
    return String(value == null ? '' : value)
      .replace(/\\/g, '\\\\')
      .replace(/\r\n|\r|\n/g, '\\n')
      .replace(/,/g, '\\,')
      .replace(/;/g, '\\;');
  }

  function trim(value) { return String(value == null ? '' : value).trim(); }

  // A bare domain like "example.com/page" becomes https://…; anything with
  // a scheme, spaces, or no dot is kept exactly as typed (plain text).
  function normalizeLink(value) {
    var text = trim(value);
    if (!text) return '';
    if (/^[a-z][a-z0-9+.-]*:/i.test(text)) return text;      // already has a scheme
    if (/\s/.test(text)) return text;                          // sentence, not a URL
    if (/^[^\s.]+\.[a-z]{2,}([/?#].*)?$/i.test(text)) return 'https://' + text;
    return text;
  }

  function buildWifi(f) {
    var ssid = trim(f.ssid);
    if (!ssid) return '';
    var security = f.security || 'WPA';
    var parts = ['WIFI:T:' + security + ';S:' + escapeWifi(ssid) + ';'];
    if (security !== 'nopass' && f.password) {
      parts.push('P:' + escapeWifi(f.password) + ';');
    }
    if (f.hidden) parts.push('H:true;');
    parts.push(';');
    return parts.join('');
  }

  function buildVCard(f) {
    var name = trim(f.name);
    if (!name && !trim(f.phone) && !trim(f.email)) return '';
    var lines = ['BEGIN:VCARD', 'VERSION:3.0'];
    if (name) {
      lines.push('FN:' + escapeVCard(name));
      var bits = name.split(/\s+/);
      var family = bits.length > 1 ? bits[bits.length - 1] : '';
      var given = bits.length > 1 ? bits.slice(0, -1).join(' ') : name;
      lines.push('N:' + escapeVCard(family) + ';' + escapeVCard(given) + ';;;');
    }
    if (trim(f.org)) lines.push('ORG:' + escapeVCard(trim(f.org)));
    if (trim(f.title)) lines.push('TITLE:' + escapeVCard(trim(f.title)));
    if (trim(f.phone)) lines.push('TEL;TYPE=CELL:' + trim(f.phone));
    if (trim(f.email)) lines.push('EMAIL:' + trim(f.email));
    if (trim(f.url)) lines.push('URL:' + normalizeLink(f.url));
    if (trim(f.note)) lines.push('NOTE:' + escapeVCard(trim(f.note)));
    lines.push('END:VCARD');
    return lines.join('\n');
  }

  function buildEmail(f) {
    var to = trim(f.to);
    if (!to && !trim(f.subject) && !trim(f.body)) return '';
    var query = [];
    if (trim(f.subject)) query.push('subject=' + encodeURIComponent(trim(f.subject)));
    if (f.body) query.push('body=' + encodeURIComponent(f.body));
    return 'mailto:' + to + (query.length ? '?' + query.join('&') : '');
  }

  function cleanPhone(value) {
    return trim(value).replace(/[\s().-]/g, '');
  }

  function buildSms(f) {
    var number = cleanPhone(f.number);
    if (!number && !trim(f.message)) return '';
    // SMSTO: is understood by iOS and Android camera scanners alike.
    return 'SMSTO:' + number + (f.message ? ':' + f.message : '');
  }

  function buildTel(f) {
    var number = cleanPhone(f.number);
    return number ? 'tel:' + number : '';
  }

  function buildPayload(type, fields) {
    fields = fields || {};
    switch (type) {
      case 'link': return normalizeLink(fields.text);
      case 'wifi': return buildWifi(fields);
      case 'contact': return buildVCard(fields);
      case 'email': return buildEmail(fields);
      case 'sms': return buildSms(fields);
      case 'call': return buildTel(fields);
      default: return '';
    }
  }

  // What the preview line may show: never echo a Wi-Fi password on screen.
  function displayPayload(type, payload) {
    if (type !== 'wifi') return payload;
    return payload.replace(/P:(?:\\.|[^;\\])*;/, 'P:••••••••;');
  }

  var api = {
    buildPayload: buildPayload,
    displayPayload: displayPayload,
    escapeWifi: escapeWifi,
    escapeVCard: escapeVCard,
    normalizeLink: normalizeLink
  };
  if (typeof module === 'object' && module.exports) module.exports = api;
  root.QRPayloads = api;
})(typeof self !== 'undefined' ? self : this);
