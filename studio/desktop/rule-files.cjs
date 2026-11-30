const { createHash } = require('node:crypto');
const { isDeepStrictEqual } = require('node:util');
const { inside, read } = require('./files.cjs');

const ruleFile = 'rules.json';
const scenarioFile = '.studio/rule-tests.json';
const empty = () => ({
  version: 1,
  rules: [],
  groups: [],
  variables: [],
  initial: { doors: {} },
  capabilities: [],
  hooks: [],
  persistence: 'session',
});

function readRuleFiles(root, config) {
  if (config.rules !== undefined && config.rules !== ruleFile)
    throw Error('The project rule file must be rules.json.');
  return {
    rules: config.rules ? read(inside(root, ruleFile)) : empty(),
    scenarios: read(inside(root, scenarioFile), []),
  };
}
function revision(config, documents, rules, scenarios) {
  return createHash('sha256')
    .update(JSON.stringify([config, documents, rules, scenarios]))
    .digest('hex');
}
function expectationChanges(before, after) {
  return before.flatMap((s) => {
    const replacement = after.find((item) => item.id === s.id);
    if (!replacement) return ['Remove scenario: ' + (s.name || s.id)];
    return isDeepStrictEqual(s.then, replacement.then)
      ? []
      : ['Change expected results: ' + (s.name || s.id)];
  });
}
module.exports = { empty, ruleFile, scenarioFile, readRuleFiles, revision, expectationChanges };
