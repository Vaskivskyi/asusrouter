'use strict';

const { execFileSync } = require('child_process');

const milestones = require('./milestones.js');

// Never part of the released package, so `rc` takes them from `dev` as they are
const REPOSITORY_PATHS = ['.github', 'scripts', 'AGENTS.md', 'CLAUDE.md', 'CONTRIBUTING.md', 'SECURITY.md'];
const PICKED_LABEL = 'cherry-picked';
const SUBJECT_NUMBER = /\(#(\d+)\)$/;

const isRepositoryFile = (file) =>
  REPOSITORY_PATHS.some((path) => file === path || file.startsWith(`${path}/`));

const createGit = (cwd) => {
  const git = (...args) =>
    execFileSync('git', args, { cwd, encoding: 'utf8', maxBuffer: 2 ** 28, stdio: 'pipe' }).trim();
  const lines = (...args) => git(...args).split('\n').filter(Boolean);
  const ok = (...args) => {
    try {
      git(...args);
      return true;
    } catch {
      return false;
    }
  };
  return { git, lines, ok };
};

// Commits of `range` made by a pull request, oldest first
const pullCommits = ({ lines }, range) =>
  lines('log', '--first-parent', '--reverse', '--format=%H %s', range).flatMap((line) => {
    const [sha, ...subject] = line.split(' ');
    const match = SUBJECT_NUMBER.exec(subject.join(' '));
    return match ? [{ sha, number: Number(match[1]) }] : [];
  });

const syncRepositoryFiles = ({ git, lines, ok }) => {
  const existing = REPOSITORY_PATHS.filter((path) => ok('cat-file', '-e', `origin/dev:${path}`));
  git('rm', '-rq', '--ignore-unmatch', '--', ...REPOSITORY_PATHS);
  git('checkout', 'origin/dev', '--', ...existing);
  const files = lines('diff', '--cached', '--name-only');
  if (files.length) git('commit', '-qm', 'Sync repository files from dev');
  return files;
};

// Returns the files in conflict, empty when picked
const pick = ({ git, lines, ok }, sha) => {
  if (ok('cherry-pick', sha)) return [];
  if (!ok('rev-parse', '-q', '--verify', 'CHERRY_PICK_HEAD')) throw new Error(`Cannot cherry-pick ${sha}`);
  const conflicts = lines('diff', '--name-only', '--diff-filter=U');
  const real = conflicts.filter((file) => !isRepositoryFile(file));
  if (real.length) {
    git('cherry-pick', '--abort');
    return real;
  }
  // Repository files are already those of `dev`
  const paths = REPOSITORY_PATHS.filter((path) => ok('cat-file', '-e', `HEAD:${path}`));
  git('rm', '-rqf', '--ignore-unmatch', '--', ...REPOSITORY_PATHS);
  git('checkout', 'HEAD', '--', ...paths);
  if (ok('diff', '--cached', '--quiet')) git('cherry-pick', '--skip');
  else git('-c', 'core.editor=true', 'cherry-pick', '--continue');
  return [];
};

// A new minor release is all of `dev`, once a beta is out only fixes are added
const takesDev = ({ lines }, version) => {
  const betas = lines('tag', '-l', `${version}*`).filter((tag) => /^(a|b|rc)\d+$/.test(tag.slice(version.length)));
  return milestones.parse(version)[2] === 0 && !betas.length;
};

// Reasons why `rc` cannot be replaced by `dev`
const resetProblems = ({ lines }, { start, version, pulls }) => {
  const problems = [];
  if (!lines('tag', '--contains', start).length) {
    problems.push(`rc head ${start} is in no released tag, its commits would be lost`);
  }
  const target = milestones.parse(version);
  const later = pulls.filter((p) => {
    const parsed = milestones.parse(p.milestone);
    return parsed && milestones.compare(parsed, target) > 0;
  });
  if (later.length) {
    problems.push(`dev has pull requests of a later milestone: ${later.map((p) => `#${p.number}`).join(', ')}`);
  }
  return problems;
};

const isRoutine = (pull) => pull.bot || pull.repositoryOnly;

const link = (pull) => `#${pull.number} ${pull.title}`;

const section = (title, entries) => (entries.length ? [`### ${title}`, '', ...entries.map((e) => `- ${e}`), ''] : []);

const folded = (title, entries) =>
  entries.length
    ? [`<details><summary>${title} (${entries.length})</summary>`, '', ...entries.map((e) => `- ${e}`), '', '</details>', '']
    : [];

// Brings the content of a release onto `rc`. Pushes only when complete
const prepareRelease = async ({ github, context, core, version, dryRun, cwd }) => {
  const repo = context.repo;
  const tools = createGit(cwd);
  const { git, lines, ok } = tools;

  if (!milestones.parse(version)) throw new Error(`'${version}' is not a final version (X.Y.Z)`);
  if (ok('rev-parse', '-q', '--verify', `refs/tags/${version}`)) throw new Error(`Tag ${version} already exists`);
  const all = await milestones.listMilestones(github, repo);
  const milestone = all.find((m) => m.title === version && m.state === 'open');
  if (!milestone) throw new Error(`No open milestone ${version}`);
  // A minor release also takes the fixes of the patches it skips
  const included = [milestone, ...milestones.skippedBy(version, all)];
  const titles = new Set(included.map((m) => m.title));

  const onRc = new Set(
    lines('log', '--format=%s', 'HEAD').flatMap((subject) => {
      const match = SUBJECT_NUMBER.exec(subject);
      return match ? [Number(match[1])] : [];
    }),
  );
  const waiting = pullCommits(tools, 'HEAD..origin/dev').filter(({ number }) => !onRc.has(number));
  const pulls = [];
  for (const commit of waiting) {
    const { data } = await github.rest.pulls.get({ ...repo, pull_number: commit.number });
    const files = lines('diff-tree', '--no-commit-id', '--name-only', '-r', commit.sha);
    pulls.push({
      ...commit,
      title: data.title,
      bot: data.user.type === 'Bot',
      milestone: data.milestone?.title,
      repositoryOnly: files.every(isRepositoryFile),
    });
  }
  const wanted = pulls.filter((p) => titles.has(p.milestone));
  // Nothing to say about pull requests of a later milestone
  const loose = pulls.filter((p) => !p.milestone && !p.repositoryOnly);

  const open = [];
  const lost = [];
  for (const item of (await Promise.all(included.map((m) => milestones.listItems(github, repo, m)))).flat()) {
    if (item.state === 'open') open.push(item);
    else if (
      item.pull_request?.merged_at &&
      !onRc.has(item.number) &&
      !wanted.some((p) => p.number === item.number)
    ) {
      lost.push(item);
    }
  }

  const start = git('rev-parse', 'HEAD');
  const whole = takesDev(tools, version);
  const problems = whole ? resetProblems(tools, { start, version, pulls }) : [];
  if (whole) git('reset', '-q', '--hard', 'origin/dev');
  const synced = whole ? [] : syncRepositoryFiles(tools);
  const picked = [];
  let failed = null;
  for (const pull of whole ? [] : wanted) {
    // Its files came with the sync
    if (pull.repositoryOnly) {
      picked.push(pull);
      continue;
    }
    const conflicts = pick(tools, pull.sha);
    if (conflicts.length) {
      const touching = new Set(lines('log', '--format=%H', `${start}..${pull.sha}^`, '--', ...conflicts));
      failed = { pull, conflicts, before: pulls.filter((p) => touching.has(p.sha) && !picked.includes(p)) };
      break;
    }
    picked.push(pull);
  }

  const summary = [
    `## ${version}${dryRun ? ' (dry run)' : ''}`,
    '',
    ...(failed
      ? [
          `**Conflict in ${link(failed.pull)}, nothing is pushed**`,
          '',
          ...section('Files in conflict', failed.conflicts.map((file) => `\`${file}\``)),
          ...section('Earlier changes of these files, not picked', failed.before.map((p) => `${link(p)} (${p.milestone || 'no milestone'})`)),
        ]
      : []),
    ...section('Not possible, nothing is pushed', problems),
    ...section('Picked', picked.map(link)),
    ...section('Taken from dev', whole ? pulls.filter((p) => !isRoutine(p)).map(link) : []),
    ...folded('Taken from dev, by bots or repository files only', whole ? pulls.filter(isRoutine).map(link) : []),
    ...section('Merged, but not found on dev', lost.map(link)),
    ...section('Still open in the milestone', open.map(link)),
    ...section('Not picked, no milestone', whole ? [] : loose.filter((p) => !p.bot).map(link)),
    ...folded('Not picked, by bots', whole ? [] : loose.filter((p) => p.bot).map(link)),
    whole ? '`rc` is reset to `dev`' : `${synced.length} repository files taken from dev`,
    '',
  ].join('\n');
  core.info(summary);
  await core.summary.addRaw(summary).write();

  if (failed) throw new Error(`#${failed.pull.number} does not apply: ${failed.conflicts.join(', ')}`);
  if (problems.length) throw new Error(problems.join('; '));
  if (lost.length) throw new Error(`Merged, but not found on dev: ${lost.map((i) => `#${i.number}`).join(', ')}`);
  if (git('rev-parse', 'HEAD') === start) {
    core.info('Nothing new for rc');
    return;
  }
  if (dryRun) return;
  git('push', `--force-with-lease=refs/heads/rc:${start}`, 'origin', 'HEAD:refs/heads/rc');
  for (const { number } of picked) {
    await github.rest.issues.addLabels({ ...repo, issue_number: number, labels: [PICKED_LABEL] });
  }
};

module.exports = { prepareRelease };
