# `login`

Most commands involving data access require you to be logged in to Flywheel. You
can generate an API key on the UI / Profile page. To login with the CLI, run
`fw-beta login` and enter the key when prompted - this will store the creds in
`~/.fw/config.yml` for subsequent calls:

{{asciinema("login.rec", rows="8")}}

To check whether you are logged in:

```bash
fw-beta login --status
```

{{usage}}

## Profiles

Logging in to and switching between multiple Flywheel instances with the CLI is
possible via named profiles. When using *any* `fw-beta` command including `login`,
you can specify a profile to use (instead of `default`) as a top-level option or
by setting `FW_CLI_PROFILE`:

```bash
fw-beta --profile my-profile login
# or
FW_CLI_PROFILE=my-profile \
fw-beta login
```

Note that logging in to additional profiles as above only stores the credentials.
The `--profile` option (or envvar) needs to be specified on every command run in
order to override the `default` profile.

Use the `--list` option to display all stored login profiles:

```bash
fw-beta login --list
```

## Automation

To use `fw-beta` in scripts without prompting for the API key, simply set the
`FW_CLI_API_KEY` envvar before invoking `fw-beta login`:

```bash
FW_CLI_API_KEY=site.flywheel.io:4PIk3ywQZ9REx4mp13 \
fw-beta login
```

## Logging out

Check out the [`fw-beta logout`](/fw-beta/logout) command for removing stored creds.
