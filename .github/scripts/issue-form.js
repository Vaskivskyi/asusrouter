// Issues opened without an issue form (through the API) get a label and a note

'use strict';

// Headings every issue form of both repositories has
const FORM_HEADINGS = ['### AI use', '### Confirmation'];
const LABEL = 'needs-form';
const LABEL_STYLE = { color: 'd93f0b', description: 'Opened without the issue form' };
const MARKER = '<!-- ar-form-check -->';
// Authors who may open issues without a form
const TRUSTED = new Set(['COLLABORATOR', 'MEMBER', 'OWNER']);

// What the form asks for, per repository
const DETAILS = {
  asusrouter: 'the router model, firmware, library version and logs',
  'ha-asusrouter': 'the router model, firmware, integration version and diagnostics',
};

const hasForm = (body) => FORM_HEADINGS.every((heading) => (body || '').includes(heading));

const noteBody = (repo) =>
  [
    MARKER,
    `Hey. This issue was opened without the issue form, so some details I need are missing. Please edit it and add ${DETAILS[repo] || DETAILS['ha-asusrouter']} (or open a new one with the form). Feature ideas go to Discussions`,
  ].join('\n');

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
    }
    return;
  }
  if (labelled) return;

  core.info(`#${issue.number}: no issue form`);
  await ensureLabel(github, repo);
  await github.rest.issues.addLabels({ ...repo, issue_number: issue.number, labels: [LABEL] });
  if (!(await hasNote(github, repo, issue.number))) {
    await github.rest.issues.createComment({ ...repo, issue_number: issue.number, body: noteBody(repo.repo) });
  }
};

module.exports = {
  checkForm,
  hasForm,
};
