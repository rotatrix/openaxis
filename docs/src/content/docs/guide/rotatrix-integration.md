---
title: Package and distribute an integration
description: Package an application component with a Python manager for detection, installation and development links.
---

## Packaging workflow

### What you are building

Suppose you already have a Rhino extension that lets users navigate with Rotatrix.
You want users to find Rhino in Rotatrix, install that extension, and update or
remove it later. This guide explains how to provide that management experience.
It assumes you can already build your application component; implementing its
navigation behavior is a separate task.

An integration package brings together three things:

- **Your application component:** the extension or other files the application runs.
- **Your manager:** Python code that finds supported application installations,
  reports their state, and installs or removes your component.
- **A manifest:** information Rotatrix can read about the package before running
  its manager, including its identity, version and compatibility requirements.

The Rotatrix Integration kit supplies the Python API and packaging tools. You
implement the application-specific methods. Rotatrix supplies the screens and
buttons, calls your manager through the kit, and displays the results. Your manager
uses ordinary Python APIs and bundled helpers to work with the application.

Adding a package to Rotatrix makes its manager available. Installing into Rhino
uses that manager to set up the application component. These are separate steps:
a user can add the package and inspect detected targets before installing anything.

The following workflow explains how these pieces fit together. Focused recipes
cover additional capabilities. Snippets illustrate the SDK, with comments
marking application-specific work to supply.

### How a user action reaches your code

Rotatrix calls the kit through a worker process; the kit calls your Python methods.
The diagram follows adding a package and then installing its component into Rhino.
“Application files/settings” includes registration on disk or in the registry;
it does not imply that Rhino must be running.

```mermaid
%%{init: {"themeVariables": {"noteBkgColor": "transparent", "noteBorderColor": "transparent", "noteTextColor": "#17212b"}}}%%
sequenceDiagram
    actor User
    participant App as Rotatrix app
    participant Kit as Kit runner
    participant Manager as Your manager
    participant Files as Application files/settings
    User->>App: Add integration
    App->>App: Validate and activate package
    App->>Kit: Start scan worker
    rect rgb(235, 245, 255)
        Note over Kit,Files: Worker process 1 — initial scan
        Kit->>Manager: create_manager(context)
        Kit->>Manager: scan(...)
        Manager->>Files: Inspect application and component
        Files-->>Manager: Current state
        Manager-->>Kit: ScanResult with targets
    end
    Kit-->>App: JSON result, worker exits
    App-->>User: Show Rhino 8 with Install
    User->>App: Install on Rhino 8
    App->>Kit: Start installation worker
    rect rgb(240, 250, 235)
        Note over Kit,Files: Worker process 2 — installation
        Kit->>Manager: create_manager(context)
        Kit->>Manager: scan(...)
        Manager-->>Kit: Fresh targets and allowed actions
        Kit->>Kit: Look up target by key and check approved action
        Kit->>Manager: install(target)
        Manager->>Files: Install component and register it
        Manager-->>Kit: OperationResult
        Kit->>Manager: scan(...)
        Manager->>Files: Inspect application and component
        Files-->>Manager: Current state
        Manager-->>Kit: ScanResult with updated targets
    end
    Kit-->>App: Operation outcome and refreshed targets, worker exits
    App-->>User: Show Reinstall and Uninstall
```

Each shaded box groups one worker's work. The kit and manager run in that worker;
Rotatrix and the application files remain outside it. The kit translates Python
results into JSON for Rotatrix. Uninstall follows the same scan/action/scan sequence;
Update all repeats it for each target.

### 1. What the package contains

Prepare a directory containing the manifest, manager and built application component.

```text
rhino-integration/
  manifest.json       Package identity, version and requirements
  manager/main.py     Python entry point for your manager
  help.md             Optional Markdown instructions; H1 headings become sections
  ui.json             Optional UI configuration
  payload/...         Built Rhino component and its dependencies
```

