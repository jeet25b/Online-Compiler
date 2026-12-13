# Render server-side compiler setup

The default C/C++ and Python execution target is **Browser · this PC**. Select **Render sandbox · cloud** explicitly to use server execution. The web service only brokers requests: it never executes student code. Browser execution remains available without Render credentials.

## One-time setup

1. Create a Render API key and find the workspace ID in the Render dashboard. Configure `RENDER_API_KEY` and `RENDER_WORKSPACE_ID` as **server environment variables**, not source files or browser settings.
2. Build and push the compiler image to a registry you control. Use the small sandbox directory as the Docker build context (not the project directory containing secrets):

   ```sh
   docker build --platform linux/amd64 -t docker.io/YOUR_ACCOUNT/compiler-runner:1 compiler_portal/sandbox
   docker push docker.io/YOUR_ACCOUNT/compiler-runner:1
   ```

   The image installs GCC/G++, libc headers and CPython. The trusted supervisor starts as root and drops student compiler/program processes to UID/GID 65534 with no-new-privileges enabled. Do not change `USER root` without replacing that privilege-drop mechanism.

3. Install the project's requirements (`render==1.14.0` is pinned). Create a sandbox group:

   ```sh
   python manage.py configure_render_sandbox --create-group compiler-runs
   ```

   Copy the printed ID to the server variable `RENDER_SANDBOX_GROUP_ID`. An existing group can also be used.

4. Import the published image into that group:

   ```sh
   python manage.py configure_render_sandbox --import-image docker.io/YOUR_ACCOUNT/compiler-runner:1
   ```

   Copy the printed image ID to `RENDER_SANDBOX_IMAGE`. This helper assumes a publicly pullable image; private registry imports can instead be configured using Render's image API and server-side registry credentials.

5. The web service requires all four values:

   | Variable | Value |
   | --- | --- |
   | `RENDER_API_KEY` | Server-side API key |
   | `RENDER_WORKSPACE_ID` | Workspace ID, typically `tea-…` |
   | `RENDER_SANDBOX_GROUP_ID` | The compiler sandbox group ID |
   | `RENDER_SANDBOX_IMAGE` | Imported compiler image ID/name in that group |
   | `RENDER_SANDBOX_MAX_ACTIVE` | Optional app concurrency limit, default `2`, maximum `10` |

6. Deploy the updated web service, including the supervisor under `compiler_portal/sandbox/`, then check configuration:

   ```sh
   python manage.py configure_render_sandbox
   ```

   This command does not create a sandbox. An explicit live probe **creates billed Render compute** and always attempts termination in `finally`:

   ```sh
   python manage.py configure_render_sandbox --live
   ```

   It verifies GCC, G++, Python, streamed output and PTY input in one ephemeral sandbox. A successful local or mocked test is not a substitute for this check with your actual Render account/image. Render Sandbox APIs are currently public beta; account availability and billing must be enabled on the workspace.

## Execution and lifecycle

- The server uploads validated source/header files (20 files, 64 KB total) and its own supervisor. It passes no web-server secrets into the sandbox, exposes no public ports and requests `deny-all` outbound networking.
- A root-owned Unix socket connects trusted SDK input commands to the student's PTY. Input is uploaded as data, not interpolated into shell commands. Root-side Python commands use isolated mode to prevent student files from shadowing supervisor imports. Each terminal line is bounded to 4 KB to stay within canonical PTY limits. The browser edits/echoes a line locally; Enter sends it to the PTY, so prompts and input remain in the same terminal without duplicate echo.
- Output is streamed from Render to the broker and cursor-polled by the existing web terminal. Polling uses ordinary HTTPS requests and works with this app's WSGI/Waitress server; no WebSocket service or SharedArrayBuffer is required for cloud mode. Status/input responses are serialized to avoid replaying output chunks.
- Stop/Control+C terminate the entire remote sandbox, including during provisioning. EOF forwards Control+D to the PTY. A late create response after Stop is still cleaned up.
- One active sandbox per user, at most two globally by default, and a three-second start cooldown. These limits are **per web process**, matching the project's existing single-process Oracle-session/Waitress configuration. Do not scale to multiple web replicas without moving admission, run state, output and routing to a shared broker/store.
- Compiler timeout: 25 seconds. Program wall timeout: 120 seconds. Student memory: 256 MiB (compiler: 512 MiB), CPU limit, process/file-descriptor/file-size limits, 200 KB output. Files are ephemeral and removed when the sandbox terminates.
- No client heartbeat for 60 seconds triggers cleanup. Logout also stops that login's runs. Every sandbox has an independent provider-enforced five-minute lifetime, bounding orphan compute after a web process crash. Failed termination retains the admission lease until that lifetime plus provisioning margin expires; errors are logged without API credentials. The Stop control can retry a failed request.
- Normal completion, compile/runtime failure, Stop and setup/stream exceptions all attempt remote termination. Host GDB and compile-only/analyzer controls are not advertised as cloud capabilities.
- Runtime/package installation from student programs is unavailable with deny-all networking. Add approved libraries to a new runner image and import that image version when needed.

## Validation

Backend tests: `compiler_portal.tests_render_sandbox` covers validation, ownership/login binding, CSRF/tab capability, live protocol, concurrency, provisioning Stop race, failures, cleanup and logout. Browser test: `tests/render-terminal.browser.cjs` uses a mock broker to verify all three editor/terminal interfaces, input/EOF/Stop and both themes without starting paid resources.

`tests/render-agent.linux.py` exercises the exact supervisor with real Python/GCC/G++ in a disposable Linux directory, including privilege dropping, inline input, EOF, timeout, compiler errors and a multi-file C project. Run it as root in a disposable Linux test environment with GCC/G++ and Python installed, or inside the built image:

```sh
docker run --rm --network none -v "$PWD:/workspace:ro" -w /workspace docker.io/YOUR_ACCOUNT/compiler-runner:1 python3 tests/render-agent.linux.py compiler_portal/sandbox/render_sandbox_agent.py
```

Browser tests require `PLAYWRIGHT_MODULE`, `CHROME_PATH` and `COMPILER_PREVIEW_DIR` (rendered `C.html`, `CPP.html` and `python.html` fixtures). Cloud terminal tests explicitly select the `server` target; ordinary page loads default to `browser`.

Official API references: [Render Sandbox Python SDK](https://render.com/docs/sandboxes-sdk-python), [creating/configuring sandboxes](https://render.com/docs/sandboxes-creating), [command streaming and termination](https://render.com/docs/sandboxes-executing).
