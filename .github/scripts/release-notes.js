'use strict';

const milestones = require('./milestones.js');

const OWNER = 'Vaskivskyi';
const LIBRARY = 'asusrouter';
const DISCUSSION_CATEGORY = 'Announcements';
const MANIFEST = 'custom_components/asusrouter/manifest.json';
const SITE = 'https://asusrouter.vaskivskyi.com';
const SUPPORT = 'https://www.buymeacoffee.com/vaskivskyi';

const FEATURES = '✨ New features';
const FIXES = '🐞 Bug fixes';
const DEVELOPMENT = '🐣 GitHub & Development';

// Not a part of the released package
const DEVELOPMENT_FILE = /^(\.github|readme|scripts|tests)\/|^[^/]+\.md$/;

const PAST_TENSE = {
  Acknowledge: 'Acknowledged',
  Add: 'Added',
  Allow: 'Allowed',
  Change: 'Changed',
  Expose: 'Exposed',
  Fix: 'Fixed',
  Follow: 'Followed',
  Group: 'Grouped',
  Handle: 'Handled',
  Improve: 'Improved',
  Keep: 'Kept',
  Link: 'Linked',
  Log: 'Logged',
  Mark: 'Marked',
  Mask: 'Masked',
  Move: 'Moved',
  Pull: 'Pulled',
  Read: 'Read',
  Remove: 'Removed',
  Rename: 'Renamed',
  Replace: 'Replaced',
  Respect: 'Respected',
  Return: 'Returned',
  Show: 'Showed',
  Support: 'Supported',
  Unify: 'Unified',
  Update: 'Updated',
  Use: 'Used',
};
const FEATURE_VERBS = new Set(['Add', 'Allow', 'Expose', 'Read', 'Show', 'Support']);

const isIntegration = (repo) => repo.repo !== LIBRARY;

const readFile = async (github, repo, path, ref) => {
  const { data } = await github.rest.repos.getContent({ ...repo, path, ref, mediaType: { format: 'raw' } });
  return data;
};

const requirement = (manifest) =>
  JSON.parse(manifest)
    .requirements.find((r) => r.startsWith(`${LIBRARY}==`))
    ?.split('==')[1];

const dependencies = (pyproject) => {
  const python = /^requires-python\s*=\s*">=([\d.]+)"/m.exec(pyproject)?.[1];
  const block = /^dependencies\s*=\s*\[([^\]]*)\]/m.exec(pyproject)?.[1] || '';
  const packages = [...block.matchAll(/"([\w-]+)>=([\d.]+)"/g)].map((m) => `\`${m[1]}\` ${m[2]} or newer`);
  return [`Python ${python} or newer`, ...packages];
};

// Entries under a heading of a published release
const releaseSection = (body, heading) => {
  const [, rest] = body.replace(/\r\n/g, '\n').split(`### ${heading}\n`);
  return rest ? rest.split('\n### ')[0].split('\n').filter((line) => line.startsWith('- ')) : [];
};

const closingIssues = async (github, repo, number) => {
  const data = await github.graphql(
    `query ($owner: String!, $repo: String!, $number: Int!) {
      repository(owner: $owner, name: $repo) {
        pullRequest(number: $number) {
          closingIssuesReferences(first: 10) { nodes { number repository { nameWithOwner } } }
        }
      }
    }`,
    { ...repo, number },
  );
  return data.repository.pullRequest.closingIssuesReferences.nodes.map((issue) =>
    issue.repository.nameWithOwner === `${repo.owner}/${repo.repo}`
      ? `#${issue.number}`
      : `${issue.repository.nameWithOwner}#${issue.number}`,
  );
};

const milestoneEntries = async (github, repo, version, isPatch) => {
  const sections = new Map();
  const milestone = (await milestones.listMilestones(github, repo)).find((m) => m.title === version);
  if (!milestone) return sections;
  const pulls = (await milestones.listItems(github, repo, milestone, 'closed'))
    .filter((item) => item.pull_request?.merged_at)
    .sort((a, b) => a.pull_request.merged_at.localeCompare(b.pull_request.merged_at));
  for (const pull of pulls) {
    const files = await github.paginate(github.rest.pulls.listFiles, {
      ...repo,
      pull_number: pull.number,
      per_page: 100,
    });
    const [verb, ...rest] = pull.title.split(' ');
    let section = FEATURES;
    if (files.every((f) => DEVELOPMENT_FILE.test(f.filename))) section = DEVELOPMENT;
    else if (isPatch || verb === 'Fix') section = FIXES;
    else if (!FEATURE_VERBS.has(verb)) section = isIntegration(repo) ? '🔄 Updated features' : '🔄 Updated modules';
    const issues = await closingIssues(github, repo, pull.number);
    const references = issues.length ? issues : [`#${pull.number}`];
    if (pull.user.type !== 'Bot' && pull.user.login !== OWNER) references.push(`thanks @${pull.user.login}`);
    const text = [PAST_TENSE[verb] || verb, ...rest].join(' ');
    sections.set(section, [...(sections.get(section) || []), `- ${text} (${references.join(', ')})`]);
  }
  return sections;
};

