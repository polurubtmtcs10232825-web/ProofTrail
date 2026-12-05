"""Isolated Streamlit synthetic demonstration. Invoke with the application Python."""
import gc
import os
from pathlib import Path
import tempfile
import uuid

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from streamlit.testing.v1 import AppTest

from case_registry import create_case
from vault.registration import Foundation


def seed(root):
    f=Foundation(root/"prooftrail.sqlite3",root/"vault",root/"prooftrail_blockchain.sqlite3",root/"events.sqlite3")
    case=create_case(f.db,"Synthetic Phase 6")
    secret=Ed25519PrivateKey.generate()
    content=(b"timestamp,sender,receiver,amount,status,transaction_id\n"
             b"2026-02-01T12:00:00Z,alice,bob,1.25,SUCCESS,demo\n")
    eid=f.register(case,"upi.csv",content,"Synthetic","",lambda:secret,str(uuid.uuid4()))
    f.ingest(case,eid,"UPI")
    extra={
        "CDR": "timestamp,caller,receiver,duration_seconds,call_id\n2026-02-01T11:58:00Z,alice,bob,12,c1\n",
        "CHAT":"timestamp,sender,receiver,message\n2026-02-01T11:59:00Z,alice,bob,Receipt check karo\n",
        "SYSLOG":"timestamp,user,ip,event_type,description\n2026-02-01T11:57:00Z,alice,192.0.2.2,LOGIN,Synthetic\n",
        "UPI":"timestamp,sender,receiver,amount,status,transaction_id\n2026-02-01T12:01:00Z,bob,charlie,1.25,SUCCESS,next\n2026-02-01T12:02:00Z,normal,shop,0.50,SUCCESS,routine\n2026-02-01T12:03:00Z,x,y,2.00,SUCCESS,disputed\n2026-02-01T12:03:00Z,x,y,2.00,FAILED,disputed\n"}
    for kind,csv_text in extra.items():
        eid=f.register(case,kind+".csv",csv_text.encode(),"Synthetic","",lambda:secret,str(uuid.uuid4()))
        f.ingest(case,eid,kind)
    return case


def main():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        case=seed(Path(folder))
        os.environ["PROOFTRAIL_DATA_DIR"]=folder
        gc.collect()
        source=Path("app.py").read_text(encoding="utf8")
        check_pdf=("\nif report_text:\n"
                   "    demo_pdf = export_reviewed_report(True)\n"
                   "    assert demo_pdf.startswith(b'%PDF-') and demo_pdf.rstrip().endswith(b'%%EOF')\n")
        app=AppTest.from_string(source+check_pdf,default_timeout=30)
        app.secrets["prooftrail_key_password"]="synthetic demonstration key"
        app.run()
        def widget(group,label):
            return next(x for x in getattr(app,group) if x.label==label)
        for name,value in (("sender","alice"),("receiver","bob"),("amount","125"),("transaction","demo")):
            app.text_input(key=f"investigation-scope-{case}-{name}").set_value(value)
        widget("checkbox","I confirm the fields match the investigation question").check()
        app.run()
        widget("button","Investigate").click()
        app.run()
        assert not app.exception, app.exception
        assert app.session_state["gated_run"]["proposals"][0]["decision"]["status"]=="VERIFIED"
        assert app.session_state["gated_receipts"]
        assert any("Replay-backed findings: 1" in item.value for item in app.markdown)
        widget("button","Generate Investigation Report").click()
        app.run()
        assert not app.exception,app.exception
        assert any(x.label=="Download Investigation Report (PDF)" for x in app.get("download_button"))
        print("Streamlit synthetic scoped investigation: VERIFIED; one signed replay-backed finding")


if __name__=="__main__":
    main()
