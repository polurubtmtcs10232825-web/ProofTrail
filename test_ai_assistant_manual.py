import sys

from ai_assistant.assistant import investigate

result = investigate(
    "Find UPI transfers involving 20000",
    case_id=sys.argv[1]
)

print("\nAI ASSISTANT TEST")
print("=================")

print("STATUS:", result["status"])
print("MESSAGE:", result["message"])

print("\nSUPPORTING EVENT IDS:")
for event_id in result["supporting_event_ids"]:
    print(event_id)

print("\nMATCHING EVIDENCE:")
for event in result["events"]:
    print(
        event["event_id"],
        event["event_time_utc"],
        event["event_type"],
        event["actor"],
        event["target"],
        event["amount"]
    )