const draftNotes = async ({ github, repo, version }) => {
  const [major, minor, patch] = milestones.parse(version);
  const isPatch = patch > 0;
  const integration = isIntegration(repo);
  const page = integration ? 'integration' : 'library';
  const sections = await milestoneEntries(github, repo, version, isPatch);
  const { data: previous } = await github.rest.repos.getLatestRelease(repo);

  const requirements = [];
  if (integration) {
    const library = requirement(await readFile(github, repo, MANIFEST, version));
    const before = requirement(await readFile(github, repo, MANIFEST, previous.tag_name));
    if (library !== before) {
      const { data } = await github.rest.repos.getReleaseByTag({ ...repo, repo: LIBRARY, tag: library });
      const fixes = releaseSection(data.body || '', FIXES).map((line) =>
        line
          .replace(/(?<![\w/])#(\d+)/g, `${OWNER}/${LIBRARY}#$1`)
          .replaceAll(`${OWNER}/${repo.repo}#`, '#'),
      );
      if (fixes.length) sections.set(FIXES, [...(sections.get(FIXES) || []), ...fixes]);
    }
    const { homeassistant } = JSON.parse(await readFile(github, repo, 'hacs.json', version));
    requirements.push(
      `- HA \`${homeassistant}\` or newer`,
      `- \`${LIBRARY}\` library \`${library}\``,
      `- If you also run the ASUSWRT integration at the same time, check [Integration compatibility](${SITE}/compatibility/integration/)`,
    );
  } else {
    const now = dependencies(await readFile(github, repo, 'pyproject.toml', version));
    const before = dependencies(await readFile(github, repo, 'pyproject.toml', previous.tag_name));
    requirements.push(...now.filter((line) => !before.includes(line)).map((line) => `- ${line}`));
  }

  const parts = [
    `[☕ Buy Me A Coffee](${SUPPORT}) | [📖 Docs](${SITE}/${page}/) | [📑 Changelog](${SITE}/changelog/${page}/) | ⭐️ Star: [Library](https://github.com/${OWNER}/asusrouter) & [Integration](https://github.com/${OWNER}/ha-asusrouter)`,
  ];
  const add = (heading, lines) => {
    if (lines?.length) parts.push(`### ${heading}`, lines.join('\n'));
  };
  if (!isPatch) {
    add(`🏗️ AsusRouter ${major}.${minor}`, [
      `- Like AsusRouter? Support the development via [Buy Me A Coffee](${SUPPORT}) ☕`,
    ]);
  }
  if (integration && major === 1 && minor < 2) {
    add('⚠️ Updating from 0.x', [
      `- AsusRouter 1.0 changed a lot. If you update from 0.x, please read the [1.0.0 release notes](https://github.com/${OWNER}/ha-asusrouter/releases/tag/1.0.0) and the [migration guide](${SITE}/integration/migration/) carefully before you update`,
      '- Entities that are no longer provided stay in Home Assistant as unavailable. Please delete them after the update',
    ]);
  }
  for (const heading of [FEATURES, '🔄 Updated features', '🔄 Updated modules', FIXES, DEVELOPMENT]) {
    add(heading, sections.get(heading));
  }
  add('📦 Requirements', requirements);
  return {
    name: isPatch ? `🐞 ${version} Bug fixes` : `🏗️ ${version} New features`,
    body: `${parts.join('\n\n')}\n`,
  };
};

// The text is to be edited before publishing
const createDraft = async ({ github, context, core, version }) => {
  const repo = context.repo;
  let notes;
  try {
    notes = await draftNotes({ github, repo, version });
  } catch (error) {
    core.warning(`Release text not written: ${error.message}`);
    notes = { name: version, generate_release_notes: true };
  }
  // In one call: a draft just created may be missing in the list of releases
  const { data } = await github.rest.repos.createRelease({
    ...repo,
    tag_name: version,
    draft: true,
    make_latest: 'true',
    ...notes,
  });
  core.info(`${data.html_url}\n\n${data.name}\n\n${data.body}`);
};

// Major and minor releases, and the first beta of each
const openDiscussion = async ({ github, context, core, tag }) => {
  const repo = context.repo;
  if (!/^\d+\.\d+\.0(b0)?$/.test(tag)) {
    core.info(`${tag} needs no discussion`);
    return;
  }
  const { data: release } = await github.rest.repos.getReleaseByTag({ ...repo, tag });
  if (release.discussion_url) {
    core.info(`Already open: ${release.discussion_url}`);
    return;
  }
  const { data } = await github.rest.repos.updateRelease({
    ...repo,
    release_id: release.id,
    discussion_category_name: DISCUSSION_CATEGORY,
  });
  core.info(`Opened ${data.discussion_url}`);
};

module.exports = { createDraft, draftNotes, openDiscussion };
