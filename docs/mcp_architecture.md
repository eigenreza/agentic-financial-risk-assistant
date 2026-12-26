# MCP Architecture

This project has two separate paths to the same risk engine:

- The **Streamlit agent** calls it in-process through LangChain tools (`src/agent/tools.py`). Questions asked in the app do not pass through the MCP server.
- The **MCP server** (`src/mcp/server.py`) offers the same calculations, plus the project documents, to external MCP clients.

Both paths share the calculation code and return the same kind of structured output.

---

## Why MCP-style tool and data access is included

The Model Context Protocol (MCP) defines a standard interface through which AI agents access tools and data resources. Rather than letting an LLM call arbitrary functions or access raw data directly, MCP enforces a structured boundary:

- The **agent** orchestrates: it decides which tool to call and what to do with the result.
- The **MCP layer** executes: it calls the underlying function and returns a structured output with metadata.

The separation has concrete production benefits:

| Concern | Without MCP boundary | With MCP boundary |
|---|---|---|
| Auditability | Agent calls are opaque | Every tool call can be logged with inputs, outputs, and metadata |
| Safety | LLM can invoke any reachable function | Only explicitly registered tools are callable |
| Versioning | Logic baked into agent prompts | Tools carry version numbers; agent and tools can evolve independently |
| Scalability | Agent and tools run in the same process | MCP server can be deployed as a separate service |
| Multi-agent | One agent, one set of tools | Multiple agents can share the same MCP server |

---

## Project MCP layer: `src/mcp/`

```
src/mcp/
├── __init__.py
├── server.py      # MCP server stub, registers tools and resources
├── tools.py       # Structured wrappers around the risk engine
└── resources.py   # Document resource accessors
```

The layer uses the official [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) (`pip install mcp`).

---

## Tools exposed

Each tool accepts a typed input, calls the corresponding function in `src/risk/`, and returns a structured output dict containing:

- `tool`, tool name and version
- `inputs`, echoed input parameters
- `outputs`, computed results with human-readable formatted values
- `metadata`, assumptions, limitations, and observation count

| Tool name | Underlying function | What it computes |
|---|---|---|
| `calculate_volatility` | `src/risk/volatility.py` | Daily and annualised volatility |
| `calculate_rolling_volatility` | `src/risk/volatility.py` | Rolling volatility: latest, average, lowest, and highest values |
| `calculate_drawdown` | `src/risk/drawdown.py` | Maximum drawdown with peak, trough, and recovery dates and durations |
| `calculate_var` | `src/risk/var.py` | Historical or parametric VaR |
| `calculate_expected_shortfall` | `src/risk/var.py` | Expected Shortfall (CVaR) |
| `generate_risk_summary` | All risk modules | Full summary of all key metrics |

---

## Resources exposed

Resources provide read access to local documentation, so a client can read methodology, data-source, and governance documents without hardcoding their content into prompts.

| Resource name | File | Description |
|---|---|---|
| `data_readme` | `data/README.md` | How the samples are generated, and how to use real data |
| `risk_methodology` | `docs/risk_methodology.md` | Formulae and definitions for all risk metrics |
| `responsible_ai` | `docs/responsible_ai.md` | Safety rules, uncertainty handling, human-review protocol |
| `mcp_architecture` | `docs/mcp_architecture.md` | This document |
| `eu_ai_act_mapping` | `docs/eu_ai_act_mapping.md` | Position under the EU AI Act, and project policy tiers |

---

## How the server stub works

`src/mcp/server.py` creates an `mcp.server.Server` instance and registers:

1. A `list_tools` handler, returns the tool schemas (name, description, JSON input schema)
2. A `call_tool` handler, routes calls to the appropriate `src/mcp/tools.py` function
3. A `list_resources` handler, returns URIs for all registered documents
4. A `read_resource` handler, reads and returns the content of a named document

In the current prototype the server loads the synthetic energy stock sample as the default price series. In production the client would pass a session identifier or a data reference URI.

---

## Separation of concerns

```
Streamlit UI                    Any MCP client
     │                               │
     ▼                               ▼
LangChain Agent                 MCP server (src/mcp/)
     │                               │
     ▼                               │
Agent tools                          │
(src/agent/tools.py)                 │
     │                               │
     └───────────┬───────────────────┘
                 ▼
     Risk engine (src/risk/) and documents
```

This means:

- The risk engine can be tested and versioned independently of both paths.
- On either path, the model can only call registered tools. It never receives the raw price series.
- Moving the agent onto the MCP server changes the agent's tool layer, not the risk engine.

---

## How this extends to production

In a production enterprise deployment:

**Replace the stdio stub with a real server process**
```bash
python -m src.mcp.server   # runs over stdio
# or deploy with uvicorn for SSE transport
```

**Multiple agents share one server**
- A summarisation agent, a compliance agent, and a risk agent can all connect to the same MCP server with their own session contexts.

**Connect to enterprise APIs**
- The tool handlers in `src/mcp/server.py` can be pointed at live market data APIs, internal risk databases, or Azure-hosted model endpoints rather than local CSV files, without changing the agent layer at all.

**Secrets and identity management**
- The MCP server can enforce authentication (API keys, managed identity) at the boundary, so agents never hold credentials directly.

**Audit logging**
- Every `call_tool` invocation can be logged centrally for compliance purposes.

**Azure deployment**
- The MCP server can be deployed as an Azure Container App, with the Streamlit agent as a separate container that connects to it as an MCP client. Both connect over a private virtual network.
- Azure OpenAI can be substituted for the language model by updating only the agent layer.
- Azure Key Vault provides secrets to the MCP server at runtime.
