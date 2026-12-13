'use strict';

/**
 * Standalone tests for lib/malayalam_manglish_numbers.js
 * Run: node --test test/malayalam_numbers.test.js
 */

const test = require('node:test');
const assert = require('node:assert/strict');

const {
  parseManglishNumber,
  parseManglishNumberPhrase,
  MANGLISH_NUM_MAP_EXTENDED,
} = require('../lib/malayalam_manglish_numbers');

function val(tok) {
  const r = parseManglishNumber(tok);
  return r ? r.value : null;
}

test('units 1-10 (repo compatibility)', () => {
  assert.equal(val('onnu'), 1);
  assert.equal(val('randu'), 2);
  assert.equal(val('moonnu'), 3);
  assert.equal(val('naalu'), 4);
  assert.equal(val('anchu'), 5);
  assert.equal(val('aaru'), 6);
  assert.equal(val('ezhu'), 7);
  assert.equal(val('ettu'), 8);
  assert.equal(val('onpathu'), 9);
  assert.equal(val('pathu'), 10);
  assert.equal(val('onn'), 1);
  assert.equal(val('moon'), 3);
  assert.equal(val('anju'), 5);
});

test('teens 11-19', () => {
  assert.equal(val('pathinonn'), 11);
  assert.equal(val('pathinonnu'), 11);
  assert.equal(val('panthrandu'), 12);
  assert.equal(val('pathirandu'), 12);
  assert.equal(val('pathimoonn'), 13);
  assert.equal(val('pathinaalu'), 14);
  assert.equal(val('pathinanchu'), 15);
  assert.equal(val('pathinaaru'), 16);
  assert.equal(val('pathinezhu'), 17);
  assert.equal(val('pathinettu'), 18);
  assert.equal(val('pathonpathu'), 19);
});

test('tens 20-100', () => {
  assert.equal(val('irupathu'), 20);
  assert.equal(val('muppathu'), 30);
  assert.equal(val('nalpathu'), 40);
  assert.equal(val('anpathu'), 50);
  assert.equal(val('arupathu'), 60);
  assert.equal(val('ezhupathu'), 70);
  assert.equal(val('enpathu'), 80);
  assert.equal(val('thonnooru'), 90);
  assert.equal(val('nooru'), 100);
});

test('joined compounds 21-99', () => {
  assert.equal(val('irupathionnu'), 21);
  assert.equal(val('irupathimoonnu'), 23);
  assert.equal(val('irupathiyettu'), 28);
  assert.equal(val('muppathimoonnu'), 33);
  assert.equal(val('nalpathionnu'), 41);
  assert.equal(val('anpathiyanchu'), 55);
  assert.equal(val('ezhupathiyanchu'), 75);
  assert.equal(val('ezhupathiyaru'), 76);
  assert.equal(val('thonnoottiyettu'), 98);
});

test('hundreds 101-176 joined', () => {
  assert.equal(val('nootti'), 100);
  assert.equal(val('noottionnu'), 101);
  assert.equal(val('noottiyanchu'), 105);
  assert.equal(val('noottipathinanchu'), 115);
  assert.equal(val('noottipathonpathu'), 119);
  assert.equal(val('noottiirupathimoonnu'), 123);
  assert.equal(val('noottiezhu'), 107);
});

test('hundreds via phrase parser', () => {
  assert.deepEqual(parseManglishNumberPhrase(['nootti', 'pathinanchu'], 0),
    { value: 115, isOrd: false, consumed: 2 });
  assert.deepEqual(parseManglishNumberPhrase(['nootti', 'irupathimoonnu'], 0),
    { value: 123, isOrd: false, consumed: 2 });
  assert.deepEqual(parseManglishNumberPhrase(['sankeerthanam', 'nootti', 'pathonpathu'], 1),
    { value: 119, isOrd: false, consumed: 2 });
  assert.deepEqual(parseManglishNumberPhrase(['nootti'], 0),
    { value: 100, isOrd: false, consumed: 1 });
});

test('spaced tens compound via phrase parser', () => {
  assert.deepEqual(parseManglishNumberPhrase(['irupathu', 'moonnu'], 0),
    { value: 23, isOrd: false, consumed: 2 });
});

test('ordinals', () => {
  assert.deepEqual(parseManglishNumber('onnam'), { value: 1, isOrd: true });
  assert.deepEqual(parseManglishNumber('moonnam'), { value: 3, isOrd: true });
  assert.deepEqual(parseManglishNumber('irupathimoonnaam'), { value: 23, isOrd: true });
  assert.deepEqual(parseManglishNumber('pathinaaramaathe'), { value: 16, isOrd: true });
  assert.deepEqual(parseManglishNumber('noottiyancham'), { value: 105, isOrd: true });
  assert.deepEqual(parseManglishNumber('ettam'), { value: 8, isOrd: true });
});

test('cardinals are not ordinals', () => {
  assert.deepEqual(parseManglishNumber('moonnu'), { value: 3, isOrd: false });
  assert.deepEqual(parseManglishNumber('irupathimoonnu'), { value: 23, isOrd: false });
});

test('case and punctuation tolerance', () => {
  assert.equal(val('Moonnu'), 3);
  assert.equal(val('PATHINAARU'), 16);
  assert.equal(val('irupathimoonnu,'), 23);
});

test('invalid tokens return null', () => {
  assert.equal(parseManglishNumber(''), null);
  assert.equal(parseManglishNumber('mathai'), null);
  assert.equal(parseManglishNumber('vakyam'), null);
  assert.equal(parseManglishNumber('aayiram'), null); // thousand: out of range by design
  assert.equal(val('noottiezhu'), 107);
  assert.equal(parseManglishNumberPhrase([], 0), null);
  assert.equal(parseManglishNumberPhrase(['mathai'], 0), null);
});

test('transliterated English seeds', () => {
  assert.equal(val('വൺ'), 1);
  assert.equal(val('ത്രീ'), 3);
  assert.equal(val('thri'), 3);
});

test('extended map shape matches repo Map values', () => {
  assert.deepEqual(MANGLISH_NUM_MAP_EXTENDED.get('pathinaaru'), { value: 16, isOrd: false });
  assert.deepEqual(MANGLISH_NUM_MAP_EXTENDED.get('irupathu'), { value: 20, isOrd: false });
  assert.deepEqual(MANGLISH_NUM_MAP_EXTENDED.get('moonnam'), { value: 3, isOrd: true });
  assert.ok(MANGLISH_NUM_MAP_EXTENDED.size > 40);
});
