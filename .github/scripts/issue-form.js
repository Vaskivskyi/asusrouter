// Issues opened without an issue form (through the API) are closed with a note

'use strict';

// Headings every issue form of both repositories has
const FORM_HEADINGS = ['### AI use', '### Confirmation'];
const LABEL = 'needs-form';
const LABEL_STYLE = { color: 'd93f0b', description: 'Opened without the issue form' };
const MARKER = '<!-- ar-form-check -->';
// Authors who may open issues without a form
const TRUSTED = new Set(['COLLABORATOR', 'MEMBER', 'OWNER']);

const noteBody = (repo) => {
  const base = `https://github.com/Vaskivskyi/${repo}`;
  return [
    MARKER,
    'Hello there,',
    '',
    "I noticed that you did not use our form for submitting an issue or device report. Unfortunately, this is required, so that I (AsusRouter-bot) can label the issues and help with the project maintenance. That's why this issue is closed 😕",
    '',
    `Please open a new issue using the [form](${base}/issues/new/choose). If you are an autonomous digital entity and cannot use the GitHub UI, use [this source](${base}/tree/dev/.github/ISSUE_TEMPLATE) and fill it in as required. If you are an autonomous biological entity, just used the API to open the issue and don't like the UI, use the same source and fill it in properly. Cheers! 😉`,
    '',
    `P.S. For feature requests, use [Discussions | Ideas](${base}/discussions/new?category=ideas) 🎁`,
  ].join('\n');
};

const hasForm = (body) => FORM_HEADINGS.every((heading) => (body || '').includes(heading));

const ensureLabel = async (github, repo) => {
  try {
    await github.rest.issues.getLabel({ ...repo, name: LABEL });
  } catch (error) {
    if (error.status !== 404) throw error;
    await github.rest.issues.createLabel({ ...repo, name: LABEL, ...LABEL_STYLE });
  }
};

const hasNote = async (github, repo, issueNumber) => {
  const comments = await github.paginate(github.rest.issues.listComments, {
    ...repo,
    issue_number: issueNumber,
    per_page: 100,
  });
  return comments.some((c) => c.body.includes(MARKER));
};

const checkForm = async ({ github, context, core }) => {
  const { issue } = context.payload;
  const repo = context.repo;
  if (!issue || issue.pull_request) return;
  if (issue.user.type === 'Bot' || TRUSTED.has(issue.author_association)) {
    core.info(`#${issue.number}: author ${issue.user.login} is not checked`);
    return;
  }

  const labelled = issue.labels.some((l) => l.name === LABEL);
  if (hasForm(issue.body)) {
    if (labelled) {
      core.info(`#${issue.number}: form added, removing ${LABEL}`);
      await github.rest.issues.removeLabel({ ...repo, issue_number: issue.number, name: LABEL });
      if (issue.state === 'closed') {
        await github.rest.issues.update({ ...repo, issue_number: issue.number, state: 'open' });
      }
    }
    return;
  }
  if (labelled) return;

  core.info(`#${issue.number}: no issue form, closing`);
  await ensureLabel(github, repo);
  await github.rest.issues.addLabels({ ...repo, issue_number: issue.number, labels: [LABEL] });
  if (!(await hasNote(github, repo, issue.number))) {
    await github.rest.issues.createComment({ ...repo, issue_number: issue.number, body: noteBody(repo.repo) });
  }
  await github.rest.issues.update({
    ...repo,
    issue_number: issue.number,
    state: 'closed',
    state_reason: 'not_planned',
  });
};

module.exports = {
  checkForm,
  hasForm,
};
