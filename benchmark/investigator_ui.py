"""Disposable Streamlit investigation smoke with live or controlled local inference."""
import argparse
import json
import os
from pathlib import Path
import tempfile
import uuid

from streamlit.testing.v1 import AppTest

from ai_assistant.investigator import investigate
from benchmark.investigator_dev import DRILLS
import investigator_ui


def model(_, payload, **kwargs):
    request = json.loads(payload["prompt"])
    if "records" not in request:
        return '{"terms":["bluebird","mira"],"sources":["CDR","UPI","CHAT","EML"],"operations":["temporal","context"]}'
    records = request["records"]
    transfer = next(r["id"] for r in records if r["fields"].get("transaction_id") == "parts-71")
    call = next(r["id"] for r in records if r["fields"].get("call_id") == "c-40")
    return json.dumps(dict(overview=[dict(text="The records show a call and payment.",refs=[call,transfer])],
        observations=[dict(text="The directed call preceded the recorded transfer.",refs=[call,transfer])],
        interpretations=[],leads=[],questions=["What prompted the call?"],limitations=[],
        claims=[dict(type="CALL_BEFORE",records=[call,transfer])]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        os.environ["PROOFTRAIL_DATA_DIR"] = folder
        if not args.live:
            investigator_ui.investigate = lambda *a,**kw:investigate(*a,**kw,transport=model)
        src = Path("app.py").read_text(encoding="utf8")
        export = """
if st.session_state.get("capture_report"):
    from investigator_ui import report_bytes
    run=st.session_state["investigator-"+case_id]
    items=[dict(json.loads(op["manifest"]),ingestion=op["ingestion"]) for op in foundation.operations(case_id)]
    receipts=st.session_state["investigator-"+case_id+"-receipts"]
    st.session_state["captured_pdf"]=report_bytes(foundation,case_id,run,items,receipts,create_pdf_report,True)
    st.session_state["captured_markdown"]=report_bytes(foundation,case_id,run,items,receipts,create_pdf_report,False)
    st.session_state["capture_report"]=False
"""
        app = AppTest.from_string(src+export,default_timeout=180 if args.live else 35)
        app.secrets["prooftrail_key_password"] = "isolated-investigator-smoke"
        app.run()
        def widget(group,label):
            return next(x for x in getattr(app,group) if x.label == label)

        widget("text_input","New case name").set_value("Bluebird disposable UI smoke").run()
        widget("button","Create case").click().run()
        case = widget("selectbox","Case").value
        print("Created disposable case:",case,flush=True)
        files = DRILLS["communications"][1]
        call_kind, calls = files["calls.csv"]
        header, related, unrelated = calls.splitlines()
        uploads = [(call_kind, [("calls.csv",f"{header}\n{related}\n","text/csv"),
                                ("background-calls.csv",f"{header}\n{unrelated}\n","text/csv")])]
        uploads.extend((kind,[(name,raw,"text/plain")]) for name,(kind,raw) in files.items() if kind != "CDR")
        for kind, evidence in uploads:
            widget("selectbox","Select source type").set_value(kind).run()
            uploader = widget("file_uploader","Choose files with the selected source profile")
            uploader.set_value([(name,raw.encode(),mime) for name,raw,mime in evidence]).run()
            if len(evidence) > 1:
                widget("checkbox",f"Confirm {kind} applies to every selected file").check().run()
            widget("button","Register and import selected sources").click().run()
            assert not app.exception and not app.error,(app.exception,[item.value for item in app.error])
            print("Registered",kind,len(evidence),flush=True)
            uploader = widget("file_uploader","Choose files with the selected source profile")
            uploader.set_value(None).run()
            operation = next(w for w in app.text_input if w.key == f"timeline_{case}_operation")
            operation.set_value(str(uuid.uuid4())).run()

        key = f"investigator-{case}"
        def ask(question):
            widget("text_area","What would you like to investigate?").set_value(question).run()
            widget("checkbox","Authorize analysis of this case for the question above").check().run()
            widget("button","Investigate evidence").click().run()
            assert not app.exception, app.exception
            return app.session_state[key]
        first = ask("Examine all the available evidence and reconstruct what appears to have happened in this case.")
        assert first["coverage"]["total"] == 7
        print("Broad investigation:",first["synthesis_ok"],first["coverage"]["submitted_to_synthesis"],flush=True)
        widget("selectbox","Evidence reference").set_value(next(iter(first["aliases"]))).run()
        approved = [i for i,candidate in enumerate(first["candidates"]) if candidate["verdict"] == "VERIFIED"][:2]
        if approved:
            widget("multiselect","Exact candidates to approve for proof export").set_value(approved).run()
            widget("button","Approve and replay selected findings").click().run()
            assert not app.exception, app.exception
        receipts = list(app.session_state[key+"-receipts"])
        print("Signed and replayed:",len(receipts),flush=True)
        app.session_state["capture_report"] = True
        app.run()
        pdf = app.session_state["captured_pdf"]
        markdown = app.session_state["captured_markdown"]
        assert pdf.startswith(b"%PDF-") and pdf.rstrip().endswith(b"%%EOF")
        assert all(receipt["digest"].encode() in markdown for receipt in receipts)
        followup = ask("What happened immediately before that payment, and what remains unexplained?")
        assert followup["history_context"][0]["summary"] and followup["history_context"][0]["cited"]
        assert len(followup["history_context"][0]["confirmed"]) == len(receipts)
        print("Contextual follow-up:",followup["synthesis_ok"],followup["failures"],flush=True)
        if args.output:
            args.output.mkdir(parents=True)
            (args.output/"investigation.pdf").write_bytes(pdf)
            (args.output/"investigation.md").write_bytes(markdown)
            for i,receipt in enumerate(receipts,1):
                (args.output/f"proof-{i}.ptbundle").write_bytes(Path(receipt["path"]).read_bytes())
            data = dict(broad=first,followup=followup,receipts=[
                dict({k:v for k,v in receipt.items() if k != "path"},file=f"proof-{i}.ptbundle")
                for i,receipt in enumerate(receipts,1)])
            (args.output/"frontend-results.json").write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf8")


if __name__=="__main__":
    main()
