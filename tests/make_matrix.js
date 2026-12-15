// Test helper: payload on argv[2], error-correction level on argv[3].
// Prints the QR module matrix as JSON rows of 0/1, using the exact same
// vendored library and UTF-8 setting the page uses.
'use strict';
const path = require('path');
const qrcode = require(path.join(__dirname, '..', 'public', 'vendor', 'qrcode.js'));
qrcode.stringToBytes = qrcode.stringToBytesFuncs['UTF-8'];
const qr = qrcode(0, process.argv[3] || 'M');
qr.addData(process.argv[2]);
qr.make();
const n = qr.getModuleCount();
const rows = [];
for (let r = 0; r < n; r++) {
  let row = '';
  for (let c = 0; c < n; c++) row += qr.isDark(r, c) ? '1' : '0';
  rows.push(row);
}
process.stdout.write(JSON.stringify(rows));
