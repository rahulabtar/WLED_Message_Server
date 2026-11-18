# GitHub portfolio presentation

Keep this project on the personal profile and pin it there. A separate GitHub
organization is optional if several projects later share a product or team;
this repository can tell a complete project story on its own.

## Repository front page

- Suggested About description: **Browser-to-LED message board with Flask,
  SQLite-backed playback scheduling, and Raspberry Pi deployment.**
- Suggested topics: `python`, `flask`, `sqlite`, `wled`, `raspberry-pi`, `iot`,
  `led-matrix`, `message-board`.
- Pin the repository on the personal profile and link it from the profile README.
- Add one real board photo or short demo near the top of the project README.
  Show the form, preview, and physical result with a synthetic message such as
  “Hello from the web.” Crop private surroundings and hide visitor information.
- Use a project explanation or recorded demo as the portfolio link. Link to a
  live submission form only after access and abuse controls are configured.
- Choose a license deliberately before adding a license file; none is currently
  included. Do not claim an open-source license until one has been selected.

## GitHub settings to review

These are maintainer actions, not settings enabled by these documentation files.

- Enable dependency graph, Dependabot alerts, and Dependabot security updates.
  The checked-in Dependabot configuration also proposes weekly package updates.
- Enable secret scanning and push protection where available, and review alerts
  for existing history. A local text search is not a complete secrets audit.
- Enable private vulnerability reporting so the reporting path in `SECURITY.md`
  is available.
- Consider CodeQL default setup for Python and a branch ruleset requiring review
  and passing checks once a CI workflow exists. Do not advertise checks that
  have not been configured and run successfully.

GitHub's [repository security quickstart](https://docs.github.com/en/code-security/getting-started/quickstart-for-securing-your-repository)
describes these features and their availability.

## Keep the project easy to browse

The root README explains the experience and engineering choices. `docs/` holds
short explanations; `raspberry_pi/` holds operational instructions; `SECURITY.md`
describes real security boundaries. Avoid a large source-directory reorganization
just for presentation: the deployment scripts depend on the current layout.

Useful next improvements are request abuse controls, private confirmation URLs,
an explicit retention policy, and CI running the existing mocked-hardware tests.
List these as future work rather than implemented features.
