# Python demo 3D app

Panda3D reference viewer. Requires Python 3.11+ and the SDK dependencies.
From the OpenAxis checkout root:

```sh
python -m pip install -e py/openaxis -r examples/python_demo_3d_app/requirements.txt
python examples/python_demo_3d_app/main.py
```

Start Rotatrix and focus the viewer. Add `--debug` for per-frame write logs or
`--url ws://127.0.0.1:6607` to choose a server.

See [shared scene and native controls](../demo_3d_scene/README.md),
[Navigation integration guide](https://openaxis.rotatrix.com/getting-started/walkthrough/)
and [manual demo checks](../ACCEPTANCE.md). Device controls shown in demo help
describe Rotatrix’s customizable default profiles; the SDK and demo do not own
those bindings. Check Rotatrix for your active mappings.

## Tests

```sh
python examples/python_demo_3d_app/test_app.py
python examples/python_demo_3d_app/test_app.py --gui
```

The first checks geometry, picking, adapter readback, context invalidation,
metadata replay and shutdown against a loopback server. The GUI mode opens a
window and checks input bindings, camera/object exchanges, the outlined cyan anchor
crosshair (including coincident-point suppression), and marker cleanup.
Physical device behavior still needs the manual checks linked above.
The loopback fixtures stub server verification; the SDK tests cover verification.

Both adapters implement `show_navigation_markers(context, target, markers)`.
Panda3D draws screen-facing textured cards using the resolved RGBA artwork
and the bound viewport scale. Moving a marker reuses the texture. A style or
display-scale change rebuilds it, including while the scene is stationary.
The default presentation fades the covered fragments to 20% opacity.
See [marker appearance](https://openaxis.rotatrix.com/guide/navigation-markers/).

## Native integration details

The GUI and asyncio share the main thread. `application.py` owns the native API;
`integration.py` adapts it; `main.py` starts and stops the integration.
Panda3D uses float32 transforms, so the adapter supplies comparison tolerances
appropriate to measured native precision. See the
[concurrent-input recipe](https://openaxis.rotatrix.com/guide/concurrent-input/#comparison-precision).

Windows uses native wheel deltas to preserve fractional detents. Other platforms
use Panda3D wheel events.
