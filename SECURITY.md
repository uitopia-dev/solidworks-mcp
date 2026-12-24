# Security and privacy

[Home](README.md) · [Optional DLL loading](docs/addins.md)

The server uses local stdio and runs with the privileges of the account that launches it. It does not listen on a network port. Only configure clients you trust. Keep the default read-only mode when inspecting customer work.

- **Design data** — File paths, document titles, feature names and geometry may be forwarded to an AI provider by the client. Use test documents for demonstrations.
- **Add-ins** — The opt-in list authorizes paths. It does not verify signatures or file contents. A replaced DLL can execute different code under the same name. Keep approval prompts enabled and control write access to the directory.
- **Reports** — Use GitHub private vulnerability reporting if the repository offers it. Otherwise request a private contact channel without posting exploit details, proprietary files, credentials or full logs in an issue.

To disable the server, remove the client registration and restart the client. Removing the registration does not unload DLLs already running in SOLIDWORKS.

Workspace mode can modify active documents, including drafts it created. In-place saves copy the previous file to a `.bak` backup first, but there is no automatic rollback of in-memory changes. Drafts are tracked by application PID, document type and title until saved. Reusing a title after manually closing a draft could match an old entry. Restart the server after manually discarding a draft. It is not a sandbox. Save valuable work first. The separately enabled execute_python tool runs with the full permissions of the user and bypasses the file restrictions. See [workspace modes](docs/workflows.md).

## Workspace packaging

Pack and Go starts a non-interactive Windows PowerShell process with a fixed helper. It loads a verified vendor interop assembly and inspects package inputs before writing a temporary ZIP. Only package trusted, saved models. Check the output before sharing. Design reports, screenshots and exported documents can contain confidential metadata.
