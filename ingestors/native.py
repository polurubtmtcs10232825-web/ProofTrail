"""Bounded adapters for explicitly selected original source formats."""
import json
import re
from datetime import datetime
from decimal import Decimal

from ingestors.budgets import check_record
from ingestors.communication_profiles import eml,zeek,zeek_ascii
from ingestors.common import parse_timestamp

NATIVE = {"WHATSAPP": "whatsapp-text-v1", "JSON": "application-json-v1",
          "JSONL": "application-jsonl-v1", "OTRF_WINDOWS": "otrf-winevent-v1", "AUTH_SYSLOG": "auth-rfc5424-v1",
          "ZEEK_CONN": "zeek-conn-v2", "EML": "eml-plain-v1"}
MAX_BYTES = 2 * 1024 * 1024
MAX_LINES = 20_000
MAX_RECORDS = 5_000
MAX_ZEEK_RECORDS = 20_000
MAX_LINE_BYTES = 32_768
MAX_JSON_DEPTH = 16
STAMP = r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+-](?:[01]\d|2[0-3]):[0-5]\d)"
CHAT = re.compile(r"^\[(\d{2}/\d{2}/\d{4}, \d{2}:\d{2}(?::\d{2})?)\] (.+)$")
SYSLOG = re.compile(rf"<(\d{{1,3}})>1 ({STAMP}) (\S+) (\S+) (\S+) (\S+) -(?: (.*))?")


def lines(data):
    offset = 0
    # LF and CRLF are the supported framing contracts.
    parts=data.split(b"\n")
    if parts[-1] == b"":
        parts.pop()
    if len(parts)>MAX_LINES:
        raise ValueError("Physical line limit exceeded")
    for number,raw in enumerate(parts,1):
        if len(raw)>MAX_LINE_BYTES:
            raise ValueError("Physical line length exceeded")
        text=raw.removesuffix(b"\r").decode("utf-8-sig" if number==1 else "utf-8")
        if "\r" in text or "\x00" in text:
            raise ValueError("Unsupported control character in source")
        yield number,offset,offset+len(raw)+(offset+len(raw)<len(data)),text
        offset+=len(raw)+1


def unique(pairs):
    result={}
    for key,value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON property")
        result[key]=value
    return result


def json_document(text, *, exact=False):
    depth=0
    # Check before calling the recursive decoder. Skip punctuation inside strings.
    for token in re.finditer(r'"(?:[^"\\]|\\.)*"|[\[\]{}]',text,re.DOTALL):
        value=token.group()
        depth+=int(value in ("[","{"))-int(value in ("]","}"))
        if depth>MAX_JSON_DEPTH:
            raise ValueError("JSON depth exceeded")
    return json.loads(text,object_pairs_hook=unique,parse_float=Decimal if exact else None)


def application(row):
    required={"timestamp","event_type","message"}
    if (not isinstance(row,dict) or not required<=row.keys()<=required|{"user","ip"}
            or not all(isinstance(v,str) and len(v)<=MAX_LINE_BYTES for v in row.values())
            or not re.fullmatch(STAMP,row["timestamp"]) or not row["event_type"].strip()):
        raise ValueError("Invalid application log record")
    return row["timestamp"],row["event_type"],row.get("user"),row.get("ip"),row["message"],row


def windows_event(row):
    if not isinstance(row,dict) or type(row.get("EventID"))!=int:
        raise ValueError("Invalid Windows event")
    for name in ("TimeCreated","Channel","SourceName","Hostname","Message"):
        if not isinstance(row.get(name),str):
            raise ValueError("Missing Windows event field")
    stamp=row["TimeCreated"]
    if not re.fullmatch(STAMP,stamp):
        raise ValueError("Explicit event creation time required")
    metadata={k:row[k] for k in ("Channel","SourceName","Hostname","EventID")}
    for key in ("ProviderGuid", "Task", "Level", "Keywords", "EventType", "Image",
                "SourceImage", "TargetImage", "TargetObject", "ProcessId",
                "TargetProcessId", "User", "AccountName", "AccountDomain",
                "DomainName", "UtcTime"):
        if isinstance(row.get(key), (str, int)):
            metadata[key] = row[key]
    for line in row["Message"].splitlines():
        if ":" in line:
            label, value = line.split(":", 1)
            label, value = label.strip().replace(" ", ""), value.strip()
            if label in {"AccountName", "AccountDomain", "DomainName", "User", "Image",
                         "SourceImage", "TargetImage", "ProcessId", "TargetProcessId",
                         "TargetObject", "EventType", "UtcTime"} and value:
                metadata.setdefault(label, value)
    return stamp,"WINDOWS_EVENT",None,None,row["Message"],metadata


def auth(text):
    match=SYSLOG.fullmatch(text)
    if not match:
        raise ValueError("Expected offset-bearing RFC 5424 v1 with NIL structured data")
    pri,stamp,host,app,pid,msgid,message=match.groups()
    # RFC 5424 facility 4 (security/authorization) or 10 (security/authorization).
    if int(pri)//8 not in (4,10) or (len(pri)>1 and pri[0]=="0"):
        raise ValueError("Expected authentication facility")
    for value,limit in zip((host,app,pid,msgid),(255,48,128,32),strict=True):
        if len(value)>limit or any(not 33<=ord(char)<=126 for char in value):
            raise ValueError("Invalid RFC 5424 header")
    return stamp,"AUTH_LOG",None,None,message or "",dict(priority=int(pri),hostname=host,app_name=app,
                                                       procid=pid,msgid=msgid)


