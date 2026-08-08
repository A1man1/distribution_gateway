# Harbor Agent Investigation and Startup Notes

## Startup command

Run the built-in Oracle agent with debug logging:

```bash
harbor run --debug -p . -a oracle
```

## Investigation: Harbor path resolution

Investigated the path resolution issue in `tests/test_outputs.py`.

The test computes:

```python
ROOT / "solution" / "solve.sh"
```

In the failing environment this resolved to:

```text
/solution/solve.sh
```

This confirms that Harbor's verifier environment exposes the task's `solution/` directory at `/solution` for the Oracle flow.

The relevant runtime layout is:

```text
/tests
/solution
/app
```

## Dockerignore investigation

Both `tests/` and `solution/` were excluded by `.dockerignore`.

However:

- `/tests` was still available.
- `/solution` was not available to the custom agent.

Therefore `.dockerignore` is not the differentiating factor. Harbor injects these paths separately from the normal Docker build context.

## Oracle vs custom agent

The important distinction is the agent being used.

Harbor's Oracle agent has special access to `/solution`.

A custom agent, such as the Ollama/OpenCode agent, does not receive `/solution`.

This is intentional: exposing `/solution` to a normal task-solving agent would allow it to directly read the reference/solution files rather than solve the task.

Therefore the correct validation command is:

```bash
harbor run --debug -p . -a oracle
```

## Consequence for tests

Tests should not assume that `/solution` is available to arbitrary custom agents.

When running the Oracle verifier, `/solution/solve.sh` is available through the special Oracle setup.

For a custom agent, the task should rely on the task environment and verifier setup rather than expecting the agent runtime to access `/solution`.

## Final validation

A successful Oracle run should show:

```text
Trials:      1
Exceptions:  0
Mean:        1.000
Reward:      1.0
```

This confirms that the task, Docker environment, verifier, and solution work together correctly.

## Recommended command

```bash
harbor run --debug -p . -a oracle
```

Then inspect the generated job if required:

```bash
harbor view jobs
```
