'use strict';

// Milestones are named after the release they track, e.g. `2.0.3`

const parse = (title) => {
  const match = /^(\d+)\.(\d+)\.(\d+)$/.exec(title);
  return match ? match.slice(1).map(Number) : null;
};

const compare = (a, b) => a[0] - b[0] || a[1] - b[1] || a[2] - b[2];

const listMilestones = async (github, repo, state = 'all') =>
  github.paginate(github.rest.issues.listMilestones, { ...repo, state, per_page: 100 });

// Issues and pull requests, open and closed
const listItems = async (github, repo, milestone, state = 'all') =>
  github.paginate(github.rest.issues.listForRepo, {
    ...repo,
    milestone: String(milestone.number),
    state,
    per_page: 100,
  });

// Open milestones a new minor release makes obsolete: 2.0.3 for 2.1.0
const skippedBy = (version, milestones) => {
  const target = parse(version);
  if (!target || target[2] !== 0) return [];
  return milestones.filter(({ title, state }) => {
    const parsed = parse(title);
    return state === 'open' && parsed && parsed[0] === target[0] && compare(parsed, target) < 0;
  });
};

// Versions that can follow a release: the next patch, after a minor also the next minor
const following = (version) => {
  const [major, minor, patch] = parse(version);
  const next = [`${major}.${minor}.${patch + 1}`];
  if (patch === 0) next.push(`${major}.${minor + 1}.0`);
  return next;
};

const moveItems = async ({ github, core, repo, items, from, to }) => {
  for (const item of items) {
    core.info(`#${item.number} ${item.title}: ${from.title} -> ${to.title}`);
    await github.rest.issues.update({ ...repo, issue_number: item.number, milestone: to.number });
  }
};

const closeMilestone = async ({ github, core, repo, milestone }) => {
  core.info(`Close ${milestone.title}`);
  await github.rest.issues.updateMilestone({ ...repo, milestone_number: milestone.number, state: 'closed' });
};

// On a minor release: take over the patch milestones never released.
// `released` tells whether a pull request number is in the release
const takeOverSkipped = async ({ github, context, core, version, released }) => {
  const repo = context.repo;
  const all = await listMilestones(github, repo);
  const target = all.find((m) => m.title === version && m.state === 'open');
  if (!target) {
    core.info(`No open milestone ${version}`);
    return;
  }
  for (const from of skippedBy(version, all)) {
    const items = await listItems(github, repo, from);
    const missing = items.filter((i) => i.pull_request?.merged_at && !released(i.number));
    if (missing.length) {
      core.warning(`${from.title} stays open, not in ${version}: ${missing.map((i) => `#${i.number}`).join(', ')}`);
      continue;
    }
    await moveItems({ github, core, repo, items, from, to: target });
    await closeMilestone({ github, core, repo, milestone: from });
  }
};

// After a release: open the next milestones, close the issues of the released
// one, move its open pull requests to the next patch, then close it
const finishRelease = async ({ github, context, core, tag }) => {
  const repo = context.repo;
  const all = await listMilestones(github, repo);
  const version = parse(tag);

  const next = [];
  // No next milestone for a beta or a patch of an older major
  if (version && !all.some((m) => parse(m.title)?.[0] > version[0])) {
    for (const title of following(tag)) {
      let found = all.find((m) => m.title === title);
      if (!found) {
        core.info(`Create ${title}`);
        found = (await github.rest.issues.createMilestone({ ...repo, title })).data;
      }
      next.push(found);
    }
  }

  const milestone = all.find((m) => m.title === tag && m.state === 'open');
  if (!milestone) {
    core.info(`No open milestone ${tag}`);
    return;
  }

  const items = await listItems(github, repo, milestone, 'open');
  for (const { number } of items.filter((i) => !i.pull_request)) {
    await github.rest.issues.createComment({
      ...repo,
      issue_number: number,
      body: `The fix is released in \`${tag}\` 😉`,
    });
    await github.rest.issues.update({
      ...repo,
      issue_number: number,
      state: 'closed',
      state_reason: 'completed',
    });
  }

  const pulls = items.filter((i) => i.pull_request);
  const [patch] = next;
  if (patch?.state === 'open') {
    await moveItems({ github, core, repo, items: pulls, from: milestone, to: patch });
  } else if (pulls.length) {
    core.warning(`Open pull requests stay in ${tag}: ${pulls.map((i) => `#${i.number}`).join(', ')}`);
  }
  await closeMilestone({ github, core, repo, milestone });
};

module.exports = {
  compare,
  finishRelease,
  following,
  listItems,
  listMilestones,
  parse,
  skippedBy,
  takeOverSkipped,
};
