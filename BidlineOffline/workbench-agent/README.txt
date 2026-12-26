TAKEOFF WORKBENCH AGENT SERVER
==============================

This folder is the Takeoff Workbench's agent server: a small Node.js program that lets an AI agent open a Bidline
project's plans and measure on them with the same engine as the Takeoff Workbench. Everything an agent measures is
saved with the project as PENDING and appears in the Takeoff Workbench for a person to approve. It never writes to
Bidline's own takeoff and it only writes files inside the project's workbench_out folder.

What it needs
  Node.js 18 or newer (https://nodejs.org, the LTS version), and its libraries, installed once:
    - setup.bat does this when it finds Node.js, or
    - in Bidline, open a project, go to Takeoff, open "Agent server" and press Set up, or
    - by hand:  cd workbench-agent\agent   then   npm ci --omit=dev --ignore-scripts
  That one step needs the internet. After it the server runs offline.

Using it
  From Bidline: Takeoff tab, "Agent server". Run a check starts it on the open project and lists its tools.
  From an agent application that speaks MCP: copy the connection lines shown there. They are of this form:
    node "<this folder>\agent\server.js" --bidline-project "<Bidline>\userdata\projects\<project id>"
  Add --staged to show an agent the reading tools first and let it open the measuring, revising and hand-off groups.
  Add --opentakeoff-names for an agent set up for OpenTakeoff: the server then answers to OpenTakeoff's tool names and
  takes its arguments, with positions in image pixels (PDF points x 2) and sheets named by file or title-block number.
  Its replies carry the field names OpenTakeoff documents (area_sf, length_lf, shape_id, upp ...) beside its own.
  An argument it has no counterpart for is listed in the reply under not_used, never guessed at.
  Add --usage-log "<a file>" to keep a count of tool calls in that file. It stays on this computer; nothing is sent.
  From any program on this computer, through Bidline (while Bidline is open):
    POST http://127.0.0.1:8765/api/projects/<project id>/workbench/agent/call
    Content-Type: application/json
    {"name": "open_plans", "arguments": {}}

Files
  agent\server.js, more-tools.js,        the server and its 109 tools: reading the set, measuring, revising, the trade
  trade-tools.js, parity-tools.js        suites (ceilings, roofing, siding, soffit and fascia, glazing, plumbing,
                                         electrical), the estimate, and files to hand off (Excel, marked-up PDF,
                                         bid proposal, DXF)
  agent\lookup.js                        on a Bidline project, look_up_library: what Bidline's knowledge library says
                                         on a question, with the source of each note
  agent\ot-args.js                       OpenTakeoff's argument names, sheet names and pixel positions
  agent\ot-replies.js                    replies shaped the way OpenTakeoff's own server answers
  agent\linework-tools.js                rooms and symbols read from the drawing's own lines before its picture
  agent\plan-tools.js, src\plans.js     print size, quantity tables, earthwork and pipe runs from road and utility sheets
  agent\deep-tools.js                    tile laid out piece by piece, stairs, surrounds, parting and joining areas
  src\core.js, src\wallmodel.js          the measuring engine and wall model it shares with the Workbench
  src\deep.js                            the tile, stair and surround engine it shares with the Workbench
  src\vector.js, src\graph.js            the linework engine and the sheet graph it shares with the Workbench
  agent\package.json, package-lock.json  the libraries it uses and their exact versions
Its full source, tests included, is in source\takeoff-workbench-source.zip. Licence: see LICENSE.txt and NOTICE.txt.
