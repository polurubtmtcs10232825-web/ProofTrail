"""Offline SSH log conversion. Preserve source fields and reject incomplete SYSLOG rows."""
import argparse
import csv
import io
import ipaddress
import json
from collections import Counter
from datetime import datetime
from pathlib import Path
import re

from benchmark.demo_corpus import digest, json_bytes, write

MONTH=r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)"
PARTIAL=rf"{MONTH}\s+\d{{1,2}} \d{{2}}:\d{{2}}:\d{{2}}"
FULL=r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:Z|[+-]\d{2}:\d{2})"
LINE=re.compile(rf"(?P<clock>{PARTIAL}|{FULL}) (?P<host>\S+) sshd\[(?P<pid>\d+)\]: (?P<message>.*)")
AUTH=re.compile(r"(?P<kind>Invalid user|Failed password for(?: invalid user)?|Accepted password for) (?P<account>\S+) from (?P<ip>\S+)(?: .*|$)")


def convert(source, out):
    raw=source.read_bytes()
    fingerprint=digest(raw)
    audit=[]
    accepted=[]
    offsets=0
    for n,line in enumerate(raw.splitlines(keepends=True),1):
        entry=dict(line=n,byte_offset=offsets,length=len(line),line_sha256=digest(line),missing=[])
        offsets+=len(line)
        audit.append(entry)
        try:
            match=LINE.fullmatch(line.rstrip(b"\r\n").decode("utf8"))
        except UnicodeDecodeError:
            match=None
        if not match:
            entry["reason"]="unrecognized line"
            continue
        clock,host,pid,message=match.groups()
        entry.update(clock=clock,host=host,pid=pid)
        if re.fullmatch(PARTIAL,clock):
            entry["missing"]+=["year","utc_offset"]
        else:
            try:
                datetime.fromisoformat(clock)
            except ValueError:
                entry["missing"].append("valid_timestamp")
        auth=AUTH.fullmatch(message)
        if not auth:
            entry["missing"].append("supported_account_and_address_message")
        else:
            kind,account,ip=auth.groups()
            try:
                ipaddress.ip_address(ip)
            except ValueError:
                entry["missing"].append("numeric_peer_ip")
        if entry["missing"]:
            entry["reason"]="incomplete for SYSLOG"
            continue
        entry["derived_logical_record"]=len(accepted)+2
        accepted.append([clock,account,ip,kind,message,n,fingerprint])
    stream=io.StringIO(newline="")
    writer=csv.writer(stream,lineterminator="\n")
    writer.writerow(["timestamp","user","ip","event_type","description","raw_line","raw_sha256"])
    writer.writerows(accepted)
    derived=stream.getvalue().encode()
    write(out/"SYSLOG.csv",derived)
    report=dict(original_file=source.name,original_sha256=fingerprint,original_bytes=len(raw),
                derived_sha256=digest(derived),accepted=len(accepted),rejected=len(audit)-len(accepted),
                missing_counts=dict(Counter(m for row in audit for m in row["missing"])),records=audit)
    write(out/"conversion.json",json_bytes(report))
    return report


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original",type=Path)
    parser.add_argument("destination",type=Path)
    args=parser.parse_args()
    report=convert(args.original,args.destination)
    print(json.dumps({k:v for k,v in report.items() if k!="records"},indent=2))
