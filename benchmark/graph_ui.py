"""Streamlit graph proof and report smoke test over disposable synthetic evidence."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from streamlit.testing.v1 import AppTest
from benchmark.neuro_ui import seed
from ingestors.event_store import get_events


if __name__=="__main__":
    with TemporaryDirectory(ignore_cleanup_errors=True) as directory:
        root=Path(directory)
        case=seed(root)
        os.environ["PROOFTRAIL_DATA_DIR"]=directory
        app=AppTest.from_file(str(Path("app.py").resolve()),default_timeout=45)
        app.secrets["prooftrail_key_password"]="throwaway graph UI smoke key"
        app.run()
        def widget(group,label):
            return next(x for x in getattr(app,group) if x.label==label)
        events=get_events(root/"events.sqlite3",case)
        ids=[next(e["event_id"] for e in events if e["source_type"]==kind) for kind in ("SYSLOG","CDR","CHAT")]
        widget("multiselect","Exact events in selection order").set_value(ids)
        widget("checkbox","I confirm the exact compositional claim").check()
        app.run()
        widget("button","Verify and sign graph").click().run()
        assert not app.exception and app.session_state["composite_receipt"]
        widget("button","Independently replay graph").click().run()
        assert any("Graph replay: VERIFIED" in item.value for item in app.markdown)
        widget("button","Generate Investigation Report").click().run()
        assert any("Replay-backed compositional finding" in item.value for item in app.markdown)
        assert not app.exception
        print("Streamlit graph signed, independently replayed and included in report")
