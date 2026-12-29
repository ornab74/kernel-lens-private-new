// SPDX-License-Identifier: GPL-2.0-only
'use strict';
const { forecast } = require('../web/model.js');
const starter = require('../models/trees.json').models;
const forest = require('../models/refined.json');
let worst = 0,
  count = 0;
require('readline')
  .createInterface({ input: process.stdin })
  .on('line', (line) => {
    const [arr, calls, pred] = JSON.parse(line);
    const result = forecast(arr, starter, forest);
    if (result.baseline !== calls) throw new Error('baseline mismatch for case ' + count);
    worst = Math.max(worst, Math.abs(pred - result.ratio));
    if (worst > 1e-10)
      throw new Error('prediction mismatch for case ' + count + ' with deviation ' + worst);
    count++;
  })
  .on('close', () => {
    if (count !== 8285) throw new Error('incomplete validation set');
    console.log(
      count + ' browser forecasts and baseline counts verified, maximum ratio deviation ' + worst,
    );
  });
