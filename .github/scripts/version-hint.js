// Bug reports for an older version get a note to update, and one for the latest stable a note about a newer beta

'use strict';

const { section } = require('./device-labels.js');

// Version field of the bug report and the migration guide of each repository
const FIELDS = {
  'Integration version': 'https://asusrouter.vaskivskyi.com/integration/migration/',
  'Library version': 'https://asusrouter.vaskivskyi.com/library/guides/migration/',
};
const LABEL = 'outdated';
const LABEL_STYLE = { color: 'c5def5', description: 'Reported for an older version' };
const MARKER_UPDATE = '<!-- ar-version-update -->';
const MARKER_BETA = '<!-- ar-version-beta -->';
// Pre-release stages in order; a final release sorts after all of them
const STAGES = { a: 0, b: 1, rc: 2 };
const FINAL = 3;
// The maintainers test older versions on purpose
const TRUSTED = new Set(['COLLABORATOR', 'MEMBER', 'OWNER']);

const parse = (text) => {
  const match = (text || '').match(/(\d+)\.(\d+)\.(\d+)(?:(a|b|rc)(\d+))?/);
  if (!match) return null;
  const [, major, minor, patch, stage, number] = match;
  return {
    name: match[0],
    key: [+major, +minor, +patch, stage ? STAGES[stage] : FINAL, stage ? +number : 0],
    prerelease: Boolean(stage),
  };
};

const compare = (a, b) => {
  for (let i = 0; i < a.key.length; i += 1) {
    if (a.key[i] !== b.key[i]) return a.key[i] - b.key[i];
  }
  return 0;
};

const newest = (versions) => versions.reduce((best, v) => (best && compare(best, v) >= 0 ? best : v), null);

const updateNote = (used, latest, guide) => {
  const lines = [
    MARKER_UPDATE,
    'Hello there,',
    '',
    `You use \`${used.name}\`, and the latest version is \`${latest.name}\`. Please update and check if the issue is still there`,
  ];
  if (latest.key[0] > used.key[0]) {
    lines.push(
      '',
      `Version \`${latest.key[0]}.0\` changed a lot, so please read the [migration guide](${guide}) before you update`,
    );
  }
  return lines.join('\n');
};

const betaNote = (beta) =>
  [
    MARKER_BETA,
    'Hello there,',
    '',
    `There is a beta \`${beta}\` which may already fix this. It's optional, only if you want to try it`,
  ].join('\n');

// What to tell the reporter: update, the optional beta or nothing
const advice = (used, releases) => {
  const stable = newest(releases.filter((r) => !r.prerelease));
  const latest = newest(releases);
  if (!latest) return null;
  if (stable && compare(used, stable) < 0) return { update: stable };
  if (used.prerelease && compare(used, latest) < 0) return { update: latest };
  if (!used.prerelease && latest.prerelease && compare(used, latest) < 0) return { beta: latest };
  return null;
};

const ensureLabel = async (github, repo) => {
  try {
    await github.rest.issues.getLabel({ ...repo, name: LABEL });
  } catch (error) {
    if (error.status !== 404) throw error;
    await github.rest.issues.createLabel({ ...repo, name: LABEL, ...LABEL_STYLE });
  }
};

const checkVersion = async ({ github, context, core }) => {
  const { issue } = context.payload;
  const repo = context.repo;
  if (!issue || issue.pull_request || TRUSTED.has(issue.author_association)) return;

  const name = Object.keys(FIELDS).find((field) => section(issue.body, field));
  const used = name ? parse(section(issue.body, name)) : null;
  if (!used) return;

  const { data } = await github.rest.repos.listReleases({ ...repo, per_page: 30 });
  const releases = data
    .filter((r) => !r.draft)
    .map((r) => parse(r.tag_name))
    .filter(Boolean);
  const result = advice(used, releases);

  const labelled = issue.labels.some((l) => l.name === LABEL);
  if (result?.update && !labelled) {
    await ensureLabel(github, repo);
    await github.rest.issues.addLabels({ ...repo, issue_number: issue.number, labels: [LABEL] });
  } else if (!result?.update && labelled) {
    core.info(`#${issue.number}: ${used.name} is current, removing ${LABEL}`);
    await github.rest.issues.removeLabel({ ...repo, issue_number: issue.number, name: LABEL });
  }
  if (!result) return;

  const marker = result.update ? MARKER_UPDATE : MARKER_BETA;
  const comments = await github.paginate(github.rest.issues.listComments, {
    ...repo,
    issue_number: issue.number,
    per_page: 100,
  });
  if (comments.some((c) => c.body.includes(marker))) return;
  core.info(`#${issue.number}: ${used.name}, ${result.update ? `update to ${result.update.name}` : `beta ${result.beta.name}`}`);
  const body = result.update ? updateNote(used, result.update, FIELDS[name]) : betaNote(result.beta.name);
  await github.rest.issues.createComment({ ...repo, issue_number: issue.number, body });
};

module.exports = {
  advice,
  checkVersion,
  parse,
};
