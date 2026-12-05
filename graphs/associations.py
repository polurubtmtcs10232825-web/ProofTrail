"""Literal cross-source identifier associations for examiner review."""
from collections import defaultdict
from ai_assistant.scoped import prepare
from verify.typed_claims import reference


def associations(snapshot):
    events=prepare(snapshot,dict(case_id=snapshot["case_id"],operation="LEADS",claim=None))
    observed=defaultdict(dict)
    for event in sorted(events,key=lambda e:e["event_id"]):
        for field in ("actor","target"):
            value=event.get(field)
            if value:
                observed[value].setdefault(event["source_type"],{})[event["event_id"]]=reference(event)
    result=[]
    for value,groups in sorted(observed.items()):
        if len(groups)>1:
            result.append(dict(identifier=value,state="candidate",reason="identical literal in separate sources",
                observed_sources=sorted(groups),case_id=snapshot["case_id"],
                references=[next(iter(refs.values())) for refs in groups.values()]))
    return result[:32]
