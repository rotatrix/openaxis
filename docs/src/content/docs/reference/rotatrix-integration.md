---
title: Rotatrix Integration kit
description: Manifest schema and public Python manager API.
---

The Rotatrix Integration kit owns the public Python API for `manager_api: 1`.
Import these types from `rotatrix_integration.api`.

## Package manifest

The manifest below illustrates a Rhino package. The kit validates its schema
and stamps `kit_version` when building the archive.

```json
{
  "schema_version": 1,
  "id": "rotatrix.rhino",
  "name": "Rhino",
  "publisher": "Rotatrix",
  "version": "2.0.0",
  "variant": "win-x86_64",
  "supported_platforms": ["win-x86_64"],
  "manager_api": 1,
  "requires_rotatrix": ">=1.7.0-beta.1 <2.0.0",
  "requires_python": ">=3.12 <3.13",
  "application_support": "Supports Rhino 7, 8 and 9",
  "kit_version": "0.1.0"
}
```

`variant` is a name, not a platform selector. Compatibility uses the required
non-empty `supported_platforms` list; even `any` has no special meaning. Publication
checks that variants within a release have non-overlapping platform lists.
`kit_version` is informational and populated by the kit, never a runtime gate.

`id` identifies the integration across releases and platform variants; `version`
identifies this release. Follow the [publisher naming convention](/guide/rotatrix-integration/#1-what-the-package-contains)
when choosing an ID.
`name` and `publisher` are display text. `schema_version` identifies the manifest
format and `manager_api` identifies the manager contract. `requires_rotatrix` and
`requires_python` constrain the app and worker runtime; `supported_platforms`
explicitly lists supported operating systems and architectures. `application_support`
is a human-readable description; your manager checks actual application compatibility.
The requirement values above are illustrative and must match your tested package.

### Manual-target prompt

The optional `ui.json` field `manual_target_prompt` describes the Add target text
field. `prompt` is required; `example` and `help_text` are optional strings. Omit
the object to hide Add target. The manager's `add_target` method validates the
submitted text.

```json
{
  "manual_target_prompt": {
    "prompt": "Choose the application configuration folder.",
    "example": "D:/PortableApp/config",
    "help_text": "Start the application once to create this folder."
  }
}
```

## Package help

Optional root-level `help.md` contains UTF-8 Markdown, at most 256 KiB. Start it
with an H1 (`# Usage`); each H1 starts a disclosure section. H2 and deeper headings
remain in the section body. H1 headings inside fenced code blocks remain code.
Section IDs are lowercase titles with runs of non-word characters replaced by
hyphens and surrounding hyphens removed. IDs must be unique and nonempty.

Optional `ui.json` is a JSON object, at most 64 KiB. Its only current field is
`manual_target_prompt`, described above. Both files must resolve inside the package.
The builder copies and validates them without executing manager code. Neither is
included in the catalog manifest. Omit either file when it is not needed.

`Target.help` optionally lists section IDs relevant to that target. `None` selects
all sections; an empty tuple selects none. Document order determines display order.
Unknown IDs are rejected. Dynamic feedback belongs in target, scan, or operation
`messages`. The Open log viewer action opens Rotatrix’s shared viewer, which
discovers OpenAxis SDK session logs automatically.

Rotatrix displays help when the integration is installed in an application. The
first displayed section starts open, and the rest, including Logs, start closed.
Expansion choices live in React state while the page is mounted. They survive
scans and target operations, reset when the active package version changes, and
are discarded when the integration is removed. They are never written to disk.

## Entry point and execution context

The kit defines the manager API, worker entry point and JSON response validation.
Rotatrix launches and supervises production workers, including timeouts, output
limits, cancellation and process termination. The kit's `run` CLI is a local
development launcher that prints diagnostics to the terminal.

The kit owns this context type. Authors import it from `rotatrix_integration.api`;
they do not redeclare it in their package. Every package exports `create_manager`
from `manager/main.py`, as shown in the [author guide](/guide/rotatrix-integration/):

```python
from dataclasses import dataclass
from pathlib import Path
from logging import Logger

@dataclass(frozen=True)
class ManagerContext:
    package_root: Path
    development: bool
    logger: Logger
    package_hash: str | None = None
```

`package_root` is the extracted current directory or the selected development
directory. The manager locates its own files beneath it. `development` identifies
an unpacked source; normal installation still copies files. The logger sends
manager diagnostics to Rotatrix's logs. This is not an OS-access proxy: managers
use normal Python filesystem/registry APIs and privately bundled kit helpers.

Construction should initialize the manager, not scan applications or install
anything. The worker calls the factory only after Rotatrix has completed manifest/archive checks and
required trust acceptance. The manager must not import private Rotatrix modules.
It runs on Rotatrix's embedded Python; application payloads may use other runtimes.

## Target and result types

A target is a destination the manager can operate on. Keys are stable within the
integration, not globally unique; Rotatrix combines the integration ID and target
key when routing operations. Labels are presentation only. Return one target per
actual independently changeable installation scope, including shared runtime
slots, rather than pretending every application version has independent files.

```python
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

@dataclass(frozen=True)
class Action:
    enabled: bool
    reason: str | None = None

@dataclass(frozen=True)
class Target:
    key: str
    label: str
    installation: Literal["absent", "installed", "development", "unknown"]
    installed_version: str | None
    install: Action
    uninstall: Action
    install_dev: Action
    destination: str | None = None
    open_path: Path | None = None
    needs_reinstall: bool = False
    installed_package_hash: str | None = None
    manual_references: tuple[str, ...] = ()
    messages: tuple[str, ...] = ()
    help: tuple[str, ...] | None = None

@dataclass(frozen=True)
class ScanResult:
    targets: tuple[Target, ...]
    messages: tuple[str, ...] = ()


@dataclass(frozen=True)
class AddedTarget:
    reference: str
    target: Target

@dataclass(frozen=True)
class OperationResult:
    messages: tuple[str, ...] = ()


class IntegrationError(Exception):
    """Expected failure; message is suitable for the user."""
```

`ScanResult.targets` is ordered by installation preference. Return the most
preferred location first; for versioned applications, compare application versions
numerically and return newest first (for example, 5.0, 4.10, 4.9). Keep ties stable
and put unavailable locations last. Rotatrix preserves this order in the target
list and selection dialog.

After adding or switching a package, Rotatrix preselects existing regular
installations. If every location is absent, it selects only the first location
with Install enabled. Development links and unknown installations require an
explicit selection. The user can change the selection before installing.

`installation` describes the component state, not the installation mechanism.
`installed` includes copied files, registry registration, manifests or combinations
of them. `development` identifies an intentional development-source reference,
whether implemented with a symlink, registry value or application configuration.
Development links report `installed_version=None` and `installed_package_hash=None`;
the kit clears these fields at the worker boundary. Rotatrix shows Dev link instead
of a version. With a regular package active, replacing a dev link is shown as
Install needed with a primary Install action; replacement remains an explicit choice.
The manager owns those mechanisms; Rotatrix does not dispatch by installer type.
`absent` means no component is installed; `unknown` means inspection cannot establish
a usable state. An installed component may have an unknown version; `installed_version=None` does not by itself mean
that nothing is installed.

One release version applies to the package, manager and every application component
it supplies, including different runtime builds and platform variants. Component
version metadata must report the package manifest's `version`. A manager-only
change still creates a new release with that version stamped into its components,
even when their functional code is unchanged.

Rotatrix derives the version an Install would apply from the active package,
never the pending catalog selection. `Target` only reports the version actually
installed in the application. Legacy installed versions may use older conventions;
the manager still recognizes their files and validates whether replacement is safe.

Rotatrix derives the intended operation from that state rather than requesting a
separate effect field from the manager. Enabled actions remain a prerequisite:

| Reported state | Derived behavior |
| --- | --- |
| `absent` | Install |
| `installed`, equal SemVer, matching hash and no detected repair | Reinstall |
| `installed`, equal SemVer, missing/different hash or `needs_reinstall` | Repair |
| `installed`, recognized SemVer older than the active package | Install an upgrade |
| `installed`, recognized SemVer newer than the active package | Install a downgrade, requiring confirmation |
| `development` | Explicitly confirm replacement of the development link |
| `unknown`, or an installed version is missing or not recognized SemVer | Explicitly confirm an unknown replacement; exclude from automatic updates |

Compare versions using SemVer precedence, not lexical ordering or guesses about
legacy formats. Automatic combined updates skip matching installations, development
links, downgrades and unknown replacements. The manager handles checks specific
to changing the application's files or settings. A disabled action includes a reason, such as an unsupported
application runtime, missing payload or unrecognized existing installation.
Uninstall can remain enabled when Install is disabled.

For the existing UI, `destination` is a display string, which can be a folder or
registry key. `open_path` is present only when opening a local filesystem location
is meaningful; never turn an arbitrary destination string into a shell command.
For registry-based installation, show the registry key as `destination` and use
`open_path` for the folder containing the registered component.
Set `needs_reinstall=True` when an installed component no longer matches the
application's runtime or configuration. Keep its actual `installed_version`.
At the same version, Rotatrix offers Repair and includes the repair in combined
updates. A newer package still offers Update; development links and downgrades
remain explicit choices. Legacy first-party versions such as
`1.6.0b3-a3b3e4f` compare as `1.6.0-beta.3+a3b3e4f`, retaining their original display text.
Per-target messages explain shared scope, errors or required application setup.
Global scan messages cover search locations or detection issues affecting all rows.
No results without errors means no targets detected; a scan failure is not absence.

### Identify the installed package

`context.package_hash` is the full SHA-256 of the package ZIP verified by Rotatrix.
It identifies the exact artifact, including manager and help changes. Development
folders have `None`; CLI runs can supply `--package-hash` for an extracted ZIP.

Use the kit's installation helpers for regular copies. Choose a directory owned by
the integration; for registry registration, use the registered component directory.

```python
from rotatrix_integration.installation import read_package_hash, write_installation_stamp

# After successfully copying the component (or in its staging directory):
write_installation_stamp(installed_folder, self.context)

# In the Target returned by scan, alongside the actual installed_version:
installed_package_hash=read_package_hash(installed_folder)
```

The helpers write `.rotatrix-installation.json` with the integration ID, package
version and package hash. Include this file in uninstall cleanup. Report its hash
only for a recognized regular installation; development links have no fixed hash.
Missing or unreadable stamps return `None`.

At equal versions, a missing or different installed hash produces `repair` when
the active package has a hash. Matching hashes still allow `needs_reinstall=True`
for other detected problems. Version differences continue to produce `upgrade` or
`downgrade`. Rotatrix shows **Install needed** for all three, with a primary Update,
Downgrade or Repair action. Matching installations offer an ordinary Reinstall.
The stamp records provenance; it does not check installed files for corruption.
Rebuild packages to include these helpers and the updated worker. Older vendored
kits that omit `installed_package_hash` continue using version-based comparisons.

The kit supplies these value types and validates returned shapes at the app
boundary. Because helpers/types may be privately bundled, the contract is
structural: do not require class identity with an app-installed copy of the kit.
These Python types exist inside the worker. The kit converts them to the bounded
JSON responses; no integration-owned Python objects cross into the
Rotatrix app process.

For example, a scan can return this ordinary uninstalled target:

```python
Target(
    key="sketchup:2026",
    label="SketchUp 2026",
    installation="absent",
    installed_version=None,
    install=Action(True),
    uninstall=Action(False, "The integration is not installed."),
    install_dev=Action(False, "No development source is available."),
    destination=r"C:\Users\example\AppData\Roaming\SketchUp\SketchUp 2026\SketchUp\Plugins",
)
```

The destination above is illustrative; the manager discovers the actual path.
The active package heading identifies the version to install; an uninstalled
target shows its empty installed-version state and Install action.

## Packaging built components

`rotatrix_integration.packages.assemble(root, payload, *, version=None,
prepare=None, manifest_updates=None)` combines the manifest, manager, optional
help and built payload into `root/dist/<name>-<version>-<variant>.rotatrix.zip`.
The name is the final segment of the integration ID. The kit validates the result
and vendors its worker. Success atomically replaces that local artifact; other
versions remain untouched.

The optional `prepare(stage, version)` callback stamps application-specific
metadata in the staged copy. `version` overrides the source manifest for this
artifact. `manifest_updates` supplies build-specific fields such as variant and
supported platforms; the resulting manifest is validated.

```python
import argparse
from pathlib import Path
from rotatrix_integration.packages import assemble

parser = argparse.ArgumentParser()
parser.add_argument('--version')
args = parser.parse_args()

def prepare(stage, version):
    (stage / 'payload/MyExtension/VERSION').write_text(version, encoding='utf-8')

root = Path(__file__).resolve().parent
print(assemble(root, root / 'build/payload', version=args.version, prepare=prepare))
```

Run this script with `--version 2.0.0-alpha.1` for an upgrade-test artifact, then
without the override for the source version. Source files stay unchanged.
Compilation and dependency assembly remain author-owned. Test the exact ZIP
before publishing; app release bundling consumes published artifacts separately.

The lower-level `build(root, output, includes=(), *, version=None, prepare=None)`
accepts an assembled package root and an explicit output path. The CLI's
`build ROOT OUTPUT --include payload --version VERSION` changes the manifest only;
application metadata must already match. Use the Python callback when payload
metadata also needs stamping.

## Methods the author implements

```python
from typing import Protocol

class IntegrationManager(Protocol):
    def scan(self, manual_references: tuple[str, ...]) -> ScanResult:
        ...

    def install(self, target: Target) -> OperationResult:
        ...

    def uninstall(self, target: Target) -> OperationResult:
        ...

    # Optional capabilities: the kit base class provides the defaults below.
    def add_target(self, value: str) -> AddedTarget:
        raise IntegrationError("Manual targets are not supported.")

    def install_dev(self, target: Target) -> OperationResult:
        raise IntegrationError("Development links are not supported.")

```

The `BaseIntegrationManager` provides these optional defaults.
It is not required inheritance.
Implementations may use their own classes if they satisfy the contract.

| Method | Inputs, obligations and result |
| --- | --- |
| `scan` | Inspect automatic destinations plus all saved manual references. Do not install, repair registrations or create application config as a side effect. Return deduplicated target records and capability decisions. |
| `install` | Use the resolved target to copy/register the current component; report file or registration failures and perform any application-specific checks needed at mutation time. The same method handles install, reinstall and explicit version replacement. |
| `uninstall` | Use the resolved target to remove only recognized integration-owned files/registrations. Support recognized older/newer installed versions. An already absent owned component is a successful no-op. |
| `add_target` | Validate and normalize user input without installing. Return the string reference to save and its detected target, or raise IntegrationError. Rotatrix persists the reference only on success and rescans. |
| `install_dev` | Separate opt-in operation to create a development link; must not be selected implicitly by `install`. Revalidate link source/destination and verify the result. |

Only `scan`, `install` and `uninstall` require application-specific implementation.
A manager without an installable payload still implements the methods but reports
Install disabled with a reason. Every request constructs a new manager. For an
install/uninstall/development-link request, the runner first calls `scan` with the
saved references in that same worker to resolve the target and recheck capabilities,
then passes the selected `Target` object directly to the method. The kit rejects
unknown or duplicate keys and disabled actions.

Managers may extend `Target` with application-specific data, such as a discovered
registration path or runtime choice. The kit passes the original object from that
worker's scan, so these details remain available during installation. Only the
public `Target` fields are serialized back to Rotatrix; extra attributes stay in
the worker. No integration-specific object is reconstructed from app-provided JSON.
After a mutation, the kit calls `scan` again and returns its public results along
with the operation outcome.

Manual references are opaque strings. `scan` returns the references responsible
for each target in `manual_references`, allowing Rotatrix to forget the right saved
entry without parsing it. Multiple references and automatic detection may resolve
to one key. For an invalid saved reference, return a target with that reference,
unknown installation, disabled mutation actions and a useful message; it remains
forgettable. A scan exception must not erase stored references. References and
keys should remain usable across manager versions; unsupported references remain
visible rather than being silently migrated or dropped.

Help Markdown renders text and HTTPS links with raw HTML and scripts disabled.
Images and videos are not rendered. Both first-party and third-party packages
use this content contract, so their instructions update with the package.
