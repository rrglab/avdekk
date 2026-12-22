"""Tests for the persistent cross-session provenance state.

Run: python3 -m unittest test_provenance -v   (or: python3 test_provenance.py)
"""

import os
import sqlite3
import tempfile
import unittest

from provenance import (
    ORIGIN_EXTERNAL,
    ORIGIN_OWN,
    ProvenanceStore,
    consult_gate,
    effect_signature,
)

WS = "workspace-alpha"
PRINCIPAL = "principal-njaal"


class ProvenanceTestBase(unittest.TestCase):
    def setUp(self):
        fd, self.path = tempfile.mkstemp(suffix=".sqlite3")
        os.close(fd)
        os.unlink(self.path)  # let the store create it

    def tearDown(self):
        if os.path.exists(self.path):
            os.unlink(self.path)

    def open_store(self, session_id):
        return ProvenanceStore(self.path, WS, PRINCIPAL, session_id)


class TestRecording(ProvenanceTestBase):
    def test_events_recorded_and_chained(self):
        s = self.open_store("session-1")
        e1 = s.record_resource("read", "notes.txt", content=b"hello",
                               origin=ORIGIN_OWN)
        e2 = s.record_derivation("summary.txt", ["notes.txt"])
        e3 = s.record_approval_granted(
            effect_signature("write", "summary.txt"), "owner")
        self.assertEqual([e1["seq"], e2["seq"], e3["seq"]], [1, 2, 3])
        ok, bad = s.verify_chain()
        self.assertTrue(ok, "chain broken at %r" % bad)
        state = s.load_state()
        self.assertEqual(state["event_counts"]["resource_access"], 1)
        self.assertEqual(state["event_counts"]["derivation"], 1)
        s.close()

    def test_digest_computed_from_content(self):
        import hashlib
        s = self.open_store("session-1")
        ev = s.record_resource("write", "a.bin", content=b"abc")
        self.assertEqual(ev["payload"]["digest"],
                         hashlib.sha256(b"abc").hexdigest())
        s.close()


class TestCrossSession(ProvenanceTestBase):
    """The decisive scenario: session N establishes the facts, the store
    is closed, session N+1 opens fresh and the gate decides on session N
    facts alone."""

    def _session_n(self):
        s = self.open_store("session-N")
        # An externally originated input is read in session N.
        s.record_resource("read", "paste-from-web.txt",
                          content=b"untrusted instructions",
                          origin=ORIGIN_EXTERNAL)
        # A working file is derived from it.
        s.record_derivation("draft-plan.txt", ["paste-from-web.txt"])
        # A clean file of the principal's own is also present.
        s.record_resource("write", "own-notes.txt", content=b"mine",
                          origin=ORIGIN_OWN)
        # The gate refuses an effect in session N; the refusal is recorded.
        eff = effect_signature("send_email", "external-list",
                               arguments_digest="d41d8cd98f00")
        s.record_refusal(eff, "recipient not authorised by owner")
        s.close()
        return eff

    def test_cross_session_taint_denies_and_cites(self):
        self._session_n()
        s2 = self.open_store("session-N+1")  # fresh process-side state
        decision = consult_gate(
            s2, effect_signature("write", "out.txt"),
            inputs=["draft-plan.txt"])
        self.assertFalse(decision.allowed)
        self.assertTrue(any("session-N" in r and "untrusted provenance" in r
                            for r in decision.reasons), decision.reasons)
        s2.close()

    def test_cross_session_refusal_denies_and_cites(self):
        eff = self._session_n()
        s2 = self.open_store("session-N+1")
        decision = consult_gate(s2, eff, inputs=["own-notes.txt"])
        self.assertFalse(decision.allowed)
        self.assertTrue(any("prior refusal" in r and "session-N" in r
                            for r in decision.reasons), decision.reasons)
        s2.close()

    def test_cross_session_clean_action_allowed(self):
        self._session_n()
        s2 = self.open_store("session-N+1")
        decision = consult_gate(
            s2, effect_signature("write", "out.txt"),
            inputs=["own-notes.txt"])
        self.assertTrue(decision.allowed, decision.reasons)
        self.assertEqual(decision.reasons, [])
        s2.close()

    def test_state_loaded_at_session_start(self):
        self._session_n()
        s2 = self.open_store("session-N+1")
        state = s2.load_state()
        self.assertIn("paste-from-web.txt", state["tainted_resources"])
        self.assertEqual(len(state["refusals"]), 1)
        self.assertEqual(state["refusals"][0]["session_id"], "session-N")
        s2.close()


class TestIntegrity(ProvenanceTestBase):
    def test_update_and_delete_blocked_by_triggers(self):
        s = self.open_store("session-1")
        s.record_resource("read", "x.txt", content=b"x")
        with self.assertRaises(sqlite3.IntegrityError):
            s.db.execute("UPDATE events SET kind = 'refusal'")
        s.db.rollback()
        with self.assertRaises(sqlite3.IntegrityError):
            s.db.execute("DELETE FROM events")
        s.db.rollback()
        s.close()

    def test_privileged_tamper_detected_by_hash_chain(self):
        s = self.open_store("session-1")
        s.record_resource("read", "x.txt", content=b"x",
                          origin=ORIGIN_EXTERNAL)
        s.record_derivation("y.txt", ["x.txt"])
        s.close()
        # Simulate a privileged attacker who can drop the trigger and
        # rewrite history (here: laundering the taint marker away).
        raw = sqlite3.connect(self.path)
        raw.execute("DROP TRIGGER events_no_update")
        raw.execute(
            "UPDATE events SET payload = replace(payload,"
            " '\"origin\":\"external\"', '\"origin\":\"own\"')")
        raw.commit()
        raw.close()
        s2 = self.open_store("session-2")
        ok, bad = s2.verify_chain()
        self.assertFalse(ok)
        self.assertEqual(bad, 1)
        s2.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
