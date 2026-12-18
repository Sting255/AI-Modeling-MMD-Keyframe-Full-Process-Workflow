// Minimal client for the FlowHMR MCP endpoint (Streamable HTTP, JSON responses).
//
// Usage:
//   node mcp_call.mjs <tool_name> '<json_arguments>'
//   node mcp_call.mjs --schema flowhmr_import_video
//
// Prints the tool result as JSON. Exit code 1 on tool or transport errors.

const ENDPOINT = process.env.FLOWHMR_MCP_URL || "http://127.0.0.1:60551/mcp";
const HEADERS = {
  "Content-Type": "application/json",
  "Accept": "application/json, text/event-stream",
};
if (process.env.FLOWHMR_MCP_TOKEN) {
  HEADERS["Authorization"] = `Bearer ${process.env.FLOWHMR_MCP_TOKEN}`;
}

async function rpc(method, params) {
  const response = await fetch(ENDPOINT, {
    method: "POST",
    headers: HEADERS,
    body: JSON.stringify({ jsonrpc: "2.0", id: 1, method, params }),
  });
  const text = await response.text();
  let payload;
  try {
    payload = JSON.parse(text);
  } catch {
    throw new Error(`HTTP ${response.status}: ${text.slice(0, 400)}`);
  }
  if (payload.error) {
    throw new Error(`RPC error: ${JSON.stringify(payload.error)}`);
  }
  return payload.result;
}

async function main() {
  const [first, second] = process.argv.slice(2);
  if (!first) {
    throw new Error("usage: node mcp_call.mjs <tool_name> '<json_arguments>' | --schema <tool_name>");
  }
  if (first === "--schema") {
    const { tools } = await rpc("tools/list", {});
    const tool = tools.find((item) => item.name === second);
    if (!tool) {
      throw new Error(`tool not found: ${second}`);
    }
    console.log(JSON.stringify(tool.inputSchema, null, 2));
    return;
  }
  const args = second ? JSON.parse(second) : {};
  const result = await rpc("tools/call", { name: first, arguments: args });
  if (result.isError) {
    throw new Error(`tool error: ${JSON.stringify(result.content)}`);
  }
  const text = (result.content || []).map((part) => part.text || "").join("\n");
  console.log(text || JSON.stringify(result));
}

main().catch((error) => {
  console.error(error.message);
  process.exit(1);
});
