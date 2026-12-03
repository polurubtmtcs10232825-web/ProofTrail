
from pathlib import Path
from html import escape

import networkx as nx
from pyvis.network import Network

from ingestors.event_store import get_events


def build_relationship_graph(db_path, case_id):
    """Build an entity relationship graph from stored case events."""

    events = get_events(db_path, case_id)
    graph = nx.MultiDiGraph()

    for event in events:
        source_type = event.get("source_type", "UNKNOWN")
        event_type = event.get("event_type", "EVENT")
        event_id = event.get("event_id", "UNKNOWN")

        actor = event.get("actor")
        target = event.get("target")

        if not actor or not target:
            continue

        actor = str(actor).strip()
        target = str(target).strip()

        if not actor or not target:
            continue

        graph.add_node(actor, label=actor)
        graph.add_node(target, label=target)

        graph.add_edge(
            actor,
            target,
            label=source_type,
            title=(
                f"Event ID: {event_id}\n"
                f"Event type: {event_type}\n"
                f"Source: {source_type}\n"
                f"Time: {event.get('event_time_utc', 'Unknown')}\n"
                f"Message: {event.get('message', '')}"
            ),
            event_id=event_id,
            source_type=source_type,
            event_type=event_type,
        )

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
    }

    for source, target, attributes in graph.edges(data=True):
        source_type = attributes.get("source_type", "UNKNOWN")

        network.add_edge(
            source,
            target,
            label=source_type,
            title=escape(attributes.get("title", "")),
            color=edge_colors.get(source_type, "#808080"),
            arrows="to",
            width=6 if attributes.get("event_id") in highlighted else 3,
        )

    # Generate HTML after adding all nodes and edges
    html = network.generate_html(notebook=False)
    csp = ("<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; "
           "script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: blob:\">")
    output_path.write_text(html.replace("<head>", "<head>" + csp, 1), encoding="utf-8")

    return output_path
