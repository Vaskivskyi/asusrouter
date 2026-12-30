// Issue device labels from the docs device registry

'use strict';

// Label colour by WiFi generation
const COLORS = {
  bn: '0b3d91',
  be: '5319e7',
  axe: '1d76db',
  ax: '0e8a16',
  ac: 'fbca04',
  n: 'bfbfbf',
};

const COMMAND = /^\s*\/model-correct\b/m;
const MAINTAINER = 'vaskivskyi';
const MARKER = '<!-- ar-device-check -->';
// Answers that name no device
const PLACEHOLDER = /^(n\/?a|none|no|unknown|-+)$/i;
const PREFIX = 'device: ';
const REGISTRY_FILE = { owner: 'Vaskivskyi', repo: 'docs-asusrouter', path: 'devices.json', ref: 'gh-pages' };
const REGISTRY_URL = 'https://asusrouter.vaskivskyi.com/devices.json';
const REVIEW = 'device-review';
// GitHub asks for a second between writes
const WRITE_DELAY = 1000;
const UNKNOWN = 'device-unknown';

const SPECIAL = {
  [UNKNOWN]: { color: 'd93f0b', description: 'Device model not found in the device registry' },
  [REVIEW]: { color: 'b60205', description: 'Device model to be checked by the maintainer' },
};

const confirmModel = async ({ github, context, core }) => {
  const { issue, comment } = context.payload;
  const repo = context.repo;
  if (!COMMAND.test(comment.body)) return;
  if (comment.user.login !== issue.user.login) {
    core.info(`/model-correct from ${comment.user.login}, not the issue author`);
    return;
  }
  const current = issue.labels.map((l) => l.name);
  if (!current.includes(UNKNOWN)) return;

  await ensureLabel(github, repo, REVIEW, SPECIAL[REVIEW], new Set());
  await github.rest.issues.addLabels({ ...repo, issue_number: issue.number, labels: [REVIEW] });
  await github.rest.issues.removeLabel({ ...repo, issue_number: issue.number, name: UNKNOWN });

  const previous = await findComment(github, repo, issue.number);
  const body = `${MARKER}\nThanks for checking. @${MAINTAINER} will look at the model and label the issue`;
  if (previous) await github.rest.issues.updateComment({ ...repo, comment_id: previous.id, body });
  else await github.rest.issues.createComment({ ...repo, issue_number: issue.number, body });
};

const ensureLabel = async (github, repo, name, style, cache) => {
  if (cache.has(name)) return;
  try {
    const { data } = await github.rest.issues.getLabel({ ...repo, name });
    // Label names ignore case: a match in other case is renamed
    if (data.name !== name || data.color !== style.color || (data.description || '') !== style.description) {
      await github.rest.issues.updateLabel({ ...repo, name: data.name, new_name: name, ...style });
    }
  } catch (e) {
    if (e.status !== 404) throw e;
    await github.rest.issues.createLabel({ ...repo, name, ...style });
  }
  cache.add(name);
};

const findComment = async (github, repo, number) => {
  const comments = await github.paginate(github.rest.issues.listComments, {
    ...repo,
    issue_number: number,
    per_page: 100,
  });
  return comments.find((c) => c.body.includes(MARKER));
};

const keysOf = (device) => {
  const names = [device.name, device.slug, ...(device.aliases || [])];
  const keys = new Set(names.map(normalize));
  // ZenWiFi and ExpertWiFi by code alone: `XT8`, `EBA63`
  const line = /^(zenwifi|expertwifi)\s+(pro\s+)?(.+)$/i.exec(device.name);
  if (line) {
    keys.add(normalize(line[3]));
    if (line[2]) keys.add(normalize(`${line[1]} ${line[3]}`));
  }
  keys.delete('');
  return keys;
};

const labelOf = (device) => `${PREFIX}${device.name}`;

const labelStyle = (device) => {
  const page = `asusrouter.vaskivskyi.com/devices/${device.slug}/`;
  const full = (device.aliases || []).find((a) => a.endsWith(device.name)) || device.name;
  return {
    color: COLORS[device.wifi] || 'ededed',
    description: `${full} · ${page}`.slice(0, 100),
  };
};

