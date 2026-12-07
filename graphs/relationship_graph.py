
from pathlib import Path
import json
import re
from html import escape

import networkx as nx
from pyvis.network import Network

from ingestors.event_store import get_events


def _endpoints(event, fields):
    """Return only explicitly recorded relationship endpoints."""
    actor, target = event.get("actor"), event.get("target")
    if actor and target:
        return actor, target
    # Windows records intentionally keep these in metadata; do not infer from
    # a hostname, account, or message when the parser did not record a pair.
    if event.get("source_type") == "OTRF_WINDOWS":
        source = fields.get("SourceImage") or fields.get("Image")
        destination = fields.get("TargetImage") or fields.get("TargetObject")
        if source and destination:
            return source, destination
    return actor, target


def _network_edge_title(source, target, edge):
    protocols = ", ".join(sorted(str(value) for value in edge.get("protocols", ()) if value))
    ports = ", ".join(sorted(str(value) for value in edge.get("ports", ()) if value))
    traffic = edge.get("orig_bytes", 0) + edge.get("resp_bytes", 0)
    return (f"{source} → {target}\nProtocol: {protocols or 'unknown'}\n"
            f"Destination port: {ports or 'unknown'}\nConnections: {edge.get('count', 1)}\n"
            f"Traffic: {traffic} bytes\nEvidence references: {len(edge.get('evidence_refs', []))}")


def build_relationship_graph(db_path, case_id, *, return_diagnostics=False):
    """Build an entity relationship graph from stored case events.

    The optional diagnostics are intentionally produced from the same event query
    as the graph so the UI cannot report an empty graph for the wrong case or a
    stale/cached event set without showing why.
    """

    events = get_events(db_path, case_id)
    graph = nx.MultiDiGraph()
    diagnostics = {"case_id": case_id, "events": len(events), "source_types": {},
                   "missing_endpoints": 0, "relationships": 0}

    for event in events:
        source_type = event.get("source_type", "UNKNOWN")
        event_type = event.get("event_type", "EVENT")
        event_id = event.get("event_id", "UNKNOWN")
        diagnostics["source_types"][source_type] = diagnostics["source_types"].get(source_type, 0) + 1

        try:
            fields = json.loads(event.get("details_json") or "{}")
        except (TypeError, json.JSONDecodeError):
            diagnostics["missing_endpoints"] += 1
            continue

        actor, target = _endpoints(event, fields)

        if not actor or not target:
            diagnostics["missing_endpoints"] += 1
            continue

        actor = str(actor).strip()
        target = str(target).strip()

        if not actor or not target:
            diagnostics["missing_endpoints"] += 1
            continue

        graph.add_node(actor, label=actor)
        graph.add_node(target, label=target)

        if source_type == "ZEEK_CONN":
            proto = fields.get("proto", "")
            port = fields.get("id.resp_p", "")
            key = f"ZEEK_CONN:{proto}:{port}"
            if graph.has_edge(actor, target, key=key):
                edge = graph[actor][target][key]
                edge["count"] += 1
                edge["evidence_refs"].append(event_id)
                edge["ports"].add(port)
                edge["protocols"].add(proto)
                edge["orig_bytes"] += int(fields.get("orig_bytes") or 0)
                edge["resp_bytes"] += int(fields.get("resp_bytes") or 0)
            else:
                graph.add_edge(actor, target, key=key, label=f"ZEEK_CONN {proto}/{port}",
                               title=(f"{actor} → {target}\nProtocol: {proto}\nPort: {port}\n"
                                      f"Connections: 1\nEvidence: {event_id}"),
                               event_id=event_id, evidence_refs=[event_id], count=1,
                               ports={port}, protocols={proto},
                               orig_bytes=int(fields.get("orig_bytes") or 0),
                               resp_bytes=int(fields.get("resp_bytes") or 0), source_type=source_type,
                               event_type=event_type)
            graph[actor][target][key]["title"] = _network_edge_title(
                actor, target, graph[actor][target][key])
            diagnostics["relationships"] += 1
            continue
        graph.add_edge(actor, target, label=source_type,
                       title=(f"Event ID: {event_id}\nEvent type: {event_type}\nSource: {source_type}\n"
                              f"Time: {event.get('event_time_utc', 'Unknown')}\nMessage: {event.get('message', '')}"),
                       event_id=event_id, evidence_refs=[event_id], count=1,
                       source_type=source_type, event_type=event_type)
        diagnostics["relationships"] += 1

    if return_diagnostics:
        diagnostics.update(nodes=graph.number_of_nodes(), edges=graph.number_of_edges())
        return graph, diagnostics
    return graph


def generate_graph_html(graph, output_path, highlighted=()):
    """Generate an interactive HTML relationship graph."""

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    network = Network(
        height="650px",
        width="100%",
        directed=True,
        notebook=False,
        cdn_resources="in_line",
        bgcolor="#FFFFFF",
        font_color="#222222",
    )

    network.barnes_hut(
        gravity=-3000,
        central_gravity=0.3,
        spring_length=150,
        spring_strength=0.04,
        damping=0.09,
    )

    # Entity node colours
    for node, attributes in graph.nodes(data=True):
        network.add_node(
            node,
            label=attributes.get("label", node),
            title=f"Entity: {escape(str(node))}",
            color="#97C2FC",
        )

    # Relationship colours
    edge_colors = {
        "CDR": "#2563EB",
        "UPI": "#16A34A",
        "CHAT": "#9333EA",
        "SYSLOG": "#EA580C",
        "ZEEK_CONN": "#DC2626",
        "OTRF_WINDOWS": "#0891B2",
    }

    for source, target, attributes in graph.edges(data=True):
        source_type = attributes.get("source_type", "UNKNOWN")

        title = attributes.get("title", "")
        if source_type == "ZEEK_CONN":
            title = _network_edge_title(source, target, attributes)
        network.add_edge(
            source,
            target,
            label=attributes.get("label", source_type),
            title=escape(title),
            color=edge_colors.get(source_type, "#808080"),
            arrows="to",
            width=6 if attributes.get("event_id") in highlighted else 3,
        )

    # Generate HTML after adding all nodes and edges
    html = network.generate_html(notebook=False)
    # Streamlit serves this document from a sandboxed component iframe.  PyVis
    # still emits a commented relative vis.js tag and an optional Bootstrap CDN
    # tag even with inline resources; remove both so the graph has no external
    # runtime dependency and cannot be blank under the component CSP.
    html = re.sub(r"<!--\s*<link rel=\"stylesheet\" href=\"\.\./node_modules/vis[^>]+>\s*<script[^>]+>\s*</script>\s*-->", "", html)
    html = re.sub(r"\s*<link\s+href=\"https://cdn\.jsdelivr\.net/npm/bootstrap[^>]+>", "", html)
    html = re.sub(r"\s*<script[^>]+src=\"https://cdn\.jsdelivr\.net/npm/bootstrap[^>]+></script>", "", html)
    csp = ("<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; "
           "script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: blob:\">")
    output_path.write_text(html.replace("<head>", "<head>" + csp, 1), encoding="utf-8")

    return output_path
