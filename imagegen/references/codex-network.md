# Network access for image providers

Run the offline status check and a dry run first. These work in a local terminal, an IDE, a container or a framework process with access to the DesignX files. For paths and examples see [provider setup](providers.md).

For a live request check the capabilities of the actual host. Codex, Claude Code, an MCP server and other runners may have different filesystem and network permissions. A browser session with network access does not guarantee the tool process has it.

- Verify that the selected endpoint and input files are accessible to the process performing the request. In a container or remote worker, a loopback address points to that worker.
- Use the host's normal approval process for an authorized provider. Keep credentials in the selected process and keep prompts, reference images and account information private.
- If access is blocked, report the blocked operation and provide the prepared prompt and settings. Keep host security and network policy unchanged.
- For a timeout after submission, check the provider's job status before retrying. Never switch providers to work around a refusal.