// Router, then one AiMesh node per line; null without a device form
const modelsOf = (body) => {
  if (!/### (Your )?device model/i.test(body || '')) return null;
  const models = [];
  // The older bug form asks for `Your device model`
  const device = section(body, 'Device model') || section(body, 'Your device model');
  const router = device.split('\n')[0].trim();
  if (router && !PLACEHOLDER.test(router)) models.push(router);
  for (const line of section(body, 'AiMesh nodes').split('\n')) {
    const model = line.replace(/^[-*\s]+/, '').split(/[,;]/)[0].trim();
    if (model && !PLACEHOLDER.test(model)) models.push(model);
  }
  return models;
};

// Ignore case, spaces, `-`, `_` and brand words
const normalize = (text) =>
  text
    .toLowerCase()
    .replace(/^\s*asus\s+/, '')
    .replace(/^\s*rog\s+(rapture|strix)\s+/, '')
    .replace(/^\s*tuf\s+gaming\s+/, 'tuf ')
    .replace(/[^a-z0-9]/g, '');

class Registry {
  constructor(data) {
    this.devices = data.devices;
    this.byKey = new Map();
    const taken = new Set();
    for (const device of this.devices) {
      for (const key of keysOf(device)) {
        // Shared name matches no device
        if (this.byKey.has(key) && this.byKey.get(key) !== device) taken.add(key);
        this.byKey.set(key, device);
      }
    }
    for (const key of taken) this.byKey.delete(key);
    this.labels = new Set(this.devices.map(labelOf));
    this.byLower = new Map([...this.labels].map((label) => [label.toLowerCase(), label]));
  }

  static async load() {
    const response = await fetch(REGISTRY_URL);
    if (!response.ok) throw new Error(`Device registry: HTTP ${response.status}`);
    return new Registry(await response.json());
  }

  // The site is cached for minutes after a deploy, the branch is not
  static async loadFresh(github) {
    const { data } = await github.rest.repos.getContent({ ...REGISTRY_FILE, mediaType: { format: 'raw' } });
    return new Registry(JSON.parse(data));
  }

  match(text) {
    const tries = [
      text,
      // Notes after the model: `BD4 (3 nodes)`
      text.replace(/\(.*$/, ''),
      text.replace(/[+,;/&|].*$/, ''),
      // Firmware after the model: `XT8 3.0.0.4.388_24973`
      text.replace(/\s+v?\d+(\.\d+){2,}.*$/, ''),
    ];
    for (const attempt of tries) {
      const key = normalize(attempt);
      if (!key) continue;
      const device = this.byKey.get(key) || this.byKey.get(key.replace(/v1$/, ''));
      if (device) return device;
    }
    return null;
  }

  matchLabel(name) {
    return this.match(name.startsWith(PREFIX) ? name.slice(PREFIX.length) : name);
  }

  isDeviceLabel(name) {
    return this.labels.has(name);
  }

  // The registry label of a name in any case, or undefined
  labelLike(name) {
    return this.byLower.get(name.toLowerCase());
  }
}

// Open issues waiting for their device, after the registry changed
const recheckIssues = async ({ github, core, registry, repo }) => {
  const waiting = new Map();
  for (const label of [REVIEW, UNKNOWN]) {
    const issues = await github.paginate(github.rest.issues.listForRepo, {
      ...repo,
      labels: label,
      state: 'open',
      per_page: 100,
    });
    for (const issue of issues) if (!issue.pull_request) waiting.set(issue.number, issue);
  }
  core.info(`${repo.repo}: ${waiting.size} waiting`);
  for (const issue of waiting.values()) {
    await syncIssue({ github, context: { repo, payload: { issue } }, core, registry });
  }
};

// One-off: never comments, never removes a registry label
const relabelAll = async ({ github, context, core, registry, dryRun }) => {
  const repo = context.repo;
  const act = async (what, call) => {
    core.info(`${dryRun ? '[dry run] ' : ''}${what}`);
    if (!dryRun) await call();
  };

  const labels = await github.paginate(github.rest.issues.listLabelsForRepo, { ...repo, per_page: 100 });
  // Label names ignore case: rename, never delete, a registry label in other case
  for (const label of labels) {
    const target = registry.labelLike(label.name);
    if (!target || target === label.name) continue;
    const style = labelStyle(registry.matchLabel(target));
    await act(`rename ${label.name} -> ${target}`, () =>
      github.rest.issues.updateLabel({ ...repo, name: label.name, new_name: target, ...style }),
    );
    Object.assign(label, { name: target, ...style });
  }
  // Non-registry `device: ` labels and bare model labels
  const isOld = (name) =>
    !registry.isDeviceLabel(name) &&
    !(name in SPECIAL) &&
    (name.startsWith(PREFIX) || (!name.includes(':') && registry.matchLabel(name) !== null));
  const old = new Set(labels.map((l) => l.name).filter(isOld));
  const unmatched = new Map();

  const cache = new Set();
  const issues = await github.paginate(github.rest.issues.listForRepo, { ...repo, state: 'all', per_page: 100 });
  for (const issue of issues) {
    if (issue.pull_request) continue;
    const current = issue.labels.map((l) => registry.labelLike(l.name) || l.name);
    if (current.includes(REVIEW)) continue;

    const wanted = new Map();
    for (const model of modelsOf(issue.body) || []) {
      const device = registry.match(model);
      if (device) wanted.set(labelOf(device), device);
    }
    for (const name of current.filter((n) => old.has(n))) {
      const device = registry.matchLabel(name);
      if (device) wanted.set(labelOf(device), device);
      else unmatched.set(name, [...(unmatched.get(name) || []), issue.number]);
    }

    const add = [...wanted.keys()].filter((name) => !current.includes(name));
    if (!add.length) continue;
    for (const name of add) {
      await act(`label ${name}`, () => ensureLabel(github, repo, name, labelStyle(wanted.get(name)), cache));
      cache.add(name);
    }
    await act(`#${issue.number} + ${add.join(', ')}`, () =>
      github.rest.issues.addLabels({ ...repo, issue_number: issue.number, labels: add }),
    );
  }

  // Deleting a label also takes it off every issue
  for (const name of old) {
    await act(`delete label ${name}`, () => github.rest.issues.deleteLabel({ ...repo, name }));
  }
  for (const label of labels.filter((l) => registry.isDeviceLabel(l.name))) {
    const style = labelStyle(registry.matchLabel(label.name));
    if (label.color === style.color && (label.description || '') === style.description) continue;
    await act(`restyle ${label.name}`, () => github.rest.issues.updateLabel({ ...repo, name: label.name, ...style }));
  }
  for (const [name, numbers] of unmatched) {
    core.warning(`No registry device for label "${name}", removed: ${numbers.map((n) => `#${n}`).join(' ')}`);
  }
};

// Form section text up to the next heading
const section = (body, name) => {
  const text = (body || '').replace(/\r/g, '');
  const match = text.match(new RegExp(`### ${name}\\s*\\n+([\\s\\S]*?)(?=\\n### |$)`, 'i'));
  const value = match ? match[1].trim() : '';
  return value === '_No response_' ? '' : value;
};

const syncIssue = async ({ github, context, core, registry }) => {
  const issue = context.payload.issue;
  const repo = context.repo;
  const current = issue.labels.map((l) => l.name);

  const models = modelsOf(issue.body);
  if (models === null) return;

  const wanted = new Map();
  const unknown = [];
  for (const model of models) {
    const device = registry.match(model);
    if (device) wanted.set(labelOf(device), device);
    else unknown.push(model);
  }
  core.info(`Models: ${JSON.stringify(models)}; known: ${[...wanted.keys()]}; unknown: ${unknown}`);

  // Maintainer labels by hand until every model is in the registry
  const review = current.includes(REVIEW);
  if (review && (unknown.length || !wanted.size)) return;

  const cache = new Set();
  for (const [name, device] of wanted) await ensureLabel(github, repo, name, labelStyle(device), cache);

  const add = [...wanted.keys()].filter((name) => !current.includes(name));
  const remove = current.filter((name) => registry.isDeviceLabel(name) && !wanted.has(name));
  if (unknown.length && !current.includes(UNKNOWN)) add.push(UNKNOWN);
  if (!unknown.length && current.includes(UNKNOWN)) remove.push(UNKNOWN);
  if (review) remove.push(REVIEW);

  if (unknown.length) await ensureLabel(github, repo, UNKNOWN, SPECIAL[UNKNOWN], cache);
  if (add.length) await github.rest.issues.addLabels({ ...repo, issue_number: issue.number, labels: add });
  for (const name of remove) {
    await github.rest.issues.removeLabel({ ...repo, issue_number: issue.number, name });
  }

  const previous = await findComment(github, repo, issue.number);
  if (unknown.length) {
    const body = unknownText(unknown);
    if (!previous) await github.rest.issues.createComment({ ...repo, issue_number: issue.number, body });
    else if (previous.body !== body) await github.rest.issues.updateComment({ ...repo, comment_id: previous.id, body });
  } else if (previous) {
    await github.rest.issues.deleteComment({ ...repo, comment_id: previous.id });
  }
};

// A label for every registry device, so it can be set by hand
const syncLabels = async ({ github, core, registry, repo }) => {
  const labels = await github.paginate(github.rest.issues.listLabelsForRepo, { ...repo, per_page: 100 });
  // Label names ignore case
  const byLower = new Map(labels.map((label) => [label.name.toLowerCase(), label]));
  for (const device of registry.devices) {
    const name = labelOf(device);
    const style = labelStyle(device);
    const label = byLower.get(name.toLowerCase());
    if (!label) {
      core.info(`${repo.repo}: create ${name}`);
      await github.rest.issues.createLabel({ ...repo, name, ...style });
    } else if (label.name !== name || label.color !== style.color || (label.description || '') !== style.description) {
      core.info(`${repo.repo}: update ${label.name}`);
      await github.rest.issues.updateLabel({ ...repo, name: label.name, new_name: name, ...style });
    } else {
      continue;
    }
    await new Promise((resolve) => setTimeout(resolve, WRITE_DELAY));
  }
};

const unknownText = (unknown) =>
  [
    MARKER,
    'The device model below is not in the [list of known devices](https://asusrouter.vaskivskyi.com/devices/):',
    '',
    ...unknown.map((model) => `- \`${model.replace(/`/g, '')}\``),
    '',
    'Could you check the spelling and edit the issue if needed? The model name is on the label of the device or in its web panel',
    '',
    'If the model is correct, reply with `/model-correct` and it will be checked manually',
  ].join('\n');

module.exports = {
  Registry,
  confirmModel,
  labelOf,
  modelsOf,
  normalize,
  recheckIssues,
  relabelAll,
  section,
  syncIssue,
  syncLabels,
};