def chats(data, locale):
    current=None
    for number,start,end,text in lines(data):
        match=CHAT.fullmatch(text)
        if match:
            if current is not None:
                yield current
            stamp,body=match.groups()
            fmt=("%d/%m/%Y" if locale=="DMY" else "%m/%d/%Y")+", %H:%M"
            seconds=stamp.count(":")==2
            local=datetime.strptime(stamp,fmt+(":%S" if seconds else ""))
            sender,marker,message=body.partition(": ")
            if not marker:
                sender,message=None,body
            elif not sender.strip():
                raise ValueError("Empty chat sender")
            current=[number,start,end,stamp,local.isoformat(timespec="seconds" if seconds else "minutes"),
                     sender,message,number]
        elif current is None or re.match(r"^\[\d",text):
            raise ValueError("Unsupported or malformed WhatsApp message boundary")
        else:
            current[2]=end
            current[6]+="\n"+text
            current[7]=number
    if current is not None:
        yield current


def parse(data, kind, zone, options):
    if len(data)>MAX_BYTES or not data:
        raise ValueError("Native source outside byte limits")
    if kind=="WHATSAPP":
        if options not in ({"locale":"DMY"},{"locale":"MDY"}) or not zone:
            raise ValueError("Select DMY or MDY and an explicit IANA source timezone")
        for n,start,end,stamp,local,actor,msg,last in chats(data,options["locale"]):
            yield (n,dict(first_line=n,last_line=last,byte_start=start,byte_end=end),stamp,
                   local,"MESSAGE" if actor else "SYSTEM_MESSAGE",actor,None,msg,
                   dict(sender=actor))
        return
    if zone is not None or options!={}:
        raise ValueError("This adapter requires explicit offsets and no configuration")
    if kind=="EML":
        locator,stamp,clock,actor,target,message,metadata=eml(data)
        yield 1,locator,stamp,clock,"EMAIL_DECLARED_SEND",actor,target,message,metadata
        return
    if kind=="ZEEK_CONN":
        if data.lstrip().startswith(b"#separator"):
            for n, start, end, text in lines(data):
                if text.startswith("#") or not text.strip():
                    continue
                # Parse the complete header/data stream once below; this branch
                # is kept separate so each event retains its physical locator.
            parsed = zeek_ascii([(n, text) for n, _, _, text in lines(data)])
            by_number = dict(parsed)
            for n, start, end, text in lines(data):
                if n in by_number:
                    row = by_number[n]
                    stamp,clock,event_type,actor,target,message,metadata = zeek(row)
                    yield n,dict(first_line=n,last_line=n,byte_start=start,byte_end=end),stamp,clock,event_type,actor,target,message,metadata
            return
        for n,start,end,text in lines(data):
            stamp,clock,event_type,actor,target,message,metadata=zeek(json_document(text,exact=True))
            yield n,dict(first_line=n,last_line=n,byte_start=start,byte_end=end),stamp,clock,event_type,actor,target,message,metadata
        return
    if kind=="JSON":
        rows=json_document(data.decode("utf-8-sig"))
        if not isinstance(rows,list) or len(rows)>MAX_RECORDS:
            raise ValueError("Expected a bounded JSON array")
        records=((i+1,{"json_pointer":f"/{i}"},application(row)) for i,row in enumerate(rows))
    else:
        records=((n,dict(first_line=n,last_line=n,byte_start=start,byte_end=end),
                  windows_event(json_document(text)) if kind=="OTRF_WINDOWS" else
                  application(json_document(text)) if kind=="JSONL" else auth(text))
                 for n,start,end,text in lines(data))
    for n,locator,record in records:
        stamp,event_type,actor,target,message,details=record
        yield n,locator,stamp,stamp,event_type,actor,target,message,details


def derive_native(data, manifest, recipe, digest):
    if set(recipe)!={"parser","source_type","timezone","options"}:
        raise ValueError("Untrusted native parser recipe")
    kind=recipe["source_type"]
    zone=recipe["timezone"]
    accepted_parsers = {NATIVE.get(kind)}
    if kind == "ZEEK_CONN":
        accepted_parsers.add("zeek-conn-jsonl-v1")
    if recipe["parser"] not in accepted_parsers or (zone is not None and not isinstance(zone,str)):
        raise ValueError("Unsupported native parser")
    events=[]
    case,acquisition=manifest["case_id"],manifest["evidence_id"]
    for n,locator,stamp,clock,event_type,actor,target,message,details in parse(data,kind,zone,recipe["options"]):
        check_record(len(events)+1)
        record_limit = MAX_ZEEK_RECORDS if kind == "ZEEK_CONN" else MAX_RECORDS
        if len(events)>=record_limit:
            raise ValueError("Native record limit exceeded")
        if clock.endswith("-00:00"):
            raise ValueError("Unknown UTC offset")
        fraction=re.search(r"\.(\d+)(?:Z|[+-])",clock)
        precision=f"fraction-{len(fraction[1])}" if fraction else ("minute" if len(clock)==16 else "second")
        identity=digest(json.dumps([case,acquisition,recipe,locator],sort_keys=True).encode())
        provenance=dict(sha256=manifest["sha256"],parser=recipe["parser"],source_type=kind,
                        timezone=zone,timestamp_precision=precision, logical_record=n,locator=locator,
                        configuration=recipe["options"])
        events.append(dict(event_id=identity,case_id=case,source_type=kind,source_evidence_id=acquisition,
                           source_filename=manifest["filename"],source_row=n,original_timestamp=stamp,
                           event_time_utc=parse_timestamp(clock,zone),event_type=event_type,
                           actor=actor,target=target,amount=None,message=message,
                           details_json=json.dumps(details,ensure_ascii=False,sort_keys=True),
                           provenance=provenance))
    if not events:
        raise ValueError("No native records")
    return events