The manifest, manager entry point and optional help index have fixed paths. Choose a payload layout
that suits your integration. Use the [manifest reference](/reference/rotatrix-integration/#package-manifest)
for exact fields. The same package can contain manager code for several operating
systems when its contents support them; installation mechanisms belong in that
manager code.

Choose an integration `id` in the form `<publisher>.<integration>`. Use your GitHub
username or organization name as the publisher prefix, such as `alice.rhino` or
`acme.sketchup`. If you do not use GitHub, choose another stable publisher name.
Use lowercase letters, digits and hyphens within each part. The `rotatrix.*`
prefix is reserved for official integrations.

Keep the ID unchanged across releases and platform variants, even if your GitHub
account is renamed. The prefix is a naming convention; it does not verify account
ownership. The separate `name` field is the friendly display name, such as "Rhino".

For example, these fields identify the official Rhino package (a manifest fragment; see the
reference for the complete required record):

```json
{
  "id": "rotatrix.rhino",
  "name": "Rhino",
  "version": "2.0.0"
}
```

### 2. How the kit creates your manager

The kit constructs a manager at the start of each worker request by calling your
`create_manager` factory. Define the class and factory in `manager/main.py`:

```python
from rotatrix_integration.api import BaseIntegrationManager, ManagerContext


class MyRhinoManager(BaseIntegrationManager):
    def __init__(self, context: ManagerContext):
        self.context = context


def create_manager(context: ManagerContext) -> MyRhinoManager:
    return MyRhinoManager(context)
```

`MyRhinoManager` is your class; `ManagerContext` comes from the kit. The context
provides `package_root` for locating package files and a logger for diagnostics.
Each worker gets a new manager, so persistent installation state comes from the
application's files and settings. Construction stores the context; the kit calls
the methods below to perform the work.

### 3. How your manager reports targets

A **target** is an application installation or shared installation location your
manager can operate on. For example, a Windows user with Rhino 8 and Rhino 9 can
have a target for each. Finding a target does not mean your component is installed:
a freshly installed application should still appear with an Install action.

Implement `scan` to find these targets and inspect their current state. It returns
`ScanResult` containing `Target` records. Each record tells Rotatrix what to display:
a stable key, a readable label, whether your component is installed, and which
actions are available. Rotatrix builds the target rows from those results.

The following excerpt from `MyRhinoManager.scan` returns a detected Rhino 8
installation without our component. Your detection code supplies the actual state;
scanning only reads application state.

Each target has a `key`: an identifier your manager assigns to that installation.
Here, `"rhino:8.0"` identifies the user's Rhino 8 target. When the user clicks
Install on its row, Rotatrix sends that key to the worker. The kit finds the target
in its fresh scan and passes the target object to `install(target)`. Keep the key stable across scans;
`label` is the human-readable name shown in the row.

```python
from rotatrix_integration.api import Action, ScanResult, Target

target = Target(
    key="rhino:8.0",
    label="Rhino 8",
    installation="absent",  # "absent", "installed", "development", or "unknown"
    installed_version=None,  # e.g. "2.0.0-beta.1"; None if absent or version unknown
    install=Action(True),
    uninstall=Action(False, "The component is not installed."),
    install_dev=Action(True),
)
return ScanResult(targets=(target,))
```

For multiple locations, return them in preferred installation order, with newer
application versions first. Rotatrix uses this order in the list and selects the
first installable location by default when none has an integration installed.

This example assumes development output is prepared. The
[development recipe](#develop-an-integration-locally)
explains how to implement the `install_dev(target)` method behind that action.

Installation state and version answer different questions. For example,
`installation="installed", installed_version=None` means the manager found the
component but could not determine its version. `installation="unknown"` means it
could not establish the installation state itself, such as a broken registration.
A development link can also exist without a version. A missing version alone
therefore does not mean the component is absent.

Rotatrix renders that result below. Annotations connect the visible elements to
the returned fields. The active package version is also the component version
that Install will apply.

```text
Active in Rotatrix · 2.0.0                  <- Active package, not scan output
Detection and installation below use this version.
  Detected targets
  Rhino 8                                 <- Target.label
    Installed integration: —              <- installation="absent"
    [Install]                             <- install.enabled=True
```

Optional fields add detail: `destination` supplies a location label, `open_path`
enables Open, and `messages` supplies target-specific notices. `ScanResult.messages`
appears in the overall detection area. See the [target reference](/reference/rotatrix-integration/#target-and-result-types)
for the complete fields.

### 4. How your manager installs the component

When the user clicks Install, the kit scans, selects the target by key and checks
that the action is allowed. It then calls `install(target)` with that target object.
Your manager performs the application's file and registration changes and returns
an `OperationResult` containing any messages for the user.

These `MyRhinoManager` method excerpts use TODO comments for the installation and
removal code you supply:

```python
from rotatrix_integration.api import OperationResult, Target


def install(self, target: Target) -> OperationResult:
    # TODO: Implement Rhino installation here:
    # - Copy the integration files to their installation location.
    # - Configure Rhino to load them.
    # - Raise IntegrationError if installation fails.

    return OperationResult(
        messages=("Restart Rhino to load the component.",),
    )


def uninstall(self, target: Target) -> OperationResult:
    # TODO: Implement Rhino removal here:
    # - Remove this target's registration for our component.
    # - Remove owned files that no other installation uses.
    # - Raise IntegrationError if removal fails.

    return OperationResult()
```

Handle errors from copying or registration, including changes since the scan such
as files becoming locked. The [recovery recipe](#report-a-failure-and-recover-on-the-next-operation)
covers partial failures and cleanup.

### 5. How the kit refreshes the UI

After installation, the kit calls `scan(...)` again on the same
manager. This inspects the application's current state after the changes. The kit
returns both the operation outcome and refreshed targets to Rotatrix, then exits.

The operation result supplies the restart notice.
The subsequent scan supplies the installed state and available actions:

```text
Active in Rotatrix · 2.0.0                  <- Same active package
Detection and installation below use this version.
  Detected targets
  Rhino 8 · Installed: 2.0.0               <- label + installed_version
    [Reinstall] [Uninstall]                <- Matching state + enabled actions
    Restart Rhino to load the component.  <- OperationResult.messages
```

The target now reports `installation="installed"` and `installed_version="2.0.0"`.
With matching versions and both actions enabled, Rotatrix offers Reinstall and
Uninstall. Those buttons call `install(target)` and `uninstall(target)` respectively.

For comparison, if the active manager would replace an older component, the target
can report `installed_version="1.9.0"` while the
active package is version `2.0.0`. Rotatrix then shows:

```text
Active in Rotatrix · 2.0.0
Detection and installation below use this version.
  Detected targets
  Rhino 8 · Installed: 1.9.0
    Install version: 2.0.0                 <- Active package version, shown because versions differ
    [Install] [Uninstall]
```

Rotatrix compares the installed and active package versions to choose the action
label and any required confirmation. Operation and refresh outcomes are separate:
a successful installation followed by a failed scan reports a refresh error.

### 6. Try your integration locally

Add your unpacked directory in Rotatrix. Check that the detected application
appears, install the component, and verify it works in the application. Back in
Rotatrix, check that rescanning reports the installed state and that Uninstall
removes the component.

Edit your manager and choose **Rescan** to try the new code. The next operation
reads the updated source. Normal Install exercises the production installation
path; the [development recipe](#develop-an-integration-locally)
covers working directly with application-component source or build output.

Once the unpacked integration works, [build a package](#build-and-test-a-package)
and repeat the workflow using **Add from file...**. This checks that the ZIP
contains everything needed without your checkout. Building and testing locally does not require publishing the package.

## Recipes

These focused tasks extend or adapt a manager. Use the ones your integration needs;
the overview supplies the end-to-end context.

### Carry application-specific data in a target

Scanning may discover information an action needs, such as an installation folder
or an application version. Extend `Target` to carry it alongside the fields
Rotatrix displays:

```python
from dataclasses import dataclass
from pathlib import Path
from rotatrix_integration.api import Target


@dataclass(frozen=True, kw_only=True)
class MyRhinoTarget(Target):
    folder: Path
    rhino_version: str
```

When constructing a target in `scan`, supply `folder` and `rhino_version` together
with its key, label, state and actions. The kit passes that same object to the
selected method, so it can use the discovered values directly:

```python
from rotatrix_integration.api import OperationResult


def install(self, target: MyRhinoTarget) -> OperationResult:
    # TODO: Copy the component to target.folder and configure
    # target.rhino_version to load it.

    return OperationResult(messages=("Restart Rhino to load the component.",))
```

Only the standard `Target` fields are serialized for Rotatrix. Your extra fields
stay in the worker and are rediscovered on the next request. Choose fields that
fit your application; `folder` and `rhino_version` are example-defined.

To check the flow, scan two targets with different folders and install into one.
Confirm that the action receives the selected target's folder and changes only
that installation.

### Manually added installation targets

A user may have a portable Blender installation that automatic detection misses.
Add `manual_target_prompt` to the optional root-level `ui.json` to show an **Add target (+)** button beside
Detected targets. Clicking it opens a text field with your prompt. Rotatrix passes
the submitted string to `add_target`, which validates it and returns the target
plus a string reference to save.

Create `ui.json`:

```json
{
  "manual_target_prompt": {
    "prompt": "Enter the path to your portable Blender installation.",
    "example": "D:/PortableApps/Blender"
  }
}
```

Implement the validation method. `inspect_application` stands for your own
application inspection code, omitted here:

```python
from pathlib import Path
from rotatrix_integration.api import AddedTarget, IntegrationError


def add_target(self, value: str) -> AddedTarget:
    path = Path(value).expanduser().resolve()
    if not path.is_dir():
        raise IntegrationError("Choose an existing application directory.")
    reference = str(path)
    target = self.inspect_application(path, manual_reference=reference)
    return AddedTarget(reference=reference, target=target)
```

`inspect_application` checks that the directory contains a supported Blender
installation and returns its target. Adding the target makes it available for
Install. It leaves the application files unchanged.

Rotatrix saves `AddedTarget.reference` locally and passes the saved strings to
`scan(manual_references)`, including after restart or package replacement. In your
scan, inspect those locations alongside automatically discovered installations:

- Use stable target keys to merge results that identify the same installation.
- Include each contributing saved reference in `Target.manual_references`, so
  Rotatrix can associate the row with the user's saved entries.
- Keep missing or unsupported references visible with a useful message and disabled
  actions, allowing the user to correct or forget them.

The reference is an opaque string owned by your manager; a normalized path suits
this example. Keep references readable across manager versions. They remain in
local state after Remove from Rotatrix, so re-adding the integration restores them.

**Forget target** removes its saved reference. **Uninstall** removes its application
component and preserves that reference. A target still found automatically remains
visible after its manual reference is forgotten.

To check this flow, add a portable installation, restart Rotatrix and confirm it
reappears. Then forget it and confirm that its application files remain intact.

### Develop an integration locally

Add your source directory with **Add unpacked directory...** to work on the manager
and application component without rebuilding a ZIP for every edit. Rotatrix reads
its `manifest.json` and `manager/main.py`, validates the manifest, and records the
source directory as the active package. The manager receives that directory in
`context.package_root` and `context.development=True`. Rotatrix labels it
Development and excludes it from automatic catalog updates.

Prepare a component the application can load before installing a development link.
For Python, we recommend linking both your component source and vendored dependency
source, including OpenAxis. One possible prepared directory is:

```text
.dev/application-component/
  component modules       Links to your Python source
  _vendor/openaxis/        Link to the OpenAxis package source
  other dependencies      Compatible package links, copies or wheels
  application manifest    Generated for this prepared component
```

Choose a layout that fits your application. Links point to importable package files;
native dependencies still need to match the application's Python/runtime. Blender's
[preparation script](https://github.com/rotatrix/rotatrix/blob/master/integrations/blender/dev-prepare.sh) demonstrates source links,
dependency wheels and a generated manifest. For C# or C++, build into a stable
output directory that the application can link to or register. Rhino's
[bootstrap](https://github.com/rotatrix/rotatrix/blob/master/integrations/rhino/dev.sh) and
[rebuild script](https://github.com/rotatrix/rotatrix/blob/master/integrations/rhino/dev-build.sh) illustrate that workflow.
Preparation and compilation are author-run steps.

Expose the prepared component through `install_dev(target)` and enable the target's
`install_dev` action when linking is supported and the required files are available:

```python
def install_dev(self, target: Target) -> OperationResult:
    # TODO: Link this target to the prepared development component,
    # using a filesystem link or the application's registration mechanism.
    # Raise IntegrationError if the source is missing or linking fails.

    return OperationResult(messages=("Reload the component in the application.",))
```

**Install development link** calls this method. Subsequent scans report
`installation="development"`. **Install** continues to use the production
copy/registration path, so you can test both behaviors from the same unpacked
integration. Replacing a development link with a copy requires an explicit action.
Uninstall removes the link or registration while preserving its source files.
The kit will provide reusable preparation, copying and link helpers; their exact
signatures remain to be specified.

After editing manager code, choose **Rescan** to load the updated source in a new
worker. If importing or scanning fails, correct the source and retry. For application
component edits, use the application's reload action; compiled components need a
rebuild first, and some changes require restarting the application. These are
explicit development steps. Removing the integration from Rotatrix preserves the
source directory; if that directory goes missing, Rotatrix reports a load error.

Check the workflow by editing a linked dependency and reloading it in the application.
Then test normal Install and [build a package](#build-and-test-a-package). Both must
produce a complete, independent copy of the component and its runtime dependencies.
Materialize the intended linked files into release staging, and test the packaged
installation with the source checkout unavailable.

### Write sectioned help

An integration can provide Usage, Manual installation, Troubleshooting, or other
help sections. Rotatrix renders each as a disclosure section below the detected
targets. Write one root-level `help.md`:

```markdown
# Usage

Connect Rotatrix and open your application.

## Navigation

Use the shared navigation profile.

# Troubleshooting

Check the application logs.
```

Each H1 heading starts a section, in document order. Lower-level headings remain
inside that section. Start the document with an H1 heading. Section IDs derive
from lowercase titles with punctuation/spaces replaced by hyphens: “Manual
installation” becomes `manual-installation`. Keep titles stable when a manager
selects sections by ID. Headings inside fenced code examples remain code.
The builder includes `help.md` and `ui.json` automatically. Both stay inside the
package and outside catalog metadata. Help currently supports text Markdown and
HTTPS links; images and videos are not rendered.

The first displayed section opens initially. Rotatrix remembers changes while
this page is open, including across refreshes and target operations. Changing
package versions resets the choices; removing the integration discards them.

If a target needs only certain sections, set `help=("usage", "troubleshooting")`
on its `Target`. Otherwise all sections are shown. Use the OpenAxis SDK's logging
facilities for application-side diagnostics. Rotatrix's **Open log viewer** action
opens the shared viewer, where users can select a session or view merged logs.
The viewer discovers SDK session logs automatically.

Help is read locally without a worker call. See the [help reference](/reference/rotatrix-integration/#package-help)
for exact fields and content limits. To check the UI, close Usage, refresh the
integration, and confirm it stays closed; then change the package version and
confirm the first section opens again.

### Report a failure and recover on the next operation

Raise `IntegrationError("Close the application and try again.")` for an expected,
actionable failure. Use `context.logger` for diagnostics. Return `OperationResult`
after completing the operation. Include restart instructions in `messages` when appropriate.
The kit handles the response protocol and unexpected exception logging.

Each worker request starts with a new manager. Keep persistent installation state
in the application's actual files/registration. The kit passes the target object
from the pre-operation scan to the selected method. After a failure, the final scan
must describe the actual partial state and the manager must provide a safe recovery
path. Use context managers or `try/finally` inside each operation for explicit
cleanup. A crash or forced termination cannot guarantee that cleanup runs.

### Build and test a package

Prepare the component and its runtime dependencies, then use the pinned kit's
packaging tools to validate and assemble the integration. The package includes the manifest, manager, its runtime helpers,
and the application component. Materialize development links as complete copies;
users must not need your checkout or development environment.

Install the kit from the OpenAxis checkout with `uv pip install -e py/rotatrix-integration`.
From your integration directory, validate the metadata and build an archive:

```sh
python -m rotatrix_integration validate .
python -m rotatrix_integration build . rhino-2.0.0-win-x86_64.rotatrix.zip --include payload
```

`manager/` and `manifest.json` are included automatically. Repeat `--include`
for each component directory or file your manager needs. The kit materializes
links and bundles its worker and helpers under `manager/_vendor/`. Use your own
component directory name in place of `payload`.

To test the built archive, extract it into a new directory:

```sh
python -m rotatrix_integration unpack rhino-2.0.0-win-x86_64.rotatrix.zip unpacked-rhino
```

Use `unpacked-rhino` instead of `.` in the following commands to exercise the
packaged manager. Exercise detection without the UI:

```sh
python -m rotatrix_integration run . scan --app-version 1.7.0-beta.1 --development
```

The result contains each target's `key`. Use that key for an operation:

```sh
python -m rotatrix_integration run . install --app-version 1.7.0-beta.1 --development --target-key TARGET_KEY --confirmed-effect install
```

`--confirmed-effect` records the action you approved: `install`, `reinstall`,
`upgrade`, `downgrade`, `replace_dev_link`, or `unknown`. The worker compares it
with its fresh scan before changing files. Running a manager executes its code
with your user account's permissions.

Save the output as `<name>-<version>-<variant>.rotatrix.zip`, for example
`rhino-2.0.0-win-x86_64.rotatrix.zip`. Add that ZIP with **Add from file...** and
check detection, Install, Reinstall and Uninstall in the actual application.
Repeat testing with development locations unavailable to catch accidental links
or missing dependencies. A valid archive alone does not prove the installer works.

For a package supporting multiple platforms, transfer and test the same ZIP on
each supported platform. Building it again on another machine does not test the
same artifact. Building and testing locally requires no publication credentials.

### Choose a package variant name

A variant identifies one build of an integration release. Use these conventions
in `manifest.json`:

| Build coverage | Preferred variant name |
| --- | --- |
| One package for all platforms supported by the integration | `any` |
| One platform | Its platform identifier, such as `win-x86_64`, `macos-arm64`, `macos-x86_64`, `linux-x86_64` or `linux-aarch64` |
| A subset spanning several platforms | A descriptive name, such as `macos-universal` for both macOS architectures |

Declare the exact platforms in `supported_platforms`. Rotatrix selects packages
using that list; `any` is a naming convention, not a wildcard. Variants within the
same release must have non-overlapping platform lists. If a build includes native
dependencies for one platform, give the finished package that platform's variant
name and support list, even when the development sources are cross-platform.

Write `application_support` using application names, versions and user-visible
limitations. For example, use “Autodesk Fusion on Windows and macOS.” The manager
handles application runtime checks. `requires_python` describes the Python runtime
that executes the manager in Rotatrix's subprocess, independently of the Python
runtime embedded in the target application.
