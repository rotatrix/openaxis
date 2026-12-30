# OpenAxis C++ SDK

C++17 client SDK for OpenAxis protocol 1.1. Requires CMake 3.24 or newer.

## Installation

```cmake
set(OPENAXIS_BUILD_TESTS OFF CACHE BOOL "")
set(OPENAXIS_BUILD_DEMO OFF CACHE BOOL "")
add_subdirectory(path/to/openaxis/cpp openaxis-build)
target_link_libraries(my_app PRIVATE OpenAxis::openaxis)
```

See [SDK installation](https://openaxis.rotatrix.com/guide/sdk-installation/#cpp)
for CMake FetchContent, release archives and dependencies. Use documentation matching your SDK revision;
checkout APIs may be newer than published packages.

## Documentation

- [Navigation quickstart and runnable demos](https://openaxis.rotatrix.com/getting-started/quickstart/#cpp)
- [Adapter contracts](https://openaxis.rotatrix.com/reference/navigation-hosts/)
- [Language support and current gaps](https://openaxis.rotatrix.com/reference/language-support/)

## License

Copyright Â© 2026 Icebound Flame LLC.

[Elastic License 2.0 or GPLv3, at your option](https://openaxis.rotatrix.com/LICENSE). See [legal notices](https://openaxis.rotatrix.com/LEGAL.md).

## Navigation feedback

A camera or object adapter can also implement `NavigationMarkerRenderer`.
Its `show_navigation_markers(context, target, markers)` callback receives a
complete replacement for that target in the captured context. An empty vector
clears it. Copy values you retain after the call. The session continues to
supply the primary pivot to pose application. Existing point-only adapters
continue receiving `show_pivot`.

`MarkerStyle::triangle_layers()` returns disjoint colored triangles in centered
logical pixels. `rasterize(pixel_ratio)` returns owned straight-alpha RGBA8
pixels, device dimensions, and logical placement dimensions. The maximum side
is 256 device pixels. Style snapshots apply across gestures on the connection.

Both pivot message aggregates accept the original two initializers. Code using
two-name structured bindings can read `gesture_id` and `point` directly, or
bind the third `anchor` field.
