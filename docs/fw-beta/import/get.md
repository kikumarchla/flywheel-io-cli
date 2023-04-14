# `import get`

Get details of an import operation and optionally follow its
progress until it completes.

{{usage}}

## Output options

| Option             | Value  | Description                               |
|--------------------|--------|-------------------------------------------|
| `--tree`           | (flag) | Display last import items in a hierarchy  |
| `--wait/--no-wait` | (flag) | Wait for the import to finish before exit |
| `--output`         | `text` | Human readable output                     |
|                    | `json` | Json output                               |
|                    | `yaml` | Output format                             |

By default the `get` command shows the current state of the import operation
and immediately terminates even if the import is still running. The `--wait`
option can be used to wait for the operation to complete.

When requesting `json` or `yaml` output along with the `--wait`, the output
will be sent to `stderr` in text mode until the import completes then the
final output will be sent to `stdout` in the requested format.

The `--tree` option can be used to visualize the data in a hierarchy to see how
it will look in Flywheel:

{{asciinema("import_get_tree.rec", rows="33")}}

## Logs

The logs of a completed import can be retrieved via `--logs FILE` option where
`FILE` is the destination filepath.

To display logs on the standard output use `--logs -`.
