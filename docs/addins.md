# Add-in development mode

[Home](../README.md) · [Security](../SECURITY.md)

The optional tool, `sw_set_addin`, can run native or managed code in the CAD process. It is disabled by default. In a SOLIDWORKS 2026 test both Autotrace calls returned 0. The DLL remained mapped after unloading. Check actual state before rebuilding.

1. Save your work and use a disposable test session. Build and register your add-in separately.
2. Add the following environment block to the server entry in a client that supports `env`. Replace the example with your own trusted local DLL.
3. Restart the MCP server. Call `sw_get_status` and verify the PID and `managed_addins`.
4. Review the requested action before authorizing the call.

```json
{
  "env": {
    "SW_MCP_ADDINS": "C:/dev/Example.dll"
  }
}
```

Separate multiple absolute paths with semicolons. Each file must exist and have a unique filename stem. The server reads the list at startup. Avoid shared or externally writable build folders.

Illustrative `sw_set_addin` arguments, **replace 1234 with the current PID**:

```json
{"name":"Example","action":"load","pid":1234}
```

Use `unload` to request unloading. The response includes `action` and the raw `api_result` from LoadAddIn or UnloadAddIn. Check the corresponding API status and verify the effect in SOLIDWORKS. Unloading may leave a DLL locked. Remove the environment variable and restart the server to disable this tool.
