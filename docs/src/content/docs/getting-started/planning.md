---
title: Planning a new integration
description: Start here to assess, build and validate a complete OpenAxis integration for your application.
---

Start here when adding OpenAxis support to an application. Follow this workflow
from native API assessment through implementation and validation, keeping one
coverage assessment throughout the task. A complete integration delivers its
chosen application workflows, including feedback, controls and cleanup. A working
connection and moving camera are intermediate milestones.

This page focuses on **Navigation** for camera and object control. If your
application consumes input rates for other purposes, use the
[Axis Streaming quickstart](/getting-started/axis-streaming/), and assess its
connection, controls and lifecycle requirements accordingly.

## Using an AI coding agent

Give your agent the application name, repository location, target versions and
platforms, together with this instruction:

> Add OpenAxis support to this application. Follow the planning and implementation
> workflow at https://openaxis.rotatrix.com/getting-started/planning/.

**For agents:** Follow the workflow below and its linked guidance. Produce the
coverage assessment before implementation, investigate uncertain native APIs,
and keep the assessment current through validation. Explain proposed omissions
and consequential choices to the user; do not silently reduce scope when a
capability is unfamiliar or difficult. Report implemented behavior and evidence
separately. The same integration expectations apply to human and agent authors.

## What should work in your application?

First identify the editors and tasks users should be able to control. Choose
navigation modes around those tasks:

- **3D orbit:** orbit, pan and zoom for inspecting models.
- **[2D pan and zoom](/guide/2d-navigation/):** drawing, diagram and canvas editors
  with a fixed orientation.
- **[Free camera](/guide/free-camera/):** moving through a scene.
- **[Object manipulation](/guide/object-manipulation/):** editing object positions
  and orientations with native accept, cancel and undo behavior.

For a usable first Navigation integration, include the following in the initial
assessment and delivery scope wherever applicable:

| Area | Expected user-visible result | Guidance |
| --- | --- | --- |
| Navigation and scene facts | Correct movement in supported views and projections, using consistent camera, world, model and selection information | [Coordinates](/concepts/coordinates/), [integration walkthrough](/getting-started/walkthrough/) |
| Picking and selection | Cursor, viewport-center and selection-restricted picks give the server useful pivot candidates; misses and unavailable facts are handled correctly | [Picking and pivots](/guide/picking-pivots/) |
| Visible pivots | The server-selected pivot appears in the correct viewport, independently of diagnostics visibility | [Pivot appearance](/guide/navigation-markers/) |
| Diagnostics and logs | A native visibility toggle exposes viewport evidence for queries, picks and camera updates; detailed session logs remain available | [Diagnostics](/guide/diagnostics/), [rendering contract](/reference/diagnostic-rendering/) |
| Connection and controls | Automatic startup and background reconnection, status and appropriate native controls; navigation works with optional panels closed | [Settings and controls](/guide/settings-and-controls/), [connection lifecycle](/reference/connection-lifecycle/) |
| Native input and lifetime | Normal application tools coexist with navigation; document changes, disconnect and unload leave no stale updates or graphics | [Concurrent input](/guide/concurrent-input/), [adapter contracts](/reference/navigation-hosts/) |

This is a recommended application-integration baseline, not an additional wire
protocol conformance requirement. Scope depends on the application's purpose and
proven native capabilities. For example, a model viewer may deliberately omit
object manipulation. Explain exclusions and their effects on users before
implementation; an unknown API remains an investigation item rather than evidence
that a feature cannot be supported.

## What can its APIs support?

Inspect the target application's source or official API documentation alongside
the SDK guidance. Record the application baseline and SDK revision. Use existing
integrations as references, then verify that their approach fits this application.

Before choosing a runtime and [SDK language](/reference/language-support/), locate
the extension or startup hooks, camera and scene APIs, cursor events, drawing
hooks, permitted threads and document/viewport lifetime events. Check how the
integration will run when a settings panel is closed or the application loses
focus, and how it will be packaged for each target platform. Choose a compatible
[SDK installation](/guide/sdk-installation/) after establishing those constraints.

Resolve consequential uncertainties with small native experiments before building
the integration around them. Examples include background execution in an embedded
browser, drawing overlays without taking over the active tool, and obtaining
visible surface picks inside an edited object. Explain the alternatives and
user-visible consequences when a constraint requires a fallback.

Record the result in a coverage table. Include every area above, each intended
editor and mode, and uncertain or potentially inapplicable capabilities.

| Capability | SDK requirement or recommendation | Native API evidence | Support decision | Limitation or open question | Validation method |
| --- | --- | --- | --- | --- | --- |
| Cursor surface pick | Picking recipe | Native symbol and documentation link | Included / inapplicable / deferred / unresolved | State the reason or experiment needed | Compare an off-center hit and a miss with visible geometry |

Use specific SDK sections and native symbols as evidence. Distinguish protocol
and SDK requirements from presentation recommendations and project-specific
policy. Discuss consequential choices, exclusions and unresolved scope with the
application's maintainer or requesting user. Preserve those decisions as work
progresses; revisit material scope changes explicitly.

## Build the integration in stages

Use the [quickstart](/getting-started/quickstart/) to try the reference demo and
its controls, then follow the [integration walkthrough](/getting-started/walkthrough/)
to understand the SDK components. Read the recipes and contracts linked from your
coverage assessment as you implement their corresponding capabilities.

1. **Establish runtime ownership.** Connect at application startup, dispatch native
   work on the permitted thread, bind work to its document and viewport, and
   handle reconnection and shutdown. Verify that closing optional UI leaves
   navigation available; an explicit Disconnect command stops retries.
2. **Implement and inspect scene facts.** Capture consistent camera, projection,
   bounds and picking information. Wire SDK diagnostics and native rendering early
   so reported facts can be compared with the actual scene, including misses and
   unavailable cases.
3. **Complete navigation and presentation.** Apply poses through the SDK session,
   reconcile native input, render server-supplied pivots, and add the controls
   appropriate to the chosen modes. Keep normal pivot visibility independent of
   the diagnostics toggle.
4. **Package and exercise the application workflows.** Test installation, startup,
   normal use, document changes and cleanup in the supported application versions
   and platforms. Review completion against the original coverage table.

Keep navigation policy in Rotatrix and use the SDK's connection, session and
diagnostic facilities. Native adapters supply application facts and apply results;
refer to the linked contracts for exact APIs and lifecycle rules.

## How will you check that it works?

Give each included capability an observable completion condition. Use the
[integration checklist](/guide/validation/) and the verification steps in its
relevant recipe to select representative documents and cases. In particular,
exercise off-center picks, empty space, selection, both supported projections,
viewport resizing, native input during a gesture, document replacement and
shutdown. Verify pivot and diagnostic graphics, and confirm that hiding
diagnostics leaves navigation unchanged.

Run focused automated checks during development and native application checks as
features become available. Validate packages on their actual supported platforms;
physical-device testing establishes movement and controls that a successful build
or connection test cannot establish.

Finish by updating the same coverage assessment with separate evidence for
**implemented**, **automatically tested**, **verified in the application**, and
**verified with a physical device**. Record versions, remaining gaps and deliberate
exclusions. Describe an incomplete milestone as such rather than treating an
unexercised feature or plausible camera movement as proof of completion.
