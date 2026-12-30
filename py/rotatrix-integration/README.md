# Rotatrix Integration kit

Python API, isolated worker protocol and packaging tools for managing application
integrations in Rotatrix. Requires Python 3.12 or newer.

The kit owns the manager API, worker entry point, wire validation and packaging
tools. Rotatrix owns production worker launching, timeouts, output limits,
cancellation and process termination. The `run` CLI starts a worker for local
development, with diagnostics on the terminal; it does not apply the app's
process-supervision policy.

Install a published version from PyPI:

```sh
uv pip install rotatrix-integration
rotatrix-integration --help
```

Pin the kit version in your integration's build dependencies to reproduce releases.
For kit development, install from an OpenAxis checkout:

```sh
uv pip install -e py/rotatrix-integration
python -m rotatrix_integration --help
```

- [Author guide and recipes](https://openaxis.rotatrix.com/guide/rotatrix-integration/)
- [Manifest and API reference](https://openaxis.rotatrix.com/reference/rotatrix-integration/)
- [Licenses and legal notices](https://openaxis.rotatrix.com/legal/)

Run the kit's worker and archive tests from the checkout with
`python -m pytest py/rotatrix-integration/tests`.
