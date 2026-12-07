"""Narrow passive Zeek connection and plain-text email evidence profiles."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from email import policy
from email.parser import BytesParser
from email.utils import parsedate_to_datetime
from ipaddress import ip_address
import re
from decimal import InvalidOperation

EML_BYTES=262_144
EML_PARTS=16
EML_DEPTH=4
EML_BODY_BYTES=32768


def zeek(row):
    if not isinstance(row,dict):
        raise ValueError("Expected Zeek JSON object")
    required=("ts","uid","id.orig_h","id.orig_p","id.resp_h","id.resp_p","proto")
    if any(name not in row for name in required):
        raise ValueError("Missing required Zeek connection fields")
    stamp=row["ts"]
    if type(stamp) not in (int,Decimal):
        raise ValueError("Zeek timestamp must be a numeric Unix epoch")
    stamp=Decimal(stamp)
    if not stamp.is_finite() or stamp<0 or stamp>253402300799:
        raise ValueError("Zeek timestamp outside supported range")
    digits=max(0,-stamp.as_tuple().exponent)
    if digits>6:
        raise ValueError("Zeek timestamp exceeds supported microsecond precision")
    utc=datetime(1970,1,1,tzinfo=timezone.utc)+timedelta(microseconds=int(stamp*1000000))
    clock=utc.strftime("%Y-%m-%dT%H:%M:%S")
    if digits:
        clock+="."+f"{utc.microsecond:06d}"[:digits]
    clock+="Z"
    for key in ("id.orig_h","id.resp_h"):
        addr=row[key]
        if not isinstance(addr,str) or "%" in addr:
            raise ValueError("Expected literal Zeek IP address")
        ip_address(addr)
    for key in ("id.orig_p","id.resp_p"):
        if type(row[key]) is not int or not 0<=row[key]<=65535:
            raise ValueError("Invalid Zeek port")
    if row["proto"] not in ("tcp","udp") or not isinstance(row["uid"],str) or not 1<=len(row["uid"])<=128:
        raise ValueError("Zeek profile supports TCP and UDP with a connection UID")
    for key in ("service","conn_state"):
        if key in row and row[key] is not None and (not isinstance(row[key],str) or len(row[key])>256):
            raise ValueError("Invalid Zeek service or connection state")
    if "duration" in row and row["duration"] is not None and (type(row["duration"]) not in (Decimal,int)
                             or not Decimal(row["duration"]).is_finite() or row["duration"]<0):
        raise ValueError("Invalid Zeek duration")
    retained={name:str(value) if isinstance(value,Decimal) else value for name,value in row.items()
              if name in set(required)|{"service","duration","conn_state","orig_bytes","resp_bytes"}
              and type(value) in (str,int,Decimal)}
    return str(stamp),clock,"NETWORK_CONNECTION",row["id.orig_h"],row["id.resp_h"],"",retained


def zeek_ascii(lines):
    """Parse a bounded native Zeek log, retaining schema and source locations."""
    separator = "\t"
    empty, unset = "(empty)", "-"
    fields = types = None
    rows = []
    for number, raw in lines:
        if raw.startswith("#separator "):
            token = raw.split(" ", 1)[1]
            separator = chr(int(token[2:], 16)) if token.startswith("\\x") else token
        elif raw.startswith("#empty_field"):
            empty = raw.split(separator, 1)[1]
        elif raw.startswith("#unset_field"):
            unset = raw.split(separator, 1)[1]
        elif raw.startswith("#fields"):
            fields = raw.split(separator)[1:]
        elif raw.startswith("#types"):
            types = raw.split(separator)[1:]
            if not fields or len(fields) != len(types):
                raise ValueError("Zeek fields/types header mismatch")
        elif raw.startswith("#") or not raw.strip():
            continue
        else:
            if fields is None or types is None:
                raise ValueError("Zeek data appeared before fields/types headers")
            values = raw.split(separator)
            if len(values) != len(fields):
                raise ValueError(f"Zeek record {number} has {len(values)} fields; expected {len(fields)}")
            row = {}
            for name, kind, value in zip(fields, types, values):
                if value == unset:
                    row[name] = None
                elif value == empty:
                    row[name] = ""
                elif kind in {"time", "interval", "double"}:
                    try:
                        row[name] = Decimal(value)
                    except (InvalidOperation, ValueError):
                        raise ValueError(f"Invalid Zeek {kind} at record {number}")
                elif kind in {"port", "count", "int"}:
                    try:
                        row[name] = int(value)
                    except ValueError:
                        raise ValueError(f"Invalid Zeek {kind} at record {number}")
                elif kind == "bool":
                    if value not in {"T", "F"}:
                        raise ValueError(f"Invalid Zeek boolean at record {number}")
                    row[name] = value == "T"
                else:
                    row[name] = value
            rows.append((number, row))
    if not fields or not types:
        raise ValueError("Zeek fields/types headers are required")
    return rows


def eml(data):
    if len(data)>EML_BYTES:
        raise ValueError("EML byte limit exceeded")
    try:
        message=BytesParser(policy=policy.default).parsebytes(data)
    except RecursionError as exc:
        raise ValueError("EML nesting exceeded") from exc
    if any(len(message.get_all(field,[]))>1 for field in ("Date","From","To","Cc","Subject","Message-ID","In-Reply-To","References")):
        raise ValueError("Duplicate EML header")
    dates=message.get_all("Date",[])
    if len(dates)!=1:
        raise ValueError("An explicitly offset declared email Date is required")
    original=next(v for k,v in message.raw_items() if k.lower()=="date")
    unfolded=" ".join(original.split())
    if not re.fullmatch(r"(?:(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun), )?\d{1,2} "
                        r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) \d{4} "
                        r"\d{2}:\d{2}:\d{2} (?:[+-](?:[01]\d|2[0-3])[0-5]\d|UT|UTC|GMT)",
                        unfolded,re.IGNORECASE) or len(original)>256:
        raise ValueError("Email Date requires a four-digit year, seconds and an explicit offset")
    # parsedate_to_datetime treats RFC -0000 as unknown local offset.
    try:
        when=parsedate_to_datetime(unfolded[:-3]+"GMT" if unfolded.upper().endswith(" UTC") else unfolded)
    except (TypeError,ValueError,OverflowError) as exc:
        raise ValueError("Invalid declared email date") from exc
    if when is None or when.utcoffset() is None:
        raise ValueError("An explicitly offset declared email Date is required")
    parts=0
    attachments=[]
    plaintext=[]
    def visit(part,path,depth):
        nonlocal parts
        parts+=1
        if depth>EML_DEPTH or parts>EML_PARTS:
            raise ValueError("EML MIME bounds exceeded")
        if part.defects:
            raise ValueError("Malformed EML MIME structure")
        kind=part.get_content_type()
        if part.get_content_disposition()=="attachment" or part.get_filename():
            attachments.append(dict(part=path,filename=(part.get_filename() or "")[:160],declared_type=kind))
            return
        if part.is_multipart():
            if kind not in {"multipart/mixed","multipart/alternative"}:
                raise ValueError("Unsupported EML multipart profile")
            for n,child in enumerate(part.iter_parts(),1):
                visit(child,path+[n],depth+1)
        elif kind=="text/plain":
            payload=part.get_payload(decode=True)
            if payload is None or len(payload)>EML_BODY_BYTES or part.defects:
                raise ValueError("Invalid or oversized plain-text body")
            charset=(part.get_content_charset() or "ascii").casefold()
            if charset not in {"ascii","us-ascii","utf-8","utf8","iso-8859-1","windows-1252"}:
                raise ValueError("Unsupported plain-text charset")
            plaintext.append((path,payload.decode(charset)))
        elif kind!="text/html":
            raise ValueError("Unsupported inline EML part")
    visit(message,[],1)
    if len(plaintext)!=1:
        raise ValueError("EML profile requires exactly one plain-text body")
    path,body=plaintext[0]
    mapping={"from":"From","to":"To","cc":"Cc","subject":"Subject","message_id":"Message-ID",
             "in_reply_to":"In-Reply-To","references":"References"}
    metadata={k:str(message.get(v) or "")[:800] for k,v in mapping.items()}
    metadata["attachments"]=attachments
    metadata["timestamp_semantics"]="declared_message_date"
    locator=dict(byte_start=0,byte_end=len(data),header="Date",mime_part=path)
    return locator,original,when.isoformat(),metadata["from"] or None,metadata["to"] or None,body,metadata
