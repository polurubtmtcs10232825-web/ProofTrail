from benchmark.convert_ssh import convert
from benchmark.demo_corpus import generate, digest
from ingestors.csv_ingestors import ingest_syslog


def test_demo_repeatability_and_variant_isolation(tmp_path):
    a,b=tmp_path/"a",tmp_path/"b"
    first=generate(a)
    assert first==generate(b)==generate(a)
    assert (a/"manifest.json").read_bytes()==(b/"manifest.json").read_bytes()
    for name,meta in first.items():
        assert digest((a/name).read_bytes())==meta["sha256"]
    for code in ("kyc","conflict"):
        base=a/"cases"/code
        for kind in ("CDR","UPI","SYSLOG"):
            assert (base/"clean"/(kind+".csv")).read_bytes()==(base/"injected"/(kind+".csv")).read_bytes()
        assert (base/"clean/CHAT.csv").read_bytes()!=(base/"injected/CHAT.csv").read_bytes()


def test_convert_preserves_bytes_offsets_and_missing_time(tmp_path):
    original=tmp_path/"source.log"
    lines=[b"Dec 10 12:00:00 host sshd[1]: Invalid user learner from 192.0.2.1\r\n",
           b"2026-04-12T12:00:02+05:30 host sshd[2]: Failed password for invalid user learner from 192.0.2.1 port 1234 ssh2\n",
           b"malformed\xff"]
    raw=b"".join(lines)
    original.write_bytes(raw)
    out=tmp_path/"derived"
    report=convert(original,out)
    assert (report["accepted"],report["rejected"])==(1,2)
    for row,line in zip(report["records"],lines):
        start=row["byte_offset"]
        assert raw[start:start+row["length"]]==line
        assert row["line_sha256"]==digest(line)
    assert report["records"][0]["missing"]==["year","utc_offset"]
    assert report["records"][1]["derived_logical_record"]==2
    events=ingest_syslog(out/"SYSLOG.csv","fixture")
    assert len(events)==1 and events[0]["original_timestamp"]=="2026-04-12T12:00:02+05:30"
    assert events[0]["actor"]=="learner" and events[0]["target"]=="192.0.2.1"
    assert original.read_bytes()==raw
